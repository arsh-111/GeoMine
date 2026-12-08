"""Numeric-grounding validator (CLAUDE.md §11).

Every number in an answer must be supported by a number in this conversation's tool outputs, the user's
question, or a whitelisted constant (configs/analyst.yaml). Matching respects the precision the number is
shown with (20.70 matches -20.6977; 72 % matches 0.72). Probability-style wording and misreadings (AUC as
accuracy, guaranteed targets, confirmed negatives) are flagged unless the sentence negates them. A number
labelled as a score / percentile / AUC must not match only tool values of a different kind (a percentile
presented as a score). The validator never edits the answer: it only reports.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from src.utils.config import load_yaml

log = logging.getLogger("analyst.grounding")

# A number token: optional sign (ASCII or unicode minus), digits, optional thousands groups and decimals.
_NUM = re.compile(r"(?<![\w.])([-−+]?)(\d{1,3}(?:[,   ]\d{3})+|\d+)(\.\d+)?")
_THOUSANDS = re.compile(r"[,   ]")  # "17,428" / "17 428" (narrow no-break space) = 17428
# Suffixes that keep a token a quantity ("10th", "2km", "72%", "37pts", "20.7S" / "140.5E").
_OK_SUFFIX = re.compile(r"^(st|nd|rd|th|km|m|pts?|x|%|[NSEW]\b|°)", re.I)
# Identifier-like tokens are not quantities: cell ids, layer codes, EPSG codes, version hashes, Q-numbers.
_IDENT = re.compile(
    r"\bc_\d+_\d+\b|\b[A-Za-z]+[_-]?[0-9a-f]{6,}\b|\b[SDPTQR]\d+[a-z]?\d*\b|\bEPSG:\d+\b|@\d+",
)

_PCTL = re.compile(r"\bp(\d{1,3}(?:\.\d+)?)\b")

# Labelled quantities in answers: (kind, regex; the number is the first non-empty group).
_V = r"(\d+(?:\.\d+)?|\.\d+)"
_LABELLED = [
    (
        "score",
        re.compile(
            rf"\bscores?\b(?:\s+(?:of|is|was|at|=|:))?\s*(?:about\s+)?{_V}(?!\d|\.\d|\s*(?:st|nd|rd|th)\b)",
            re.I,
        ),
    ),
    (
        "percentile",
        re.compile(
            rf"\bpercentile\b(?:\s+(?:of|is|was|rank|=|:))?\s*p?{_V}|\b{_V}(?:st|nd|rd|th)?\s+percentile\b",
            re.I,
        ),
    ),
    ("auc", re.compile(rf"\b(?:ROC[- ])?AUC\b(?:\s+(?:of|is|was|=|:))?\s*{_V}", re.I)),
]
# Which tool-output keys hold which kind of value (numbers under other keys or inside text are untyped).
_KIND_OF_KEY = [
    ("percentile", re.compile(r"percentile|^pct|_pct")),
    ("auc", re.compile(r"auc")),
    ("score", re.compile(r"score")),
]


@dataclass(frozen=True)
class Number:
    text: str
    value: float  # absolute value (signs are not compared)
    decimals: int
    percent: bool


@dataclass
class GroundingResult:
    grounded: bool
    numbers_checked: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    wording_violations: list[str] = field(default_factory=list)
    mislabeled: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "grounded": self.grounded,
            "numbers_checked": self.numbers_checked,
            "unsupported": self.unsupported,
            "wording_violations": self.wording_violations,
            "mislabeled": self.mislabeled,
        }


def extract_numbers(text: str) -> list[Number]:
    """Quantities in free text, skipping identifier-like tokens (c_374_399, S6, EPSG:3577, hashes)."""
    masked = _IDENT.sub(lambda m: " " * len(m.group(0)), text)
    masked = _PCTL.sub(lambda m: " " + m.group(1), masked)  # "p91" is a percentile: check the 91
    out: list[Number] = []
    for m in _NUM.finditer(masked):
        after = masked[m.end() :]
        stripped = after.lstrip()
        if after[:1].isalpha() and not _OK_SUFFIX.match(after):
            continue  # glued to letters: part of a word/identifier
        digits = _THOUSANDS.sub("", m.group(2))
        dec = m.group(3) or ""
        pct = stripped.startswith("%") or stripped.lower().startswith("percent")
        out.append(
            Number(
                text=f"{m.group(1)}{m.group(2)}{dec}{'%' if pct else ''}",
                value=abs(float(digits + dec)),
                decimals=max(len(dec) - 1, 0),
                percent=pct,
            )
        )
    return out


def payload_numbers(obj) -> list[float]:
    """All numeric leaves of a JSON-like payload, plus numbers written inside its strings."""
    acc: list[float] = []

    def walk(x) -> None:
        if isinstance(x, bool) or x is None:
            return
        if isinstance(x, (int, float)):
            acc.append(abs(float(x)))
        elif isinstance(x, str):
            acc.extend(n.value for n in extract_numbers(x))
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)

    walk(obj)
    return acc


def keyed_numbers(obj, key: str = "") -> list[tuple[str | None, float]]:
    """(kind, value) for every numeric leaf: kind from the nearest key (score / percentile / auc) or None."""
    if isinstance(obj, bool) or obj is None:
        return []
    if isinstance(obj, (int, float)):
        kind = next((kd for kd, rx in _KIND_OF_KEY if rx.search(key.lower())), None)
        return [(kind, abs(float(obj)))]
    if isinstance(obj, str):
        return [(None, n.value) for n in extract_numbers(obj)]
    out: list[tuple[str | None, float]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += keyed_numbers(v, str(k))
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out += keyed_numbers(v, key)
    return out


class GroundingValidator:
    def __init__(self, cfg: dict | None = None):
        cfg = cfg or load_yaml("analyst")["grounding"]
        self.slack = float(cfg["abs_slack"])
        self.small_max = int(cfg["small_integers_max"])
        self.constants = [float(c["value"]) for c in cfg["constants"]]
        self.forbidden = re.compile(cfg["forbidden_wording"], re.I)
        self.negation = re.compile(cfg["negations"], re.I)
        self.misreadings = [
            (re.compile(m["pattern"], re.I), m["why"]) for m in cfg.get("misinterpretations", [])
        ]

    def _supported(self, n: Number, sources: list[float]) -> bool:
        tol = 0.5 * 10 ** (-n.decimals) + self.slack
        if any(abs(n.value - s) <= tol for s in sources):
            return True
        # "72 %" may quote a 0-1 fraction (capture rate 0.72)
        return n.percent and any(abs(n.value - 100 * s) <= tol for s in sources if s <= 1.0)

    def wording(self, answer: str) -> list[str]:
        bad = []
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer):
            if self.negation.search(sentence):
                continue
            if self.forbidden.search(sentence):
                bad.append(sentence.strip()[:160])
            for rx, why in self.misreadings:
                if rx.search(sentence):
                    bad.append(f"{sentence.strip()[:120]} [{why}]")
        return bad

    def mislabels(self, answer: str, keyed: list[tuple[str | None, float]]) -> list[str]:
        """Labelled numbers whose only matching tool values are of another kind (a percentile shown as a
        score). Numbers that match nothing are left to the unsupported-number check."""
        bad = []
        for kind, rx in _LABELLED:
            for m in rx.finditer(answer):
                found = extract_numbers(next(g for g in m.groups() if g))
                if not found:
                    continue
                n = found[0]
                tol = 0.5 * 10 ** (-n.decimals) + self.slack
                kinds = {kd for kd, v in keyed if abs(n.value - v) <= tol}
                if kinds and kind not in kinds and None not in kinds:
                    bad.append(f"{m.group(0).strip()} (tool value is a {'/'.join(sorted(kinds))})")
        return bad

    def check(self, answer: str, tool_payloads: Iterable, question: str = "") -> GroundingResult:
        payloads = list(tool_payloads)
        sources = payload_numbers(payloads)
        sources += [n.value for n in extract_numbers(question)] + self.constants
        nums = extract_numbers(answer)
        unsupported = [
            n.text
            for n in nums
            if not (n.decimals == 0 and n.value <= self.small_max)  # counts, ordinals, '10 %' area shares
            and not self._supported(n, sources)
        ]
        wording = self.wording(answer)
        mislabeled = self.mislabels(answer, keyed_numbers(payloads))
        res = GroundingResult(
            grounded=not unsupported and not wording and not mislabeled,
            numbers_checked=[n.text for n in nums],
            unsupported=unsupported,
            wording_violations=wording,
            mislabeled=mislabeled,
        )
        if not res.grounded:
            log.warning(
                "grounding failed: unsupported=%s wording=%s mislabeled=%s", unsupported, wording, mislabeled
            )
        return res
