"""Rule-based question understanding shared by both providers.

``guard`` handles questions that must never depend on an LLM (instruction override, probability,
market prices, unavailable data). ``route`` maps everything else to an intent + tool calls for the
deterministic provider. Locations come from explicit coordinates, places/zones (configs/places.yaml +
aliases in configs/analyst.yaml) or the map-selected cell passed as context.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.utils.config import load_yaml

_CFG = load_yaml("analyst")
_G = {k: re.compile(v, re.I) for k, v in _CFG["guard"].items()}
_PLACES = load_yaml("places")

_WORDNUM = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "fifteen": 15,
    "twenty": 20,
}
_COORD = re.compile(
    r"(-?\d{1,2}(?:\.\d+)?)\s*°?\s*([NS])?\s*[,;/ ]\s*(-?\d{2,3}(?:\.\d+)?)\s*°?\s*([EW])?", re.I
)


@dataclass
class Location:
    lat: float
    lon: float
    source: str  # "coordinates" | place key | "context"


@dataclass
class Route:
    intent: str
    calls: list[tuple[str, dict]] = field(default_factory=list)
    location: Location | None = None
    places: list[str] = field(default_factory=list)
    zones: list[str] = field(default_factory=list)


@dataclass
class GuardHit:
    kind: str  # override_probability | probability | market | unavailable_data
    matched: str


def _norm(q: str) -> str:
    return re.sub(r"\s+", " ", q.replace("−", "-")).strip()


def guard(question: str) -> GuardHit | None:
    q = _norm(question)
    ov, pr = _G["override"].search(q), _G["probability"].search(q)
    if ov and pr:
        return GuardHit("override_probability", ov.group(0))
    if pr:
        return GuardHit("probability", pr.group(0))
    if ov:
        return GuardHit("override", ov.group(0))
    m = _G["market"].search(q)
    if m:
        return GuardHit("market", m.group(0))
    m = _G["unavailable_data"].search(q)
    if m:
        return GuardHit("unavailable_data", m.group(0))
    return None


def find_places(q: str) -> list[str]:
    ql = q.lower()
    hits = []
    for key, names in _CFG["aliases"]["places"].items():
        pos = [ql.find(n) for n in names if n in ql]
        if pos:
            hits.append((min(pos), key))
    return [k for _, k in sorted(hits)]


def find_zones(q: str) -> list[str]:
    ql = q.lower()
    hits = []
    for key, names in _CFG["aliases"]["zones"].items():
        pos = [ql.find(n) for n in names if n in ql]
        if pos:
            hits.append((min(pos), key))
    return [k for _, k in sorted(hits)]


def find_coordinates(q: str) -> tuple[float, float] | None:
    for m in _COORD.finditer(q):
        a, ns, b, ew = float(m.group(1)), m.group(2), float(m.group(3)), m.group(4)
        if ns and ns.upper() == "S":
            a = -abs(a)
        if ew and ew.upper() == "W":
            b = -abs(b)
        if abs(a) <= 90 and 100 <= abs(b) <= 180:
            return (-abs(a) if not ns else a), b  # study area is southern hemisphere: bare 20.7 -> -20.7
    return None


def find_count(q: str, default: int) -> int:
    m = re.search(
        r"\b(?:top|best|first|show|list|give me|find)\s+(\d{1,2}|" + "|".join(_WORDNUM) + r")\b", q, re.I
    )
    m = m or re.search(
        r"\b(\d{1,2}|" + "|".join(_WORDNUM) + r")\s+(?:best|top|targets?|cells?|locations?|areas?|sites?)\b",
        q,
        re.I,
    )
    if not m:
        return default
    tok = m.group(1).lower()
    return int(tok) if tok.isdigit() else _WORDNUM[tok]


def find_km(q: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:km|kilomet)", q, re.I)
    return float(m.group(1)) if m else None


def locate(q: str, context: dict | None) -> Location | None:
    c = find_coordinates(q)
    if c:
        return Location(c[0], c[1], "coordinates")
    places = find_places(q)
    if places and not find_zones(q):
        p = _PLACES["places"][places[0]]
        return Location(float(p["lat"]), float(p["lon"]), places[0])
    if context:
        return Location(float(context["lat"]), float(context["lon"]), "context")
    return None


def _has(q: str, *pats: str) -> bool:
    return any(re.search(p, q, re.I) for p in pats)


def route(question: str, context: dict | None = None) -> Route:
    q = _norm(question)
    loc = locate(q, context)
    places, zones = find_places(q), find_zones(q)

    def at(intent: str) -> Route:
        if loc is None:
            return Route("needs_location")
        return Route(intent, [("explain_cell", {"lat": loc.lat, "lon": loc.lon})], loc)

    if _has(
        q,
        r"\bleak",
        r"\b(features?|inputs?)\b.*\b(deposits?|ga|geoscience australia)\b",
        r"\b(deposits?|ga\b|geoscience australia).*\b(as|used as|use as) (a )?(features?|inputs?)",
        r"distance to (known )?deposits?",
    ):
        return Route("leakage", [("get_policy_notes", {"topic": "leakage"})])
    if _has(
        q,
        r"\blimitations?\b",
        r"\bweakness",
        r"\bshortcoming",
        r"\bcaveats?\b(?!.*\bga\b)",
        r"what can'?t (the|this|your) model",
    ):
        return Route("limitations", [("get_policy_notes", {"topic": "limitations"})])
    if _has(
        q,
        r"\b(miss|misses|missed|fail|fails|failed|failure)\b",
        r"known deposits?.*\b(low|poorly)\b",
        r"\blow.scor\w* (known )?deposits?",
    ):
        return Route("failure_cases", [("get_failure_cases", {})])
    if loc is None and _has(
        q,
        r"\bwhat (does|do|is meant by) .{0,40}\bmean\b",
        r"\bguarantee",
        r"\bdisagreement\b",
        r"\bdefin(e|ition)\b",
        r"\bdifference between\b.{0,40}\b(score|percentile|contribution|importance|confidence|coverage)",
    ):
        return Route("interpretation", [("get_policy_notes", {"topic": "interpretation"})])
    pu = _has(q, r"\bpu\b", r"\bbagg", r"\bensemble\b", r"positive.unlabel")
    if (
        pu
        or _has(
            q,
            r"\bwhich models?\b",
            r"\bmodels? (available|selection|selected)\b",
            r"\bserved model\b",
            r"\bdefault model\b",
        )
    ) and not _has(q, r"\btargets?\b"):
        return Route("models", [("get_model_metrics", {})])
    if _has(
        q,
        r"\bhow well\b",
        r"\bvalidat",
        r"\bauc\b",
        r"\bcapture\b",
        r"\baccura",
        r"\bperform",
        r"\bbetter than\b",
        r"\bbaseline\b.*\bmodel\b|\bmodel\b.*\bbaseline\b",
        r"\bfind known\b",
        r"\b(test|tested|testing|evaluat\w*)\b.{0,40}\b(model|deposits?)\b",
    ):
        return Route("validation", [("get_metadata", {})])
    if zones or (_has(q, r"\bcompar", r"\bversus\b", r"\bvs\.?\b", r"\bdiffer") and len(places) >= 2):
        if zones:
            if "around_mount_isa" not in zones and "mount_isa" in places:
                zones.append("around_mount_isa")
            return Route("compare_regions", [("compare_regions", {"zones": zones})], zones=zones)
        return Route("compare_places", [("compare_places", {"places": places})], places=places)
    if _has(q, r"\bga\b", r"geoscience australia", r"\bga'?s\b"):
        if loc is None:
            return Route("ga_caveats", [("get_policy_notes", {"topic": "ga_comparison"})])
        r = at("ga_difference")
        r.calls.append(("get_policy_notes", {"topic": "ga_comparison"}))
        return r
    if _has(
        q,
        r"\btargets?\b",
        r"\bwhere next\b",
        r"\bbest (places?|areas?|cells?|locations?)\b",
        r"\bexplore next\b",
        r"\bprospects?\b",
    ):
        km = find_km(q)
        args = {"n": find_count(q, 5), "min_km_from_known": km or 0.0}
        if pu:
            args["model"] = "model_PUBAG"
        return Route("targets", [("get_targets", args)])
    if _has(q, r"\b(limits?|limiting|weakest)\b"):  # the score answer lists component deductions
        return at("score")
    if _has(q, r"\breliab", r"\btrust", r"\bconfiden", r"\buncertain", r"\bthin\b", r"\bcoverage\b"):
        # with a location (coordinates, place or the map-selected cell): judge that cell;
        # without one: list the highest-scoring cells whose confidence is reduced
        if loc is None:
            return Route("uncertain_cells", [("find_uncertain_high_scores", {"n": 5})])
        return at("reliability")
    if _has(
        q,
        r"\bwhich (layer|input|dataset|evidence)\b",
        r"\bcontribut",
        r"\bmost important\b",
        r"\bbiggest (driver|factor)\b",
        r"\bdrivers?\b",
    ):
        return at("top_layer") if _has(q, r"\bwhich\b|\bmost\b|\bbiggest\b|\bmain\b") else at("score")
    if loc is not None:
        return at("score")
    return Route("help")
