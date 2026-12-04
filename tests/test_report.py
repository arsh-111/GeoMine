import pandas as pd

from src.utils.report import md_table


def test_md_table_handles_none_nan_and_pd_na():
    df = pd.DataFrame({"a": pd.array([1, None], dtype="Int64"), "b": [float("nan"), "x"], "c": [None, 2.5]})
    assert md_table(df) == ["| a | b | c |", "|---|---|---|", "| 1 |  |  |", "|  | x | 2.5 |"]
