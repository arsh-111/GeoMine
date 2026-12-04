"""Layer audit (CLAUDE.md rule 6): classify every inventoried layer as feature / baseline_only / excluded.

Two parts:
* ``classify_inventory`` - pure config logic (unit-tested): every inventory row must resolve to exactly
  one decision; config entries that point at nothing are errors too.
* data checks (need the raw package): pixel comparisons, zero-is-missing evidence, GA criteria join,
  rule-6 text scan.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

DECISIONS = ("feature", "baseline_only", "excluded")

# Phrases that would indicate a layer DERIVED from deposit locations (rule 2/6). Association statements
# ("IOCG deposits are fault-controlled") are not location derivation and are only reported.
LOCATION_DERIVED_PATTERNS = [
    r"buffer\w*\s+(?:around|of|from)\s+(?:known\s+)?(?:deposit|occurrence|mine)",
    r"distance\s+(?:to|from)\s+(?:known\s+)?(?:deposit|occurrence|mine)",
    r"(?:deposit|occurrence|mine)s?\s+density",
    r"proximity\s+to\s+(?:known\s+)?(?:deposit|occurrence|mine)",
    r"(?:trained|fitted|calibrated)\s+(?:on|using)\s+(?:known\s+)?(?:deposit|occurrence)",
]


def feature_entries(cfg: dict) -> list[dict]:
    """Flat list of feature entries with their component."""
    out = []
    for comp, spec in cfg["components"].items():
        for f in spec.get("features") or []:
            out.append({**f, "component": comp})
    return out


def classify_inventory(inv: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Resolve each inventory row (columns ``gdb``, ``name``, ``kind``) to one audit decision.

    Raises ValueError listing every unresolved row, every multiply-resolved row and every config
    entry that matches no inventory row.
    """
    audit = cfg["layer_audit"]
    src = cfg["source_container"]
    feats = {(src, f["layer"]): f for f in feature_entries(cfg)}
    base = {(audit["baseline_only"]["container"], n): v for n, v in audit["baseline_only"]["layers"].items()}
    excl = {(e["container"], e["name"]): e["reason"] for e in audit.get("excluded") or []}
    excl_cont = audit.get("excluded_containers") or {}

    rows, problems = [], []
    seen: set[tuple[str, str]] = set()
    for r in inv[inv["kind"].isin(["raster", "vector", "table"])].itertuples():
        key = (r.gdb, r.name)
        hits = []
        if key in feats:
            f = feats[key]
            hits.append(("feature", f"component={f['component']}; {f.get('note', '')}", f["component"]))
        if key in base:
            hits.append(
                (
                    "baseline_only",
                    f"GA potential map ({base[key]['ga_model']}, {base[key]['component']})",
                    None,
                )
            )
        if key in excl:
            hits.append(("excluded", excl[key], None))
        if not hits and r.gdb in excl_cont:  # container rule only applies when no explicit entry
            hits.append(("excluded", excl_cont[r.gdb], None))
        if len(hits) != 1:
            problems.append(f"{key}: {len(hits)} decisions {[h[0] for h in hits]}")
            continue
        seen.add(key)
        rows.append(
            {
                "container": r.gdb,
                "name": r.name,
                "kind": r.kind,
                "decision": hits[0][0],
                "reason": hits[0][1],
                "component": hits[0][2],
            }
        )
    dangling = [k for k in list(feats) + list(base) + list(excl) if k not in seen]
    if dangling:
        problems.append(f"config entries matching no inventory layer: {dangling}")
    if problems:
        raise ValueError("Layer audit incomplete:\n  " + "\n  ".join(problems))
    return pd.DataFrame(rows)


