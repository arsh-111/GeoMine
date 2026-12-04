"""Inspection of the Appendix A deposits workbook (CLAUDE.md §6 Labels step 1: inspect real columns first).

This module only *describes* the workbook. It does not decide columns or classes; those
decisions are committed by hand in configs/deposit_classes.yaml after review.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def guess_header_row(raw: pd.DataFrame, max_scan: int = 30) -> int:
    """First row where most non-empty cells are strings (heuristic; reported, not trusted blindly)."""
    for i in range(min(max_scan, len(raw))):
        row = raw.iloc[i]
        nonnull = row.dropna()
        if len(nonnull) >= max(3, 0.5 * raw.shape[1]) and all(isinstance(v, str) for v in nonnull):
            return i
    return 0


def describe_workbook(path: Path, max_values: int = 150) -> dict:
    """Return a JSON-serialisable description of every sheet."""
    sheets = pd.read_excel(path, sheet_name=None, header=None, engine="openpyxl")
    out: dict = {"file": path.name, "sheets": {}}
    for name, raw in sheets.items():
        hdr = guess_header_row(raw)
        df = pd.read_excel(path, sheet_name=name, header=hdr, engine="openpyxl")
        cols = {}
        for c in df.columns:
            s = df[c]
            info = {"dtype": str(s.dtype), "non_null": int(s.notna().sum()), "n_unique": int(s.nunique())}
            is_text = s.dtype == object or pd.api.types.is_string_dtype(s)
            if is_text and 0 < info["n_unique"] <= max_values:
                info["values"] = {str(k): int(v) for k, v in s.value_counts().items()}
            elif is_text:
                info["examples"] = [str(v) for v in s.dropna().unique()[:8]]
            elif pd.api.types.is_numeric_dtype(s) and info["non_null"]:
                info["min"], info["max"] = float(s.min()), float(s.max())
            cols[str(c)] = info
        out["sheets"][name] = {
            "raw_shape": list(raw.shape),
            "header_row_guess": hdr,
            "preamble_rows": [[str(v) for v in raw.iloc[i].dropna().tolist()] for i in range(hdr)],
            "n_rows": len(df),
            "columns": cols,
        }
    return out
