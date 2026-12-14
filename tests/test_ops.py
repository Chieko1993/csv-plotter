import numpy as np
import pandas as pd
import pytest

from csv_plotter import ops
from csv_plotter.options import autofill

DF = pd.DataFrame({"a": [1.0, 2, np.nan, 4, 4], "b": [5, 6, 7, 8, 8],
                   "g": ["x", "y", "x", "y", "y"]})
SPECIAL = {
    "replace": {"mapping": "1=one, 2=two"},
    "query": {"expr": "a > 1"},
    "eval": {"expr": "c = a + b"},
    "rename": {"new": "A"},
    "pivot": {"index": "b", "columns": "g", "values": "a", "_df": DF.drop_duplicates()},
    "expression": {"expr": "df[df['a'] > 1]"},
    "merge": {"on": "g", "_others": [DF.groupby("g", as_index=False)["b"].sum()]},
    "concat": {"_others": [DF]},
}


def test_operation_names_are_pandas_names():
    for cls in ops.all_operations():
        if cls.key in ("expression", "to_numeric", "to_datetime", "concat"):
            assert cls.key == "expression" or hasattr(pd, cls.key), cls.key
            continue
        assert hasattr(pd.DataFrame, cls.key), cls.key


@pytest.mark.parametrize("cls", ops.all_operations(), ids=lambda c: c.key)
def test_apply_matches_generated_code(cls):
    o = autofill(cls.options, list(DF.columns), ["a", "b"])
    extra = dict(SPECIAL.get(cls.key, {}))
    df = extra.pop("_df", DF)
    others = extra.pop("_others", [])
    o.update(extra)
    out = cls().apply(df.copy(), o, *others)
    assert isinstance(out, pd.DataFrame)
    names = [f"o{i}" for i in range(len(others))]
    ns = {"df": df.copy(), "pd": pd, "np": np, **dict(zip(names, others))}
    exec(cls().code(o, df, names), ns)
    pd.testing.assert_frame_equal(ns["df"], out, check_dtype=False)


def test_apply_does_not_modify_input():
    for cls in ops.all_operations():
        df = DF.copy()
        o = autofill(cls.options, list(df.columns), ["a", "b"])
        o.update({k: v for k, v in SPECIAL.get(cls.key, {}).items() if not k.startswith("_")})
        try:
            cls().apply(df, o, DF)
        except Exception:
            pass
        pd.testing.assert_frame_equal(df, DF)
