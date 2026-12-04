"""Analyst orchestration: policy guard -> provider -> grounding validator -> deterministic fallback.

* Guarded questions (instruction override, probability, prices, unavailable data) are always answered
  by the deterministic provider, whatever LLM_PROVIDER says.
* An ollama answer is accepted only if it is grounded; otherwise (or on timeout / error) the deterministic
  answer is returned with ``fallback_used`` and the reason, when LLM_FALLBACK_TO_DETERMINISTIC=true.
* A final answer that fails grounding is returned labelled ``grounded: false`` (logged), never as grounded.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass

from src.analyst.grounding import GroundingValidator
from src.analyst.providers.base import ProviderError
from src.analyst.providers.deterministic import DeterministicProvider
from src.analyst.providers.ollama import OllamaProvider
from src.analyst.router import guard
from src.analyst.tools import Toolbox, citations
from src.api.store import ArtefactStore

log = logging.getLogger("analyst")


class AnalystUnavailable(Exception):
    """LLM failed and fallback is disabled (-> HTTP 503)."""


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
        )


class Analyst:
    def __init__(self, store: ArtefactStore, settings: Settings | None = None, ollama_transport=None):
        self.store = store
        self._settings = settings
        self.validator = GroundingValidator()
        self.deterministic = DeterministicProvider()
        self.ollama_transport = ollama_transport  # injectable httpx transport (unit tests only)

    @property
    def settings(self) -> Settings:
        return self._settings or Settings.from_env()  # read per request: env changes need no restart

    def _sources(self, tb: Toolbox, context: dict | None) -> list:
        # tool results AND tool error texts (an error message may quote coordinates), the selected cell
        # (user input) and the configured place coordinates (shown to the LLM in its system prompt)
        return [*(c.result if c.ok else c.error for c in tb.calls), context or {}, tb.places]

    def _run(self, provider, question: str, context: dict | None) -> tuple[str, str | None, Toolbox]:
        tb = Toolbox(self.store)
        ans = provider.answer(question, context, tb)
        return ans.text, ans.intent, tb

    def ask(self, question: str, context: dict | None = None) -> dict:
        t0 = time.perf_counter()
        s = self.settings
        attempts: list[dict] = []
        fallback_reason: str | None = None
        guarded = guard(question) is not None

        text = intent = tb = None
        provider_used = "deterministic"
        if not guarded and s.provider == "ollama":
            prov = OllamaProvider(
                s.ollama_base_url,
                s.ollama_model,
                s.timeout_s,
                s.max_retries,
                s.ollama_tool_mode,
                transport=self.ollama_transport,
            )
            tb = Toolbox(self.store)
            try:
                text = prov.answer(question, context, tb).text
                g = self.validator.check(text, self._sources(tb, context), question)
                if not any(c.ok for c in tb.calls):
                    # an answer about the map that used no tool output is unverified even when it
                    # contains no numbers (eval run 1: a 1.5B model invented layer names this way)
                    g.grounded = False
                    g.unsupported = [*g.unsupported, "<no successful tool call>"]
                attempts.append(
                    {
                        "provider": "ollama",
                        "model": s.ollama_model,
                        "ok": g.grounded,
                        "answer": text,
                        "grounding": g.as_dict(),
                        "tool_calls": [c.trace() for c in tb.calls],
                        "error": None,
                    }
                )
                if g.grounded:
                    provider_used, intent = "ollama", "llm"
                else:
                    fallback_reason = (
                        f"ollama answer failed grounding (unsupported numbers {g.unsupported}, "
                        f"wording {g.wording_violations})"
                    )
            except ProviderError as e:
                fallback_reason = f"ollama error: {e}"
                attempts.append(
                    {
                        "provider": "ollama",
                        "model": s.ollama_model,
                        "ok": False,
                        "answer": None,
                        "grounding": None,
                        "tool_calls": [c.trace() for c in tb.calls],
                        "error": str(e),
                    }
                )
            if fallback_reason:
                log.warning("analyst fallback: %s", fallback_reason)
                if not s.fallback:
                    raise AnalystUnavailable(fallback_reason)
                text = None
        elif not guarded and s.provider != "deterministic":
            fallback_reason = f"unknown LLM_PROVIDER {s.provider!r}; using deterministic"
            log.error(fallback_reason)

        if text is None:
            text, intent, tb = self._run(self.deterministic, question, context)
            if guarded:
                intent = intent or "guard"

        g = self.validator.check(text, self._sources(tb, context), question)
        if not g.grounded:
            log.error("final answer not grounded (provider %s): %s", provider_used, g.as_dict())
        return {
            "answer": text,
            "provider": provider_used,
            "requested_provider": s.provider,
            "fallback_used": fallback_reason is not None,
            "fallback_reason": fallback_reason,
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
