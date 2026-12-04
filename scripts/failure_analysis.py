"""Failure analysis: known IOCG deposit cells that rank low out-of-fold (CLAUDE.md §7).

A positive cell "fails" if its within-fold percentile is below ``THRESHOLD`` for Model A or the baseline.
Each gets: component values, which baseline components sit at the epsilon floor, missing layers, the
mapped (non-zero) binary evidence, edge coverage, and how many positives its training folds had in the same
district. Reasons are rule-generated from those facts (no free text invented per deposit).
Output: reports/failure_analysis.md and data/outputs/failure_cases.json (served by the analyst tool
``get_failure_cases``; same rows, untruncated deposit names, cell-centre lat/lon).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.features.build_features import feature_column  # noqa: E402
from src.features.layer_audit import feature_entries  # noqa: E402
from src.models.baseline import COMPONENTS  # noqa: E402
from src.models.evaluate import within_group_percentile  # noqa: E402
from src.models.spatial_cv import district_split  # noqa: E402
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402
from src.utils.report import md_table  # noqa: E402

THRESHOLD = 80.0
PROC, OUT = REPO_ROOT / "data/processed", REPO_ROOT / "data/outputs"


def reasons(r: pd.Series, eps: float, district_pos_train: int) -> list[str]:
    out = []
    if r["pct_A"] < THRESHOLD <= r["pct_baseline"]:
        out.append(
            "Model A only: its learned weights penalise this cell's layer combination while the "
            "a-priori baseline ranks it high (see S6 district signature in validation.md)"
        )
    floor = [c for c in COMPONENTS if r[f"comp_{c}"] <= eps + 1e-12]
    if floor:
        out.append(f"no mapped {'/'.join(floor)} evidence in the cell (component at floor)")
    weak = [c for c in COMPONENTS if eps + 1e-12 < r[f"comp_{c}"] < 0.2]
    if weak:
        out.append(f"weak {'/'.join(weak)} evidence (<0.2)")
    if r["missing_layers"]:
        out.append(f"missing layers: {r['missing_layers']}")
    if r["footprint_frac"] < 0.999:
        out.append(f"edge cell ({r['footprint_frac']:.0%} inside data footprint)")
    if district_pos_train < 3:
        out.append(f"only {district_pos_train} training positives in its district for this fold")
    return out or ["no single data gap: evidence is present but ranks below other cells"]


def main() -> int:
    fcfg, cv = load_yaml("features"), load_yaml("cv")
    eps = float(fcfg["baseline"]["epsilon"])
    entries = feature_entries(fcfg)
    grid = pd.read_parquet(PROC / "grid.parquet")
    feats = pd.read_parquet(PROC / "features.parquet")
    base = pd.read_parquet(OUT / "baseline_scores.parquet")
    oof = pd.read_parquet(OUT / "oof_scores.parquet")
    lab = pd.read_parquet(PROC / "labels_strict.parquet")[["cell_id", "deposits"]]
    df = (
        grid.merge(feats.drop(columns=["row", "col"], errors="ignore"), on="cell_id")
        .merge(base[["cell_id", "score", *[f"comp_{c}" for c in COMPONENTS]]], on="cell_id")
        .merge(oof, on="cell_id")
    )
    df["pct_baseline"] = 100 * within_group_percentile(df.score.to_numpy(), df.fold.to_numpy())
    df["pct_A"] = 100 * within_group_percentile(df.oof_A.to_numpy(), df.fold.to_numpy())
    df["pct_B"] = 100 * within_group_percentile(df.oof_B.to_numpy(), df.fold.to_numpy())
    df["district"] = district_split(df.lon.to_numpy(), cv["district_split"]["lon"])
    miss_cols = [feature_column(e) for e in entries if e.get("missing") == "zero_is_missing"]
    df["missing_layers"] = df[miss_cols].isna().apply(lambda r: ", ".join(r.index[r]), axis=1)
    binary = [feature_column(e) for e in entries if e["kind"] == "binary"]

    pos = df[df.label == 1].merge(lab, on="cell_id")
    rows = []
    for _, r in pos.iterrows():  # 25 rows only; not a loop over cells
        train_pos_same_district = int(
            ((df.label == 1) & (df.fold != r.fold) & (df.district == r.district)).sum()
        )
        failed = r.pct_A < THRESHOLD or r.pct_baseline < THRESHOLD
        rows.append(
            {
                "cell_id": r.cell_id,
                "lat": round(float(r.lat), 4),
                "lon": round(float(r.lon), 4),
                "deposits_full": str(r.deposits),
                "deposits": r.deposits[:40],
                "fold": int(r.fold),
                "pct_A": round(r.pct_A, 1),
                "pct_B": round(r.pct_B, 1),
                "pct_baseline": round(r.pct_baseline, 1),
                **{c[:3]: round(r[f"comp_{c}"], 2) for c in COMPONENTS},
                "train_pos_district": train_pos_same_district,
                "mapped_binary": ", ".join(c for c in binary if r[c] > 0) or "none",
                "failed": failed,
                "reasons": "; ".join(reasons(r, eps, train_pos_same_district)) if failed else "",
            }
        )
    res = pd.DataFrame(rows).sort_values("pct_A")
    fail = res[res.failed]
    cases = {
        "threshold_percentile": THRESHOLD,
        "definition": f"a known strict-IOCG cell fails if its out-of-fold within-fold percentile is below "
        f"{THRESHOLD:.0f} for Model A or the baseline (spatial block CV)",
        "n_positive_cells": int(len(res)),
        "n_failed": int(len(fail)),
        "cells": [
            {
                "cell_id": r["cell_id"],
                "deposits": r["deposits_full"],
                "lat": r["lat"],
                "lon": r["lon"],
                "pct_baseline": r["pct_baseline"],
                "pct_A": r["pct_A"],
                "pct_B": r["pct_B"],
                "components": {c: r[c[:3]] for c in COMPONENTS},
                "failed": bool(r["failed"]),
                "reasons": r["reasons"].split("; ") if r["reasons"] else [],
            }
            for r in res.to_dict("records")
        ],
    }
    (OUT / "failure_cases.json").write_text(json.dumps(cases, indent=1), encoding="utf-8")
    res = res.drop(columns=["lat", "lon", "deposits_full"])
    fail = res[res.failed]
    lines = [
        "# Failure analysis: known IOCG cells ranking low out-of-fold",
        "",
        f"A positive cell fails if its within-fold percentile is < {THRESHOLD:.0f} for Model A or the "
        f"baseline (out-of-fold, spatial CV). {len(fail)} of {len(res)} positive cells fail. Reasons are "
        "generated from the cell's own data (component floors, missing layers, edge coverage, training "
        "positives in the same district); they describe the data, not the geology of the deposit.",
        "",
        "## Failing cells",
        "",
        *md_table(fail.drop(columns=["failed"])),
        "",
        "## All positive cells",
        "",
        *md_table(res.drop(columns=["reasons"])),
    ]
    (REPORTS_DIR / "failure_analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"failure analysis: {len(fail)}/{len(res)} positive cells below p{THRESHOLD:.0f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
