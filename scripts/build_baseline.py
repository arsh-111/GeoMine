"""Compute the label-free transparent baseline score for every valid cell.

Inputs: data/processed/features.parquet, configs/features.yaml (no labels are read).
Outputs: data/outputs/baseline_scores.parquet, reports/baseline_summary.md
Usage: python scripts/build_baseline.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.models.baseline import COMPONENTS, compute_baseline  # noqa: E402
from src.preprocessing.grid import build_grid_spec  # noqa: E402
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402
from src.utils.report import md_table  # noqa: E402

log = logging.getLogger("baseline")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg, gcfg = load_yaml("features"), load_yaml("grid")
    feats = pd.read_parquet(REPO_ROOT / "data/processed/features.parquet")
    res = compute_baseline(feats, cfg)

    # Exactness check of the log decomposition on the real data (must hold to float precision).
    recon = 100 * np.exp(res[[f"logcontrib_{c}" for c in COMPONENTS]].sum(axis=1))
    max_err = float(np.max(np.abs(recon - res["score"])))
    if max_err > 1e-9:
        log.error("decomposition error %.3g exceeds tolerance", max_err)
        return 1

    out = REPO_ROOT / "data/outputs"
    out.mkdir(parents=True, exist_ok=True)
    res.to_parquet(out / "baseline_scores.parquet", index=False)

    eps = float(cfg["baseline"]["epsilon"])
    comp_rows = [
        {
            "component": c,
            "mean": round(float(res[f"comp_{c}"].mean()), 4),
            "frac_cells_at_epsilon_floor": round(float((res[f"raw_{c}"] < eps).mean()), 4),
            "mean_deduction_share": round(float(res[f"deduction_share_{c}"].mean()), 4),
        }
        for c in COMPONENTS
    ]
    q = res["score"].quantile([0.5, 0.8, 0.9, 0.95, 0.99]).round(2)
    spec = build_grid_spec(gcfg)
    diag = []
    for kind, pts in gcfg["diagnostic_points"].items():
        for name, (lon, lat) in pts.items():
            cid = spec.lonlat_to_cell(lon, lat)
            r = res.loc[res.cell_id == cid].iloc[0]
            diag.append(
                {
                    "point": name,
                    "type": kind,
                    "cell_id": cid,
                    "score": round(r.score, 2),
                    "percentile": round(r.percentile, 1),
                    **{c: round(r[f"comp_{c}"], 3) for c in COMPONENTS},
                }
            )
    lines = [
        "# Baseline summary (label-free, a-priori)",
        "",
        "S = 100 * prod c_i^(w_i/sum w), equal weights; c_i = fuzzy OR of criterion scores (criterion = max "
        f"of sub-classes); components clipped to [{eps}, 1]. Relative ranking, not probability.",
        "",
        f"Cells: {len(res):,}. Exact log decomposition max |error| = {max_err:.2e}.",
        "",
        "Score quantiles: "
        + ", ".join(f"p{int(k * 100)}={v}" for k, v in q.items())
        + f"; max={res.score.max():.2f}.",
        "",
        *md_table(pd.DataFrame(comp_rows)),
        "",
        "## Diagnostic points (sea vs land, see reports/sea_boundary_probe.md)",
        "",
        *md_table(pd.DataFrame(diag)),
    ]
    (REPORTS_DIR / "baseline_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("baseline: %d cells, median score %.2f, decomposition error %.2e", len(res), q.loc[0.5], max_err)
    return 0


if __name__ == "__main__":
    sys.exit(main())
