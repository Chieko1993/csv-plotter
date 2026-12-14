import numpy as np
import pandas as pd
import pytest

from csv_plotter.dataops import (Condition, apply_query, build_query,
                                 column_summary, find_value, summarize_hits)


@pytest.fixture
def df():
    return pd.DataFrame({"温度": [10.0, 20.5, 30.0, np.nan, 20.5],
                         "条件": [1, 2, 1, 2, 3],
                         "a b": [5, 6, 7, 8, 9]})


def test_build_and_apply_query(df):
    expr = build_query([Condition("温度", ">", "15"), Condition("条件", "==", "2")])
    assert expr == "(`温度` > 15) and (`条件` == 2)"
    assert apply_query(df, expr).index.tolist() == [1]


def test_or_and_space_column(df):
    expr = build_query([Condition("a b", "<=", "5"), Condition("条件", "==", "3")], "or")
    assert apply_query(df, expr).index.tolist() == [0, 4]


def test_null_and_contains(df):
    assert apply_query(df, build_query([Condition("温度", "isna")])).index.tolist() == [3]
    q = build_query([Condition("温度", "str.contains", "20")])
    assert apply_query(df, q).index.tolist() == [1, 4]


def test_empty_query_returns_same(df):
    assert apply_query(df, "  ") is df


def test_find_value_rows_and_columns(df):
    hits = find_value(df, "20.5")
    rows, cols = summarize_hits(hits)
    assert rows == [1, 4] and cols == ["温度"]
    assert [(h.row_pos, h.col_pos) for h in hits] == [(1, 0), (4, 0)]


def test_find_value_tolerance_and_column_limit(df):
    assert summarize_hits(find_value(df, "20", tolerance=0.6))[0] == [1, 4]
    hits = find_value(df, "2", columns=["条件"])
    assert [(h.row_label, h.column) for h in hits] == [(1, "条件"), (3, "条件")]


def test_find_value_after_filter_keeps_original_index(df):
    view = apply_query(df, "`条件` != 1")
    hits = find_value(view, "9")
    assert [(h.row_label, h.row_pos) for h in hits] == [(4, 2)]


def test_column_summary(df):
    s = column_summary(df, "温度")
    assert s["空欄"] == "1" and s["最大"] == "30"


def test_grouped_query_and_new_operators(df):
    from csv_plotter.dataops import Group, build_grouped_query
    expr = build_grouped_query([
        Group([Condition("温度", "between", "15, 25"), Condition("条件", "isin", "2, 3")]),
        Group([Condition("a b", "==", "5")]),
    ], "or")
    assert expr == ("((`温度`.between(15, 25)) and (`条件`.isin([2, 3]))) or (`a b` == 5)")
    assert apply_query(df, expr).index.tolist() == [0, 1, 4]
    neg = build_query([Condition("条件", "==", "1", negate=True)])
    assert apply_query(df, neg).index.tolist() == [1, 3, 4]
    s = build_query([Condition("温度", "str.startswith", "20")])
    assert apply_query(df, s).index.tolist() == [1, 4]


def test_incomplete_conditions_are_skipped():
    from csv_plotter.dataops import Condition, Group, build_grouped_query
    g = Group([Condition("a", "==", ""), Condition("", ">", "1"), Condition("b", "isna", "")])
    assert build_grouped_query([g]) == "(`b`.isna())"
    assert build_grouped_query([Group([Condition("a", "==", "")])]) == ""


def test_empty_query_passes_through():
    import pandas as pd
    from csv_plotter import ops
    df = pd.DataFrame({"a": [1, 2]})
    q = ops.get("query")()
    assert q.apply(df, {"expr": ""}) is df
    assert q.code({"expr": ""}).startswith("df = df")
