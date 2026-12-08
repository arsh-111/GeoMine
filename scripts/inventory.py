"""Phase 1 inventory: every layer in the GA geodatabase + Appendix A workbook description.

Outputs (reports/):
  gdb_inventory.csv / gdb_inventory.json / gdb_inventory.md
  appendix_a_inspection.json / appendix_a_inspection.md

Usage: python scripts/inventory.py [--no-stats]
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ingestion.appendix_a import describe_workbook  # noqa: E402
from src.ingestion.inventory import (  # noqa: E402
    inventory_nested_zip,
    inventory_rasters,
    inventory_vectors,
)
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402

log = logging.getLogger("inventory")


def gdb_section(src_cfg: dict, stats: bool) -> int:
    extract_dir = REPO_ROOT / src_cfg["extract_to"]
    gdbs = sorted(p for p in extract_dir.rglob("*.gdb") if p.is_dir())
    if not gdbs:
        log.error("No .gdb found under %s - run scripts/download_data.py first", extract_dir)
        return 1
    log.info("Found geodatabase(s): %s", [str(g.relative_to(REPO_ROOT)) for g in gdbs])
    other = sorted(
        p.relative_to(extract_dir).as_posix()
        for p in extract_dir.rglob("*")
        if p.is_file() and not any(g in p.parents for g in gdbs)
    )
    records = []
    for gdb in gdbs:
        for rec in inventory_vectors(gdb) + inventory_rasters(gdb, compute_stats=stats):
            row = rec.to_row()
            row["gdb"] = gdb.name
            records.append(row)
            log.info("%-7s %-6s %s", rec.kind, rec.status, rec.name)
    for z in sorted(extract_dir.rglob("*.zip")):
        log.info("Nested zip (read via /vsizip/, not extracted): %s", z.name)
        for rec in inventory_nested_zip(z):
            row = rec.to_row()
            row["gdb"] = z.name
            records.append(row)
            log.info("%-7s %-6s %s (%s)", rec.kind, rec.status, rec.name, z.name)
    for x in sorted(extract_dir.rglob("*.xlsx")):
        desc = describe_workbook(x)
        stem = x.stem.lower().replace(" ", "_")
        (REPORTS_DIR / f"package_{stem}.json").write_text(
            json.dumps(desc, indent=2, default=str), encoding="utf-8"
        )
        log.info("Described package workbook %s -> reports/package_%s.json", x.name, stem)
    df = pd.DataFrame(records)
    df.to_csv(REPORTS_DIR / "gdb_inventory.csv", index=False)
    (REPORTS_DIR / "gdb_inventory.json").write_text(
        json.dumps({"gdbs": [g.name for g in gdbs], "non_gdb_files": other, "layers": records}, indent=2),
        encoding="utf-8",
    )

    n_fail = int((df["status"] == "failed").sum())
    n_unreadable = int((df["status"] == "unreadable").sum())
    lines = [
        "# Package layer inventory (geodatabases + nested ZIPs)",
        "",
        f"Geodatabase(s): {', '.join(g.name for g in gdbs)}  ",
        f"Layers: {len(df)} ({(df['kind'] == 'raster').sum()} raster, {(df['kind'] == 'vector').sum()} "
        f"vector, {(df['kind'] == 'table').sum()} table); failed: {n_fail}; "
        f"unreadable (known format limitation, recorded): {n_unreadable}",
        "",
        *[f"- note ({r.gdb}): {r.errors}" for r in df[df["kind"] == "note"].itertuples()],
        "",
        "Other files in the package: " + (", ".join(other) if other else "none"),
        "",
        "Full per-layer detail (fields, extents, stats): `gdb_inventory.csv`.",
        "",
        "## Rasters",
        "",
        "| gdb | name | size (w×h×b) | res | dtype | nodata | CRS | stats | status |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in df[df["kind"] == "raster"].itertuples():
        lines.append(
            f"| {r.gdb} | {r.name} | {r.width}×{r.height}×{r.bands} | {r.res_x:.6g} | {r.dtype} | "
            f"{r.nodata} | {r.crs_epsg or r.crs_name} | {r.raster_stats} | "
            f"{r.status} {r.errors or ''} |"
        )
    lines += [
        "",
        "## Vector layers and tables",
        "",
        "| gdb | name | kind | geometry | features | n fields | CRS | status |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in df[df["kind"].isin(["vector", "table"])].itertuples():
        nf = len(r.fields.split(";")) if isinstance(r.fields, str) and r.fields else 0
        lines.append(
            f"| {r.gdb} | {r.name} | {r.kind} | {r.geometry_type} | {r.feature_count} | {nf} | "
            f"{r.crs_epsg or r.crs_name} | {r.status} {r.errors or ''} |"
        )
    (REPORTS_DIR / "gdb_inventory.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if n_fail else 0


def appendix_a_section(src_cfg: dict, study: dict) -> int:
    path = REPO_ROOT / src_cfg["dest"]
    if not path.exists():
        log.error("Appendix A missing at %s", path)
        return 1
    desc = describe_workbook(path)
    (REPORTS_DIR / "appendix_a_inspection.json").write_text(json.dumps(desc, indent=2), encoding="utf-8")
    lines = ["# Appendix A inspection (descriptive only - no class decisions made here)", ""]
    for sheet, info in desc["sheets"].items():
        lines += [
            f"## Sheet `{sheet}`",
            "",
            f"raw shape {info['raw_shape']}, header row guess = {info['header_row_guess']}, "
            f"data rows = {info['n_rows']}",
            "",
        ]
        if info["preamble_rows"]:
            lines += ["Preamble rows: " + " / ".join(" ".join(r) for r in info["preamble_rows"] if r), ""]
        lines += ["| column | dtype | non-null | unique | range / values (top) |", "|---|---|---|---|---|"]
        for c, ci in info["columns"].items():
            if "values" in ci:
                extra = "; ".join(f"{k} ({v})" for k, v in list(ci["values"].items())[:150])
            elif "examples" in ci:
                extra = "e.g. " + "; ".join(ci["examples"][:5])
            elif "min" in ci:
                extra = f"{ci['min']:.6g} … {ci['max']:.6g}"
            else:
                extra = ""
            lines.append(f"| {c} | {ci['dtype']} | {ci['non_null']} | {ci['n_unique']} | {extra} |")
        lines.append("")
    (REPORTS_DIR / "appendix_a_inspection.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-stats", action="store_true", help="skip raster statistics (faster)")
    ap.add_argument("--skip-gdb", action="store_true", help="only re-run the Appendix A inspection")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    REPORTS_DIR.mkdir(exist_ok=True)
    cfg = load_yaml("data_sources")
    rc_gdb = 0 if args.skip_gdb else gdb_section(cfg["sources"]["iocg_potential"], stats=not args.no_stats)
    rc_a = appendix_a_section(cfg["sources"]["deposits_appendix_a"], cfg["study_area"])
    if rc_gdb or rc_a:
        log.error(
            "Inventory finished WITH FAILURES (gdb rc=%s, appendix A rc=%s) - see reports/", rc_gdb, rc_a
        )
        return 1
    log.info("Inventory complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
