"""Build strict + sensitivity IOCG positive labels with step-by-step counts.

Inputs: Appendix A (data/raw/149917_01_1.xlsx) + configs/deposit_classes.yaml + configs/grid.yaml.
Does NOT read Appendix C (data/raw/ref/) - labels reproduce from the two primary files alone.

Outputs: data/processed/labels_strict.parquet, labels_sensitivity.parquet, label_deposits.parquet,
         known_deposits.parquet (all 113 in-grid deposits; /targets filter only);
         reports/label_counts.csv, reports/label_counts.md
Usage: python scripts/build_labels.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.preprocessing.grid import build_grid_spec  # noqa: E402
from src.preprocessing.labels import build_labels  # noqa: E402
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402
from src.utils.report import md_table  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sources = load_yaml("data_sources")
    res = build_labels(
        REPO_ROOT / sources["sources"]["deposits_appendix_a"]["dest"],
        load_yaml("deposit_classes"),
        build_grid_spec(load_yaml("grid")),
        sources["study_area"],
    )
    out = REPO_ROOT / "data" / "processed"
    out.mkdir(parents=True, exist_ok=True)
    res.strict_cells.to_parquet(out / "labels_strict.parquet", index=False)
    res.sensitivity_cells.to_parquet(out / "labels_sensitivity.parquet", index=False)
    res.deposits.to_parquet(out / "label_deposits.parquet", index=False)
    res.known_deposits.to_parquet(out / "known_deposits.parquet", index=False)  # post-hoc target filter only
    res.counts.to_csv(REPORTS_DIR / "label_counts.csv", index=False)

    multi = res.strict_cells[res.strict_cells["n_deposits"] > 1]
    lines = [
        "# Label counts (strict IOCG + sensitivity)",
        "",
        'Rule: `Principal deposit group == "Iron oxide copper-gold"` (Appendix C DG 801), from '
        "`configs/deposit_classes.yaml`. `sensitivity_only` = deposits with IOCG only in a secondary "
        "classification column (never used for headline metrics). Row 6 `sensitivity_only` = extra cells "
        "added by the sensitivity set.",
        "",
        *md_table(res.counts),
        "",
        "## Deposits dropped at a step (class-relevant only)",
        "",
        *(md_table(res.dropped) if len(res.dropped) else ["none"]),
        "",
        f"## Cells holding more than one strict deposit ({len(multi)})",
        "",
        *(md_table(multi[["cell_id", "n_deposits", "deposits"]]) if len(multi) else ["none"]),
        "",
        "## Strict positive cells",
        "",
        *md_table(res.strict_cells[["cell_id", "n_deposits", "deposits"]]),
    ]
    (REPORTS_DIR / "label_counts.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
