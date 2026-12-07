"""Analyst orchestration: policy guard -> provider -> grounding validator -> deterministic fallback.

* Guarded questions (instruction override, probability, prices, unavailable data) are always answered
  by the deterministic provider, whatever LLM_PROVIDER says.
* An LLM answer (``ollama``, or the opt-in hosted ``groq``) is accepted only if it is grounded and used at
  least one tool; otherwise (or on a missing key, rate limit, timeout or error) the deterministic answer is
  returned with ``fallback_used`` and the reason, when LLM_FALLBACK_TO_DETERMINISTIC=true.
* A draft that fails grounding gets one rewrite with the failed claims as feedback (configs/analyst.yaml
  ``agent.max_regenerations``) before falling back.
* A cell-level question with no location gets a clarification question instead of an LLM guess.
* A final answer that still fails grounding is withheld (``grounded: false``, logged), never shown.

Why tools and grounding: the LLM only phrases what the tools returned; every number it writes must match a
tool output, so an invented score, AUC or coordinate cannot reach the user.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field

from src.analyst.grounding import GroundingValidator
from src.analyst.providers.base import ProviderError
from src.analyst.providers.deterministic import DeterministicProvider, _location_of
from src.analyst.providers.groq import GroqProvider
from src.analyst.providers.ollama import OllamaProvider
from src.analyst.router import guard, route
from src.analyst.tools import Toolbox, citations
from src.api.store import ArtefactStore
from src.utils.config import load_yaml

log = logging.getLogger("analyst")


class AnalystUnavailable(Exception):
    """LLM failed and fallback is disabled (-> HTTP 503)."""


@dataclass
class _LlmOutcome:
    """Result of the LLM tool loop; ``text is None`` means fall back to the deterministic answer."""

    toolbox: Toolbox
    text: str | None = None
    attempts: list[dict] = field(default_factory=list)
    fallback_reason: str | None = None
    regenerated: bool = False


def _truthy(v: str | None, default: bool) -> bool:
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    provider: str = "deterministic"
    fallback: bool = True
    timeout_s: float = 30.0
    max_retries: int = 1
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = ""
    ollama_tool_mode: str | None = None
    groq_api_key: str = field(default="", repr=False)  # secret: never in repr / logs
    groq_model: str = "openai/gpt-oss-20b"
    groq_base_url: str | None = None
    groq_max_wait_s: float | None = None
    groq_rate_limit_retries: int | None = None

    @classmethod
    def from_env(cls) -> Settings:
        e = os.environ
        return cls(
            provider=(e.get("LLM_PROVIDER") or "deterministic").strip().lower(),
            fallback=_truthy(e.get("LLM_FALLBACK_TO_DETERMINISTIC"), True),
            timeout_s=float(e.get("LLM_TIMEOUT_S") or 30),
            max_retries=max(int(e.get("LLM_MAX_RETRIES") or 1), 1),
            ollama_base_url=e.get("OLLAMA_BASE_URL") or "http://localhost:11434",
            ollama_model=(e.get("OLLAMA_MODEL") or "").strip(),
            ollama_tool_mode=(e.get("OLLAMA_TOOL_MODE") or "").strip() or None,
            # first token only: keys never contain spaces, and `docker run --env-file` keeps " # comment"
            groq_api_key=next(iter((e.get("GROQ_API_KEY") or "").split()), ""),
            groq_model=(e.get("GROQ_MODEL") or "openai/gpt-oss-20b").strip(),
            groq_base_url=(e.get("GROQ_BASE_URL") or "").strip() or None,
            groq_max_wait_s=float(e["GROQ_MAX_WAIT_S"]) if e.get("GROQ_MAX_WAIT_S") else None,
            groq_rate_limit_retries=int(e["GROQ_RATE_LIMIT_RETRIES"])
            if e.get("GROQ_RATE_LIMIT_RETRIES")
            else None,
        )

    @property
    def model(self) -> str:
        return self.groq_model if self.provider == "groq" else self.ollama_model


class Analyst:
    def __init__(
        self,
        store: ArtefactStore,
        settings: Settings | None = None,
        ollama_transport=None,
        groq_transport=None,
        sleep=time.sleep,
    ):
        self.store = store
        self._settings = settings
        self.validator = GroundingValidator()
        self.deterministic = DeterministicProvider()
        self.cfg = load_yaml("analyst").get("agent", {})
        # injectable httpx transports and sleep (unit tests only: no network, no real waiting)
        self.ollama_transport = ollama_transport
        self.groq_transport = groq_transport
        self.sleep = sleep

    def _llm(self, s: Settings):
        if s.provider == "ollama":
            return OllamaProvider(
                s.ollama_base_url,
                s.ollama_model,
                s.timeout_s,
                s.max_retries,
                s.ollama_tool_mode,
                transport=self.ollama_transport,
            )
        return GroqProvider(
            s.groq_api_key,
            s.groq_model,
            s.timeout_s,
            s.max_retries,
            s.groq_base_url,
            s.groq_max_wait_s,
            s.groq_rate_limit_retries,
            transport=self.groq_transport,
            sleep=self.sleep,
        )

    @property
    def settings(self) -> Settings:
        return self._settings or Settings.from_env()  # read per request: env changes need no restart

    def _sources(self, tb: Toolbox, context: dict | None) -> list:
        # tool results AND tool error texts (an error message may quote coordinates), the selected cell
        # (user input) and the configured place coordinates (shown to the LLM in its system prompt)
        return [*(c.result if c.ok else c.error for c in tb.calls), context or {}, tb.places]

    def _run(
        self, provider, question: str, context: dict | None, history: list[dict] | None = None
    ) -> tuple[str, str | None, Toolbox]:
        tb = Toolbox(self.store)
        ans = provider.answer(question, context, tb, history)
        return ans.text, ans.intent, tb

    def _check(self, text: str, tb: Toolbox, context: dict | None, user_text: str):
        g = self.validator.check(text, self._sources(tb, context), user_text)
        if not any(c.ok for c in tb.calls):
            # an answer about the map that used no tool output is unverified even when it contains no
            # numbers (eval run 1: a 1.5B model invented layer names this way)
            g.grounded = False
            g.unsupported = [*g.unsupported, "<no successful tool call>"]
        return g

    @staticmethod
    def _feedback(g) -> str:
        parts = ["Your answer failed the automatic grounding check and was not shown to the user."]
        if "<no successful tool call>" in g.unsupported:
            parts.append("You must call the tools and answer from their results.")
        nums = [u for u in g.unsupported if u != "<no successful tool call>"]
        if nums:
            parts.append(f"These numbers are not in any tool result of this conversation: {', '.join(nums)}.")
        if g.wording_violations:
            parts.append("Rule violations: " + " | ".join(g.wording_violations))
        if g.mislabeled:
            parts.append("Mislabelled numbers: " + " | ".join(g.mislabeled))
        parts.append(
            "Rewrite the answer using only numbers copied from tool results (call tools if needed); "
            "remove anything you cannot support."
        )
        return " ".join(parts)

    def _attempt(self, provider: str, model: str, stage: str, answer, g, tb: Toolbox, error=None) -> dict:
        """One entry of the response's ``attempts`` trace (every draft, error or withheld answer)."""
        return {
            "provider": provider,
            "model": model,
            "stage": stage,
            "ok": error is None and g is not None and g.grounded,
            "answer": answer,
            "grounding": g.as_dict() if g is not None else None,
            "tool_calls": [c.trace() for c in tb.calls],
            "error": error,
        }

    def _needs_location(self, question: str, context: dict | None, history: list[dict]) -> bool:
        """A cell-level question with no coordinates, place, selected cell or earlier located turn: ask
        which location is meant instead of letting the LLM pick one (eval C2.1, 2026-12-07)."""
        if context is not None or any(_location_of(t["question"]) for t in history):
            return False
        return route(question).intent == "needs_location"

    def _ask_llm(
        self, question: str, context: dict | None, history: list[dict], user_text: str
    ) -> _LlmOutcome:
        """LLM tool loop. A draft that fails grounding gets ``agent.max_regenerations`` rewrites, with the
        failed claims as feedback. ``text is None`` in the result means: use the deterministic answer."""
        s = self.settings
        prov = self._llm(s)
        tb = Toolbox(self.store)
        out = _LlmOutcome(toolbox=tb)
        rewrites_left = int(self.cfg.get("max_regenerations", 1)) if hasattr(prov, "revise") else 0
        try:
            text = prov.answer(question, context, tb, history).text
            while True:
                g = self._check(text, tb, context, user_text)
                stage = "regenerated" if out.regenerated else "initial"
                out.attempts.append(self._attempt(s.provider, s.model, stage, text, g, tb))
                if g.grounded or rewrites_left <= 0:
                    break
                rewrites_left -= 1
                out.regenerated = True
                log.info("analyst: regenerating after failed grounding %s", g.as_dict())
                text = prov.revise(text, self._feedback(g), tb).text
            if g.grounded:
                out.text = text
            else:
                out.fallback_reason = (
                    f"{s.provider} answer failed grounding (unsupported numbers {g.unsupported}, "
                    f"wording {g.wording_violations}, mislabeled {g.mislabeled})"
                )
        except ProviderError as e:  # timeout, rate limit, missing key, malformed reply, HTTP error
            out.fallback_reason = f"{s.provider} error: {e}"
            stage = "regenerated" if out.regenerated else "initial"
            out.attempts.append(self._attempt(s.provider, s.model, stage, None, None, tb, error=str(e)))
        if out.fallback_reason:
            log.warning("analyst fallback: %s", out.fallback_reason)
            if not s.fallback:
                raise AnalystUnavailable(out.fallback_reason)
        return out

    def ask(self, question: str, context: dict | None = None, history: list[dict] | None = None) -> dict:
        """Answer one question (the ``POST /ask`` and MCP ``ask_analyst`` contract).

        1. Policy-guarded questions and location-less cell questions get the deterministic answer.
        2. Otherwise an LLM provider answers with tools (bounded loop, one grounded rewrite).
        3. If it fails, the deterministic provider answers from the same tools (``fallback_used``).
        4. The final text is checked again; if still ungrounded it is withheld, never shown.
        """
        t0 = time.perf_counter()
        s = self.settings
        history = history or []
        # Numbers the user typed (this and earlier questions) may be repeated; earlier ANSWERS are
        # client-supplied and never count as evidence.
        user_text = " ".join([*(t["question"] for t in history), question])
        guarded = guard(question) is not None

        text = intent = tb = llm_model = None
        provider_used = "deterministic"
        attempts: list[dict] = []
        fallback_reason: str | None = None
        regenerated = False
        if not guarded and not self._needs_location(question, context, history):
            if s.provider in ("ollama", "groq"):
                llm = self._ask_llm(question, context, history, user_text)
                attempts, fallback_reason, regenerated = llm.attempts, llm.fallback_reason, llm.regenerated
                if llm.text is not None:
                    text, tb, intent = llm.text, llm.toolbox, "llm"
                    provider_used, llm_model = s.provider, s.model
            elif s.provider != "deterministic":
                fallback_reason = f"unknown LLM_PROVIDER {s.provider!r}; using deterministic"
                log.error(fallback_reason)

        if text is None:
            text, intent, tb = self._run(self.deterministic, question, context, history)
            if guarded:
                intent = intent or "guard"

        g = self.validator.check(text, self._sources(tb, context), user_text)
        if not g.grounded:
            # never show unsupported numbers: withhold the answer, keep the findings in the response
            log.error("final answer not grounded (provider %s): %s", provider_used, g.as_dict())
            withheld = "final answer failed grounding and was withheld"
            attempts.append(
                self._attempt(provider_used, llm_model or "rules", "withheld", None, g, tb, withheld)
            )
            text = (
                "I could not produce an answer whose numbers are all supported by this conversation's tool "
                "results, so I am not showing one. The map, explanations and targets are unaffected."
            )
            g = self.validator.check(text, self._sources(tb, context), user_text)
            g.grounded = False  # the request failed; the shown text itself makes no claims
        return {
            "answer": text,
            "provider": provider_used,
            "requested_provider": s.provider,
            "fallback_used": fallback_reason is not None,
            "fallback_reason": fallback_reason,
            "llm_model": llm_model,
            "regenerated": regenerated,
            "route": "policy_guard" if guarded else "tools",
            "intent": intent,
            "grounded": g.grounded,
            "grounding": g.as_dict(),
            "tool_calls": [c.trace() for c in tb.calls],
            "citations": citations(tb.calls),
            "attempts": attempts,
            "model_version": self.store.manifest["model_versions"]["baseline"],
            "latency_ms": round(1000 * (time.perf_counter() - t0), 1),
        }
