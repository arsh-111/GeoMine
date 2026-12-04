"""Layer audit: classify every inventoried layer, join GA criteria metadata, run rule-6 and data checks.

Inputs: reports/gdb_inventory.csv (from scripts/inventory.py), configs/features.yaml, the raw package.
Outputs: reports/layer_audit.csv, reports/layer_audit.md, reports/ga_criteria.csv
Exit 1 on any audit inconsistency (unclassified layer, unknown criterion, thin-tag mismatch, rule-6 flag).
Usage: python scripts/layer_audit.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.features.layer_audit import (  # noqa: E402
    classify_inventory,
    compare_rasters,
    feature_entries,
    parse_ga_criteria,
    rule6_scan,
    zero_region_stats,
)
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402

log = logging.getLogger("layer_audit")
PKG = REPO_ROOT / "data/raw/130587_00_1/TISA_IOCG_Prospectivity"
LOW_CONF = 0.4


def gdb(container: str, layer: str) -> str:
    return f'OpenFileGDB:"{PKG / container}":{layer}'


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_yaml("features")
    errors: list[str] = []

    inv = pd.read_csv(REPORTS_DIR / "gdb_inventory.csv")
    audit = classify_inventory(inv, cfg)  # raises on unresolved / double / dangling entries
    audit.to_csv(REPORTS_DIR / "layer_audit.csv", index=False)

    crit = parse_ga_criteria(PKG / "IOCG Assessment Criteria Table.xlsx")
    crit["key"] = crit["criterion"].str.lower()
    crit.drop(columns=["full_text"]).to_csv(REPORTS_DIR / "ga_criteria.csv", index=False)
    feats = pd.DataFrame(feature_entries(cfg))
    feats["key"] = feats["ga_criterion"].str.lower()
    feats = feats.merge(crit.drop(columns=["full_text"]), on="key", how="left", indicator=True)
    for r in feats[feats["_merge"] != "both"].itertuples():
        errors.append(f"feature {r.layer}: criterion {r.ga_criterion} not in GA criteria table")
    for r in feats[feats["_merge"] == "both"].itertuples():
        tagged = "low_ga_confidence" in (r.thin if isinstance(r.thin, list) else [])
        if tagged != (r.confidence <= LOW_CONF):
            errors.append(
                f"feature {r.layer}: low_ga_confidence tag={tagged} but GA confidence={r.confidence}"
            )
        if not r.in_comprehensive:
            errors.append(f"feature {r.layer}: criterion not part of GA comprehensive model (unexpected)")

    r6 = rule6_scan(crit)
    flagged = r6[r6["location_derived_flags"] != ""]
    for r in flagged.itertuples():
        if r.criterion.lower() in set(feats["key"]):
            errors.append(
                f"RULE 6: feature criterion {r.criterion} text suggests location derivation: "
                f"{r.location_derived_flags}"
            )

    # --- data checks -------------------------------------------------------------------------
    checks = {
        "S4_vs_T1a": compare_rasters(
            gdb("IOCG_Input_Data.gdb", "S4_norm_int"), gdb("IOCG_Input_Data.gdb", "T1a_norm_int")
        ),
        "IOCG_C_S_norm_vs_S6/1000": compare_rasters(
            gdb("IOCG_Prospectivity.gdb", "IOCG_C_S_norm"),
            gdb("IOCG_Input_Data.gdb", "S6_norm_int"),
            1.0,
            1e-3,
        ),
        "IOCG_C_D_norm_vs_D3/1000": compare_rasters(
            gdb("IOCG_Prospectivity.gdb", "IOCG_C_D_norm"),
            gdb("IOCG_Input_Data.gdb", "D3_norm_int"),
            1.0,
            1e-3,
        ),
    }
    zeros = {
        n: zero_region_stats(gdb("IOCG_Input_Data.gdb", f"{n}_norm_int")) for n in ("D3", "P3", "S6", "P4")
    }
    for name, z in zeros.items():
        declared = any(
            f.get("missing") == "zero_is_missing"
            for f in feature_entries(cfg)
            if f["layer"] == f"{name}_norm_int"
        )
        log.info("zero stats %s: %s (zero_is_missing declared=%s)", name, z, declared)
    (REPORTS_DIR / "layer_audit_checks.json").write_text(
        json.dumps({"compare": checks, "zeros": zeros}, indent=2, default=str), encoding="utf-8"
    )

    # --- report ---------------------------------------------------------------------------
    counts = audit.groupby(["decision", "container"]).size().reset_index(name="n")
    lines = [
        "# Layer audit (CLAUDE.md rule 6)",
        "",
        f"{len(audit)} inventoried layers classified, each exactly once (config: `configs/features.yaml`).",
        "",
        "| decision | container | n |",
        "|---|---|---|",
        *[f"| {r.decision} | {r.container} | {r.n} |" for r in counts.itertuples()],
        "",
        "## Features (canonical: IOCG_Input_Data.gdb) with GA criteria metadata (metadata only, not weights)",
        "",
        "| layer | component | kind | source data | GA imp/app/conf/final | in GA coverage model "
        "| thin | missing rule |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in feats.itertuples():
        thin = ",".join(r.thin) if isinstance(r.thin, list) else ""
        lines.append(
            f"| {r.layer} | {r.component} | {r.kind} | {r.source_data} | {r.importance:g}/"
            f"{r.applicability:g}/{r.confidence:g}/{r.final_weight:.3g} | {'Y' if r.in_coverage else 'N'} "
            f"| {thin} | {r.missing if isinstance(r.missing, str) else ''} |"
        )
    lines += [
        "",
        "## Baseline-only and excluded",
        "",
        "| container | name | decision | reason |",
        "|---|---|---|---|",
        *[
            f"| {r.container} | {r.name} | {r.decision} | {r.reason} |"
            for r in audit[audit.decision != "feature"].itertuples()
        ],
        "",
        "GA criteria not mappable / not in package: "
        + ", ".join(crit.loc[~crit.mappable, "criterion"])
        + " (marked ^ or * in GA table).",
        "",
        "## Rule 6 scan (deposit mentions in GA criterion text)",
        "",
        f"Location-derivation phrasing flagged: {len(flagged)} criteria "
        f"({', '.join(flagged.criterion) or 'none'}). Deposit mentions are association statements:",
        "",
        *[f'- {r.criterion}: "{r.example}"' for r in r6[r6.n_deposit_mentions > 0].itertuples()],
        "",
        "## Data checks (full resolution)",
        "",
    ]
    for k, v in checks.items():
        lines.append(
            f"- **{k}**: identical={v.get('identical')}, equal_fraction={v.get('equal_fraction', 0):.6f}, "
            f"max_abs_diff={v.get('max_abs_diff')}, origins={v.get('origin_a')} vs {v.get('origin_b')}"
        )
    lines += ["", "Zero-value evidence (`zero_is_missing` declared only for D3, P3):", ""]
    for k, z in zeros.items():
        lines.append(
            f"- {k}: zero_fraction={z['zero_fraction']:.4%}, connected zero regions={z['n_zero_regions']}, "
            f"min non-zero={z['min_nonzero']}, n_unique={z['n_unique']}"
        )
    if errors:
        lines += ["", "## ERRORS", "", *[f"- {e}" for e in errors]]
    (REPORTS_DIR / "layer_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for e in errors:
        log.error(e)
    log.info("Layer audit: %d layers; %d errors", len(audit), len(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