def parse_ga_criteria(xlsx: Path) -> pd.DataFrame:
    """Extract GA criterion code, model membership, source data, extraction text and weights."""
    raw = pd.read_excel(xlsx, header=None)
    out = []
    for i in range(3, len(raw)):
        r = raw.iloc[i]
        code = str(r[3]).strip()
        if code in ("", "nan"):
            continue
        text = " ".join(str(v) for v in r.tolist() if pd.notna(v))
        out.append(
            {
                "criterion": code.lstrip("^*"),
                "mappable": not code.startswith(("^", "*")),
                "in_comprehensive": str(r[4]).strip() == "Y",
                "in_coverage": str(r[5]).strip() == "Y",
                "parent_dataset": None if pd.isna(r[8]) else str(r[8]).strip(),
                "importance": pd.to_numeric(r[12], errors="coerce"),
                "applicability": pd.to_numeric(r[13], errors="coerce"),
                "confidence": pd.to_numeric(r[14], errors="coerce"),
                "final_weight": pd.to_numeric(r[15], errors="coerce"),
                "full_text": text,
            }
        )
    df = pd.DataFrame(out)
    # Sub-criteria rows (e.g. S1b, D1b) leave parent_dataset blank: inherit from the row above.
    df["parent_dataset"] = df["parent_dataset"].ffill()
    return df


def rule6_scan(criteria: pd.DataFrame) -> pd.DataFrame:
    """Report deposit mentions and any location-derivation phrasing in each criterion's text."""
    rows = []
    for r in criteria.itertuples():
        t = r.full_text
        mentions = re.findall(
            r"[^.;]{0,60}\b(?:deposit|occurrence|mine|prospect)s?\b[^.;]{0,60}", t, flags=re.I
        )
        derived = [p for p in LOCATION_DERIVED_PATTERNS if re.search(p, t, flags=re.I)]
        rows.append(
            {
                "criterion": r.criterion,
                "n_deposit_mentions": len(mentions),
                "location_derived_flags": ";".join(derived),
                "example": mentions[0].strip() if mentions else "",
            }
        )
    return pd.DataFrame(rows)


def compare_rasters(
    path_a: str,
    path_b: str,
    scale_a: float = 1.0,
    scale_b: float = 1.0,
    tol: float = 1e-6,
    block_rows: int = 512,
) -> dict:
    """Full-resolution, block-wise comparison of two same-sized rasters (a*scale_a vs b*scale_b)."""
    from osgeo import gdal

    gdal.UseExceptions()
    da, db = gdal.Open(path_a), gdal.Open(path_b)
    ba, bb = da.GetRasterBand(1), db.GetRasterBand(1)
    if (da.RasterXSize, da.RasterYSize) != (db.RasterXSize, db.RasterYSize):
        return {"same_shape": False}
    n_equal = n_total = 0
    max_abs = 0.0
    for y0 in range(0, da.RasterYSize, block_rows):
        h = min(block_rows, da.RasterYSize - y0)
        a = ba.ReadAsArray(0, y0, da.RasterXSize, h).astype("float64") * scale_a
        b = bb.ReadAsArray(0, y0, da.RasterXSize, h).astype("float64") * scale_b
        d = np.abs(a - b)
        n_equal += int((d <= tol).sum())
        n_total += d.size
        max_abs = max(max_abs, float(d.max()))
    return {
        "same_shape": True,
        "equal_fraction": n_equal / n_total,
        "max_abs_diff": max_abs,
        "identical": n_equal == n_total,
        "origin_a": da.GetGeoTransform()[:4:3],
        "origin_b": db.GetGeoTransform()[:4:3],
    }


def zero_region_stats(path: str) -> dict:
    """Evidence for 'zero_is_missing': zero fraction, connected zero regions, smallest non-zero value."""
    from osgeo import gdal
    from scipy import ndimage

    gdal.UseExceptions()
    ds = gdal.Open(path)
    a = ds.GetRasterBand(1).ReadAsArray()
    z = a == 0
    _, n_regions = ndimage.label(z)
    nz = a[~z]
    return {
        "zero_fraction": float(z.mean()),
        "n_zero_regions": int(n_regions),
        "min_nonzero": int(nz.min()) if nz.size else None,
        "n_unique": int(np.unique(a).size),
    }
