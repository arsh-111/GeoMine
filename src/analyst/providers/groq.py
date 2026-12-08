"""Groq provider (OPT-IN hosted LLM; CLAUDE.md §1 amendment 2026-12-05). Off unless LLM_PROVIDER=groq and
GROQ_API_KEY is set; when enabled, the question and this request's tool outputs are sent to Groq.

Uses Groq's OpenAI-compatible chat completions API with native tool calling. Tool calls run on the
in-process Toolbox only. Rate limits (free tier): a 429 waits for ``retry-after`` / ``x-ratelimit-reset-*``
up to ``max_wait_s``, at most ``rate_limit_retries`` times; before each call the provider also paces
itself when the previous response reported few remaining tokens. Any failure raises ProviderError and the
service falls back to the deterministic provider.

Secret handling: the API key is only placed in the Authorization header. It is never logged, never part
of an exception message, and any response text quoted in an error is scrubbed of it.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable

import httpx

from src.analyst.providers.base import LLMProvider, ProviderAnswer, ProviderError
from src.analyst.providers.ollama import history_messages, system_prompt
from src.analyst.tools import Toolbox
from src.utils.config import load_yaml

log = logging.getLogger("analyst.groq")
_NUM = r"(\d+(?:\.\d+)?)"
_DUR = re.compile(rf"(?:{_NUM}h)?(?:{_NUM}m(?!s))?(?:{_NUM}s)?(?:{_NUM}ms)?$")


def parse_duration(v: str | None) -> float | None:
    """Seconds from Groq's reset headers ('7.66s', '2m59.5s', '120ms', '1h2m') or a plain number."""
    if not v:
        return None
    v = v.strip()
    try:
        return float(v)
    except ValueError:
        pass
    m = _DUR.fullmatch(v)
    if not m or not any(m.groups()):
        return None
    h, mi, s, ms = (float(x) if x else 0.0 for x in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


class GroqProvider(LLMProvider):
    name = "groq"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_s: float,
        max_retries: int,
        base_url: str | None = None,
        max_wait_s: float | None = None,
        rate_limit_retries: int | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        cfg = load_yaml("analyst")["groq"]
        self._key = api_key or ""
        self.model = model
        self.timeout_s = float(timeout_s)
        self.max_retries = max(int(max_retries), 1)
        self.base_url = (base_url or cfg["base_url"]).rstrip("/")
        self.max_wait_s = float(cfg["max_wait_s"] if max_wait_s is None else max_wait_s)
        self.rate_limit_retries = int(
            cfg["rate_limit_retries"] if rate_limit_retries is None else rate_limit_retries
        )
        self.min_tokens = int(cfg["min_remaining_tokens"])
        self.max_rounds = int(cfg["max_tool_rounds"])
        self.temperature = float(cfg["temperature"])
        self.transport = transport
        self.sleep = sleep
        self._pace_s = 0.0  # wait requested by the previous response's rate-limit headers

    def __repr__(self) -> str:  # never show the key
        return f"GroqProvider(model={self.model!r}, base_url={self.base_url!r})"

    def _scrub(self, text: str) -> str:
        return text.replace(self._key, "***") if self._key else text

    # ------------------------------------------------------------------ HTTP ----------------------------
    def _wait_for(self, r: httpx.Response) -> float | None:
        h = r.headers
        for name in ("retry-after", "x-ratelimit-reset-tokens", "x-ratelimit-reset-requests"):
            s = parse_duration(h.get(name))
            if s is not None:
                return s
        return None

    def _note_budget(self, r: httpx.Response) -> None:
        try:
            remaining = int(r.headers.get("x-ratelimit-remaining-tokens", ""))
        except ValueError:
            self._pace_s = 0.0
            return
        reset = parse_duration(r.headers.get("x-ratelimit-reset-tokens")) or 0.0
        self._pace_s = reset if remaining < self.min_tokens else 0.0

    def _chat(self, messages: list[dict], tools: list[dict]) -> dict:
        body = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": self.temperature,
        }
        headers = {"Authorization": f"Bearer {self._key}"}
        if self._pace_s > 0:
            if self._pace_s > self.max_wait_s:
                raise ProviderError(
                    f"Groq rate limited: token budget resets in {self._pace_s:.1f} s "
                    f"(> GROQ_MAX_WAIT_S {self.max_wait_s:g} s)"
                )
            log.info("groq pacing: waiting %.1f s for the token budget", self._pace_s)
            self.sleep(self._pace_s)
            self._pace_s = 0.0
        errors = rate_limited = 0
        while True:
            try:
                with httpx.Client(timeout=self.timeout_s, transport=self.transport) as c:
                    r = c.post(f"{self.base_url}/chat/completions", json=body, headers=headers)
            except httpx.HTTPError as e:
                errors += 1
                log.warning("groq attempt failed: %s", type(e).__name__)
                if errors > self.max_retries:
                    raise ProviderError(
                        f"Groq unavailable after {errors} attempts (timeout {self.timeout_s:g} s): "
                        f"{type(e).__name__}"
                    ) from None
                continue
            if r.status_code == 429:
                rate_limited += 1
                wait = self._wait_for(r)
                if rate_limited > self.rate_limit_retries:
                    raise ProviderError(f"Groq rate limited (429) after {rate_limited} attempts")
                if wait is None or wait > self.max_wait_s:
                    shown = "unknown" if wait is None else f"{wait:.1f} s"
                    raise ProviderError(
                        f"Groq rate limited (429): reset in {shown} (> GROQ_MAX_WAIT_S {self.max_wait_s:g} s)"
                    )
                log.info(
                    "groq 429: waiting %.1f s (rate-limit retry %d/%d)",
                    wait,
                    rate_limited,
                    self.rate_limit_retries,
                )
                self.sleep(wait)
                continue
            if r.status_code >= 500:
                errors += 1
                log.warning("groq server error %d", r.status_code)
                if errors > self.max_retries:
                    raise ProviderError(f"Groq server error {r.status_code} after {errors} attempts")
                continue
            if r.status_code >= 400:  # bad key / model / request: retrying will not help
                raise ProviderError(f"Groq HTTP {r.status_code}: {self._scrub(r.text[:200])}")
            self._note_budget(r)
            try:
                return r.json()["choices"][0]["message"]
            except (ValueError, KeyError, IndexError, TypeError):
                raise ProviderError("Groq returned an unexpected response body") from None

    # ------------------------------------------------------------------ loop ----------------------------
    @staticmethod
    def parse_calls(msg: dict) -> list[tuple[str, str, dict]]:
        out = []
        for tc in msg.get("tool_calls") or []:
            f = tc.get("function") or {}
            raw = f.get("arguments") or "{}"
            try:
                args = json.loads(raw) if isinstance(raw, str) else dict(raw)
                if not isinstance(args, dict):
                    raise ValueError("arguments are not an object")
            except (ValueError, TypeError):
                raise ProviderError(f"malformed tool arguments from model: {str(raw)[:120]!r}") from None
            args = {k: v for k, v in args.items() if k}  # gpt-oss sometimes sends {"": ""} for no arguments
            out.append((str(tc.get("id") or ""), str(f.get("name")), args))
        return out

    def answer(
        self, question: str, context: dict | None, toolbox: Toolbox, history: list[dict] | None = None
    ) -> ProviderAnswer:
        if not self._key:
            raise ProviderError("GROQ_API_KEY is not set")
        if not self.model:
            raise ProviderError("GROQ_MODEL is not set")
        self._messages = [
            {"role": "system", "content": system_prompt(toolbox, context, "native")},
            *history_messages(history),
            {"role": "user", "content": question},
        ]
        return self._loop(toolbox)

    def revise(self, answer: str, feedback: str, toolbox: Toolbox) -> ProviderAnswer:
        """One correction round in the same conversation (tool results stay in context): the rejected
        answer plus the validator's findings go back to the model, which may call tools again."""
        self._messages += [
            {"role": "assistant", "content": answer},
            {"role": "user", "content": feedback},
        ]
        return self._loop(toolbox)

    def _loop(self, toolbox: Toolbox) -> ProviderAnswer:
        messages = self._messages
        tools = toolbox.schemas()
        for _ in range(self.max_rounds + 1):
            msg = self._chat(messages, tools)
            content = (msg.get("content") or "").strip()
            calls = self.parse_calls(msg)
            if not calls:
                if not content:
                    raise ProviderError("empty response from model (no text and no tool call)")
                return ProviderAnswer(content, "llm")
            messages.append(
                {"role": "assistant", "content": msg.get("content") or "", "tool_calls": msg["tool_calls"]}
            )
            for call_id, name, args in calls:
                c = toolbox.call(name, args)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "content": json.dumps(c.result if c.ok else {"error": c.error}),
                    }
                )
        raise ProviderError(f"no final answer after {self.max_rounds} tool rounds")
