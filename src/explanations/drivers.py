"""Plain-language drivers and reliability reasons for ONE cell (used by the API and target reasons).

Driver candidates: supporting layers (+ layer points above the no-evidence floor) and limiting components
(- deduction points below 100). The top ``n`` by |points| are returned, each tagged with its component.
Wording rule: relative ranking language only (never likelihood/chance wording; tested).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.features.build_features import feature_column
from src.features.layer_audit import feature_entries
from src.models.baseline import COMPONENTS


@dataclass(frozen=True)
class Driver:
    kind: str  # "layer" (supporting) or "component" (limiting)
    name: str  # layer column (e.g. "S6") or component name
    component: str
    points: float  # + for supporting, - for limiting
    text: str


def layer_catalogue(fcfg: dict) -> dict[str, dict]:
    return {
        feature_column(e): {
            "component": e["component"],
            "note": e.get("note", ""),
            "source_data": e.get("source_data", ""),
            "thin": e.get("thin", []),
        }
        for e in feature_entries(fcfg)
    }


def top_drivers(row: dict, cat: dict[str, dict], eps: float, n: int = 3) -> list[Driver]:
    """``row`` holds pts_<layer>, ded_<component>, comp_<component> for one cell."""
    cands: list[Driver] = []
    for layer, meta in cat.items():
        p = float(row.get(f"pts_{layer}", 0.0))
        if p > 1e-9:
            cands.append(
                Driver(
                    "layer",
                    layer,
                    meta["component"],
                    p,
                    f"+{p:.1f} pts ({meta['component']}): {layer} - {meta['note']} [{meta['source_data']}]",
                )
            )
    for comp in COMPONENTS:
        d = float(row.get(f"ded_{comp}", 0.0))
        if d > 1e-9:
            c = float(row[f"comp_{comp}"])
            what = (
                f"no mapped {comp} evidence in this cell (component at floor {eps:g})"
                if c <= eps + 1e-12
                else f"limited {comp} evidence (component {c:.2f} of 1)"
            )
            cands.append(Driver("component", comp, comp, -d, f"-{d:.1f} pts ({comp}): {what}"))
    cands.sort(key=lambda d: (-abs(d.points), d.name))
    return cands[:n]


def one_line_reason(drivers: list[Driver]) -> str:
    sup = [d for d in drivers if d.points > 0]
    lim = [d for d in drivers if d.points < 0]
    parts = []
    if sup:
        parts.append("supported by " + ", ".join(f"{d.name} ({d.component})" for d in sup))
    if lim:
        parts.append("limited by " + ", ".join(f"weak {d.component}" for d in lim))
    return "; ".join(parts) or "no single dominant driver"


def reliability_reasons(row: dict, cfg: dict) -> list[str]:
    c = cfg["coverage"]
    out = []
    if row["offshore"]:
        out.append("inside the approximate offshore (Gulf of Carpentaria) area: inputs are not reliable here")
    if row["missing_layers"]:
        out.append(f"missing layer(s) {row['missing_layers']} (no AusREM data in this cell)")
    if row["thin_layers"]:
        out.append(
            f"score relies mainly on coarse geophysics (>= {c['thin_score_share']:.0%} of points): "
            f"{row['thin_layers']}"
        )
    if row["footprint_frac"] < c["edge_footprint_frac"]:
        out.append(f"edge cell: only {row['footprint_frac']:.0%} inside the data footprint")
    if row["dist_iocg_km"] > c["far_from_validation_km"]:
        out.append(
            f"{row['dist_iocg_km']:.0f} km from the nearest known IOCG cell: outside the districts "
            "where the ranking was validated (information; no confidence level lost)"
        )
    if row["pct_std"] > c["refit_pct_std"]:
        out.append(f"Model A refit spread {row['pct_std']:.0f} percentile points (unstable ML ranking)")
    if abs(row["percentile"] - row["pct_A"]) > c["model_disagreement_pct"]:
        out.append(f"baseline (p{row['percentile']:.0f}) and Model A (p{row['pct_A']:.0f}) disagree")
    return out
