"""Analyst tools: thin wrappers over the same in-process service functions the API routes use
(src/api/services.py), with the same argument limits. No database, raw-query or network access.

Every tool returns a compact JSON-able payload. The numbers an answer may state come only from these
payloads (checked by src/analyst/grounding.py).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from src.api import services
from src.api.store import ArtefactStore
from src.models.baseline import COMPONENTS
from src.utils.config import load_yaml

log = logging.getLogger("analyst.tools")


class ToolError(Exception):
    """Invalid tool arguments or a point without data; the message is shown to the model/user."""


@dataclass
class ToolCall:
    name: str
    args: dict
    ok: bool
    ms: float
    result: Any = None
    error: str | None = None

    def trace(self) -> dict:
        return {
            "name": self.name,
            "args": self.args,
            "ok": self.ok,
            "ms": round(self.ms, 1),
            "error": self.error,
        }


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict  # JSON schema (object)
    fn: Callable[..., Any]

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


def _r(x: float, nd: int = 3) -> float:
    return round(float(x), nd)


class Toolbox:
    """Tool registry bound to one artefact store; records every call for the trace and grounding."""

    def __init__(self, store: ArtefactStore):
        self.store = store
        self.sa = load_yaml("data_sources")["study_area"]
        places = load_yaml("places")
        self.places: dict = places["places"]
        self.zones: dict = places["zones"]
        self.notes: dict = load_yaml("analyst")["policy_notes"]
        tcfg = load_yaml("explanations")["targets"]
        self.max_n = int(tcfg["max_n"])
        self.sep_km = float(tcfg["default_min_separation_km"])
        self.calls: list[ToolCall] = []
        self.tools: dict[str, Tool] = {t.name: t for t in self._build()}

    # ------------------------------------------------------------------ registry ----------------------
    def _build(self) -> list[Tool]:
        latlon = {
            "lat": {"type": "number", "description": "latitude, decimal degrees (negative = south)"},
            "lon": {"type": "number", "description": "longitude, decimal degrees east"},
        }
        return [
            Tool(
                "explain_cell",
                "Score (0-100 relative ranking), regional percentile, 4 component values, top 3 drivers, "
                "the single largest contributing layer, coverage/confidence (missing and thin "
                "layers) and the "
                "read-only GA reference values for the 2 km cell at lat/lon.",
                {"type": "object", "properties": latlon, "required": ["lat", "lon"]},
                self.explain_cell,
            ),
            Tool(
                "get_cell",
                "Short summary (score, percentile, components, confidence label) of the 2 km cell at "
                "lat/lon. "
                "It has no drivers and no missing/thin layer names: for why, reliability or GA comparisons "
                "use explain_cell.",
                {"type": "object", "properties": latlon, "required": ["lat", "lon"]},
                self.get_cell,
            ),
            Tool(
                "get_targets",
                "Top-ranked spatially separated target cells with coordinates, score and a one-line reason. "
                "min_km_from_known removes cells closer than this to any known deposit (post-hoc filter).",
                {
                    "type": "object",
                    "properties": {
                        "n": {"type": "integer", "description": f"number of targets, 1-{self.max_n}"},
                        "min_km_from_known": {"type": "number", "description": "km, default 0"},
                        "model": {
                            "type": "string",
                            "enum": ["baseline", "model_PUBAG"],
                            "description": "ranking model: baseline (served, default) or model_PUBAG "
                            "(experimental PU bagging)",
                        },
                    },
                    "required": ["n"],
                },
                self.get_targets,
            ),
            Tool(
                "get_metadata",
                "Region, grid, model versions and spatial-CV validation metrics (AUC, capture rate at "
                "5/10/20 % of area, number of deposits tested) for the baseline, Model A/B and GA's maps.",
                {"type": "object", "properties": {}},
                self.get_metadata,
            ),
            Tool(
                "get_model_metrics",
                "Every available model (baseline = served score, Model A, Model B, PU bagging) with its "
                "role, version, explanation method, out-of-fold spatial-CV metrics (mean-fold AUC, worst "
                "fold, capture rates) and the model-selection rule outcome.",
                {"type": "object", "properties": {}},
                self.get_model_metrics,
            ),
            Tool(
                "compare_regions",
                "Side-by-side statistics of named zones: " + ", ".join(self.zones) + ".",
                {
                    "type": "object",
                    "properties": {
                        "zones": {"type": "array", "items": {"type": "string", "enum": list(self.zones)}}
                    },
                    "required": ["zones"],
                },
                self.compare_regions,
            ),
            Tool(
                "compare_places",
                "Explain and compare the cells at named places: " + ", ".join(self.places) + ".",
                {
                    "type": "object",
                    "properties": {
                        "places": {"type": "array", "items": {"type": "string", "enum": list(self.places)}}
                    },
                    "required": ["places"],
                },
                self.compare_places,
            ),
            Tool(
                "get_failure_cases",
                "Known IOCG deposit cells that rank low out-of-fold in spatial CV, with data-based reasons.",
                {"type": "object", "properties": {}},
                self.get_failure_cases,
            ),
            Tool(
                "find_uncertain_high_scores",
                "Highest-scoring cells whose confidence is reduced (thin or missing layers, edge, unstable).",
                {
                    "type": "object",
                    "properties": {"n": {"type": "integer", "description": "1-10, default 5"}},
                },
                self.find_uncertain_high_scores,
            ),
            Tool(
                "get_policy_notes",
                "Project rules and definitions: topic 'leakage' (what is and is not used as features), "
                "'limitations', 'ga_comparison', or 'interpretation' (what score, percentile, components, "
                "contributions, coverage confidence, PU disagreement, AUC and targets mean).",
                {
                    "type": "object",
                    "properties": {"topic": {"type": "string", "enum": list(self.notes)}},
                    "required": ["topic"],
                },
                self.get_policy_notes,
            ),
        ]

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self.tools.values()]

    def call(self, name: str, args: dict | None) -> ToolCall:
        args = dict(args or {})
        t0 = time.perf_counter()
        tool = self.tools.get(name)
        try:
            if tool is None:
                raise ToolError(f"unknown tool {name!r}; available: {', '.join(self.tools)}")
            result = tool.fn(**args)
            call = ToolCall(name, args, True, 1000 * (time.perf_counter() - t0), result=result)
        except ToolError as e:
            call = ToolCall(name, args, False, 1000 * (time.perf_counter() - t0), error=str(e))
        except TypeError as e:  # wrong/unknown argument names from a model
            call = ToolCall(name, args, False, 1000 * (time.perf_counter() - t0), error=f"bad arguments: {e}")
        log.info("tool %s %s ok=%s %.1f ms", name, args, call.ok, call.ms)
        self.calls.append(call)
        return call

    # ------------------------------------------------------------------ validation helpers -------------
    def _latlon(self, lat, lon) -> tuple[float, float]:
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            raise ToolError("lat and lon must be numbers") from None
        sa = self.sa
        if not (sa["lat_min"] <= lat <= sa["lat_max"] and sa["lon_min"] <= lon <= sa["lon_max"]):
            raise ToolError(
                f"({lat}, {lon}) is outside the study area (lat {sa['lat_min']}..{sa['lat_max']}, "
                f"lon {sa['lon_min']}..{sa['lon_max']})"
            )
        return lat, lon

    def _explanation(self, lat, lon):
        lat, lon = self._latlon(lat, lon)
        try:
            return services.explain(self.store, lat, lon)
        except services.NotInGrid as e:
            raise ToolError(str(e)) from None

    # ------------------------------------------------------------------ tools --------------------------
    def explain_cell(self, lat, lon) -> dict:
        e = self._explanation(lat, lon)
        lp = e.decomposition.layer_points
        top = max(lp.items(), key=lambda kv: kv[1]) if lp else None
        cat = self.store.catalogue
        return {
            "cell_id": e.cell_id,
            "lat": _r(e.lat, 4),
            "lon": _r(e.lon, 4),
            "score": _r(e.score, 1),
            "percentile": _r(e.percentile, 1),
            "components": {c: _r(getattr(e.components, c), 2) for c in COMPONENTS},
            "component_deductions_pts": {
                c: _r(getattr(e.decomposition.deductions, c), 1) for c in COMPONENTS
            },
            "top_drivers": e.top_drivers,
            "top_layer": None
            if top is None
            else {
                "layer": top[0],
                "component": cat[top[0]]["component"],
                "points": _r(top[1], 1),
                "description": cat[top[0]]["note"],
                "source_data": cat[top[0]]["source_data"],
            },
            "coverage": {
                "confidence": e.coverage.confidence,
                "missing_layers": e.coverage.missing_layers,
                "thin_layers": e.coverage.thin_layers,
                "flags": e.coverage.flags,
                "reasons": e.coverage.reasons,
            },
            "ga_reference": {
                "comprehensive": _r(e.reference.ga_potential.comprehensive.final),
                "consistently_mapped": _r(e.reference.ga_potential.consistently_mapped.final),
                "comprehensive_components": {
                    c: _r(getattr(e.reference.ga_potential.comprehensive.components, c)) for c in COMPONENTS
                },
                "note": e.reference.note,
            },
            "model_A_percentile": _r(e.ml.model_A.percentile, 1),
            "model_B_percentile": _r(e.ml.model_B.percentile, 1),
            **(
                {}
                if e.ml.model_PUBAG is None
                else {
                    "model_PUBAG": {
                        "role": "experimental comparison (not the served score)",
                        "percentile": _r(e.ml.model_PUBAG.percentile, 1),
                        "member_percentile_std": _r(
                            e.ml.model_PUBAG.ensemble_disagreement.member_percentile_std, 1
                        ),
                        "top_drivers": e.ml.model_PUBAG.top_drivers,
                        "disagreement_note": e.ml.model_PUBAG.ensemble_disagreement.note,
                    }
                }
            ),
            "interpretation": e.interpretation,
            "model_version": e.model_version,
        }

    def get_cell(self, lat, lon) -> dict:
        lat, lon = self._latlon(lat, lon)
        try:
            c = services.cell(self.store, lat, lon)
        except services.NotInGrid as e:
            raise ToolError(str(e)) from None
        d = c.model_dump()
        d["score"], d["percentile"] = _r(d["score"], 1), _r(d["percentile"], 1)
        d["components"] = {k: _r(v, 2) for k, v in d["components"].items()}
        return d

    def get_targets(self, n=5, min_km_from_known=0.0, model="baseline") -> dict:
        try:
            n, km = int(n), float(min_km_from_known or 0.0)
        except (TypeError, ValueError):
            raise ToolError("n must be an integer and min_km_from_known a number") from None
        if not 1 <= n <= self.max_n or not 0 <= km <= 500:
            raise ToolError(f"n must be 1-{self.max_n} and min_km_from_known 0-500")
        if model not in ("baseline", "model_PUBAG"):
            raise ToolError("model must be 'baseline' or 'model_PUBAG'")
        try:
            r = services.targets(self.store, n, km, None, self.sep_km, False, model)
        except services.NotInGrid as e:
            raise ToolError(str(e)) from None
        return {
            "model": r.model,
            "n_returned": r.n_returned,
            "min_km_from_known": km,
            "min_separation_km": r.min_separation_km,
            "ranking": r.ranking,
            "targets": [
                {
                    "rank": t.rank,
                    "cell_id": t.cell_id,
                    "lat": _r(t.lat, 3),
                    "lon": _r(t.lon, 3),
                    "score": _r(t.score, 1),
                    "percentile": _r(t.percentile, 1),
                    "confidence": t.confidence,
                    "km_from_nearest_known_deposit": _r(t.dist_any_deposit_km, 1),
                    "reason": t.reason,
                    **({} if t.model_percentile is None else {"model_percentile": _r(t.model_percentile, 1)}),
                }
                for t in r.targets
            ],
            "interpretation": r.interpretation,
        }

    def get_metadata(self) -> dict:
        m = services.meta(self.store)
        v = m.validation
        return {
            "region": m.region["name"],
            "grid": {"cell_size_km": m.grid["cell_size_m"] / 1000, "n_valid_cells": m.grid["n_valid_cells"]},
            "primary_score": m.primary_score,
            "served_model": v.get("served_model", m.primary_score),
            "model_versions": m.model_versions,
            "validation": {
                "method": v["method"],
                "n_deposits_tested": v["n_deposits_tested"],
                "n_positive_cells_tested": v["n_positive_cells_tested"],
                "primary_metric": v["primary_metric"],
                "metrics": v["metrics"],
                "ga_caveat": v["ga_caveat"],
            },
            "confidence_counts": m.confidence_counts,
            "interpretation": m.interpretation,
        }

    def get_model_metrics(self) -> dict:
        r = services.models(self.store)
        keep = (
            "mean_fold_auc",
            "worst_fold_auc",
            "auc",
            "capture@5",
            "capture@10",
            "capture@20",
            "n_pos_cells",
        )
        out = []
        for m in r.models:
            v = {
                k: (_r(m.validation[k]) if isinstance(m.validation.get(k), float) else m.validation.get(k))
                for k in keep
                if k in m.validation
            }
            d = {
                "name": m.name,
                "role": m.role,
                "version": m.version,
                "description": m.description,
                "explanation_method": m.attribution,
                "validation_out_of_fold": v,
            }
            if m.selection:
                d["selection"] = {
                    "delta_mean_fold_auc_vs_served": _r(m.selection["delta_mean_fold_auc"]),
                    "ci_95": [_r(x) for x in m.selection["ci_95"]],
                    "qualifies": m.selection["qualifies"],
                    "failed_checks": m.selection["failed_checks"],
                }
            out.append(d)
        return {
            "served_model": r.served_model,
            "selection_rule": r.selection_rule,
            "models": out,
            "interpretation": r.interpretation,
        }

    def compare_regions(self, zones) -> dict:
        if isinstance(zones, str):
            zones = [zones]
        bad = [z for z in zones or [] if z not in self.zones]
        if not zones or bad:
            raise ToolError(f"zones must be from {list(self.zones)}; got {zones}")
        t = self.store.table
        out = {}
        for z in zones:
            w, s, e, n = self.zones[z]["bbox"]
            sub = t[(t.lon >= w) & (t.lon <= e) & (t.lat >= s) & (t.lat <= n)]
            if sub.empty:
                out[z] = {"bbox": [w, s, e, n], "n_cells": 0}
                continue
            best = sub.loc[sub.score.idxmax()]
            conf = sub.confidence.value_counts(normalize=True)
            out[z] = {
                "bbox": [w, s, e, n],
                "n_cells": int(len(sub)),
                "median_score": _r(sub.score.median(), 1),
                "mean_score": _r(sub.score.mean(), 1),
                "p90_score": _r(np.percentile(sub.score, 90), 1),
                "share_cells_in_regional_top10pct": _r((sub.percentile >= 90).mean(), 3),
                "mean_components": {c: _r(sub[f"comp_{c}"].mean(), 2) for c in COMPONENTS},
                "confidence_share": {k: _r(conf.get(k, 0.0), 3) for k in ("high", "medium", "low")},
                "best_cell": {
                    "cell_id": best.cell_id,
                    "lat": _r(best.lat, 3),
                    "lon": _r(best.lon, 3),
                    "score": _r(best.score, 1),
                },
            }
        return {
            "zones": out,
            "interpretation": "statistics of the baseline score (relative ranking) per zone",
        }

    def compare_places(self, places) -> dict:
        if isinstance(places, str):
            places = [places]
        bad = [p for p in places or [] if p not in self.places]
        if not places or bad:
            raise ToolError(f"places must be from {list(self.places)}; got {places}")
        out = {}
        for p in places:
            d = self.explain_cell(self.places[p]["lat"], self.places[p]["lon"])
            out[p] = {
                k: d[k] for k in ("cell_id", "lat", "lon", "score", "percentile", "components", "top_drivers")
            }
            out[p]["confidence"] = d["coverage"]["confidence"]
        return {"places": out}

    def get_failure_cases(self) -> dict:
        fc = self.store.failure_cases
        return {
            "definition": fc["definition"],
            "n_positive_cells": fc["n_positive_cells"],
            "n_failed": fc["n_failed"],
            "failed": [
                {k: c[k] for k in ("cell_id", "deposits", "lat", "lon", "pct_baseline", "pct_A", "reasons")}
                for c in fc["cells"]
                if c["failed"]
            ],
        }

    def find_uncertain_high_scores(self, n=5) -> dict:
        try:
            n = int(n)
        except (TypeError, ValueError):
            raise ToolError("n must be an integer") from None
        if not 1 <= n <= 10:
            raise ToolError("n must be 1-10")
        t = self.store.table
        cand = t[(t.confidence != "high") & (t.thin_layers.astype(str) != "") & ~t.offshore.astype(bool)]
        cand = cand.sort_values(["score", "percentile", "cell_id"], ascending=[False, False, True]).head(n)
        return {
            "selection": "highest baseline score among onshore cells with confidence below high and at "
            "least one thin layer",
            "cells": [
                {
                    "cell_id": r.cell_id,
                    "lat": _r(r.lat, 4),
                    "lon": _r(r.lon, 4),
                    "score": _r(r.score, 1),
                    "percentile": _r(r.percentile, 1),
                    "confidence": r.confidence,
                    "thin_layers": [x for x in str(r.thin_layers).split(",") if x],
                    "missing_layers": [x for x in str(r.missing_layers).split(",") if x],
                }
                for r in cand.itertuples()
            ],
        }

    def get_policy_notes(self, topic) -> dict:
        if topic not in self.notes:
            raise ToolError(f"topic must be one of {list(self.notes)}")
        return {"topic": topic, "notes": self.notes[topic]}


# Citations: map coordinates found in tool results (cells the answer talks about).
def citations(calls: list[ToolCall], limit: int = 10) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()

    def add(label: str, d: dict) -> None:
        if d.get("cell_id") and d["cell_id"] not in seen and len(out) < limit:
            seen.add(d["cell_id"])
            out.append({"label": label, "cell_id": d["cell_id"], "lat": d["lat"], "lon": d["lon"]})

    for c in calls:
        if not c.ok:
            continue
        r = c.result
        if c.name in ("explain_cell", "get_cell"):
            add(f"cell {r['cell_id']}", r)
        elif c.name == "get_targets":
            for t in r["targets"]:
                add(f"target {t['rank']}", t)
        elif c.name == "compare_places":
            for name, d in r["places"].items():
                add(name.replace("_", " ").title(), d)
        elif c.name == "compare_regions":
            for name, d in r["zones"].items():
                if "best_cell" in d:
                    add(f"best cell, {name.replace('_', ' ')}", d["best_cell"])
        elif c.name == "find_uncertain_high_scores":
            for d in r["cells"]:
                add(f"uncertain cell {d['cell_id']}", d)
        elif c.name == "get_failure_cases":
            for d in r["failed"]:
                add(d["deposits"][:40], d)
    return out
