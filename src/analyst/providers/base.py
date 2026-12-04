"""Common provider interface. A provider answers one question using only the Toolbox's tools; every
tool call is recorded on the toolbox (the trace and the grounding sources)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.analyst.tools import Toolbox


class ProviderError(Exception):
    """Provider unavailable / timed out / produced unusable output (triggers the fallback)."""


@dataclass
class ProviderAnswer:
    text: str
    intent: str | None = None


class LLMProvider(ABC):
    name: str

    @abstractmethod
    def answer(self, question: str, context: dict | None, toolbox: Toolbox) -> ProviderAnswer:
        """Answer ``question`` (optional map-selected cell in ``context``) using ``toolbox`` tools."""
