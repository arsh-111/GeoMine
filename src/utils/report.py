"""Small helpers for writing markdown reports."""

from __future__ import annotations

import pandas as pd


def md_table(df: pd.DataFrame) -> list[str]:
    """Render a DataFrame as markdown table lines; None / NaN / pd.NA render as empty cells."""
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |")
    return lines
