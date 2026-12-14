import numpy as np
import pandas as pd
import pytest

from csv_plotter import ops
from csv_plotter.ops.strings import METHODS as STR_METHODS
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
    "assign": {"right": "b"},
    "str": {"column": "g", "pat": "x", "repl": "X"},
}


def test_operation_names_are_pandas_names():
    for cls in ops.all_operations():
        if cls.key in ("str.cat", "str"):
            assert hasattr(pd.Series, "str")
            continue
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


def test_assign_numbers_strings_and_rows():
    A = ops.get("assign")()
    out = A.apply(DF, {"left": "b", "operator": "*", "right": "b", "name": "b2"})
    assert out["b2"].tolist() == [25, 36, 49, 64, 64]
    out = A.apply(DF, {"left": "g", "operator": "+", "right": "b", "astype_str": True,
                       "sep": "_", "name": "key"})
    assert out["key"].tolist() == ["x_5", "y_6", "x_7", "y_8", "y_8"]
    out = A.apply(DF, {"left": "b", "operator": "-", "right": "b", "shift": 1, "name": "d"})
    assert out["d"].tolist()[1:] == [1.0, 1.0, 1.0, 0.0]
    out = A.apply(DF, {"left": "b", "operator": ">", "value": "6", "name": "big"})
    assert out["big"].tolist() == [False, False, True, True, True]
    with pytest.raises(ValueError):
        A.apply(DF, {"left": "g", "operator": "*", "right": "b", "astype_str": True})


@pytest.mark.parametrize("o", [
    {"left": "g", "operator": "+", "value": "様", "astype_str": True, "sep": "-"},
    {"left": "a", "operator": "/", "right": "b", "shift": -1},
    {"left": "a", "operator": "**", "value": "2"},
])
def test_assign_code_matches(o):
    A = ops.get("assign")()
    ns = {"df": DF.copy(), "pd": pd, "np": np}
    exec(A.code(o, DF), ns)
    pd.testing.assert_frame_equal(ns["df"], A.apply(DF, o))


def test_row_aggregate_and_str_cat():
    out = ops.get("aggregate")().apply(DF, {"columns": ["a", "b"], "func": "mean",
                                            "name": "m"})
    assert out["m"].tolist() == [3.0, 4.0, 7.0, 6.0, 6.0]
    out = ops.get("str.cat")().apply(DF, {"columns": ["g", "b", "a"], "sep": "/",
                                          "na_rep": "-", "name": "k"})
    assert out["k"].tolist() == ["x/5/1.0", "y/6/2.0", "x/7/-", "y/8/4.0", "y/8/4.0"]


# 追加したオプションを既定値以外にしても、画面の結果と書き出したコードが一致する
NON_DEFAULT = [
    ("dropna", {"thresh": 3, "ignore_index": True}),
    ("ffill", {"limit": 1, "limit_area": "inside"}),
    ("interpolate", {"limit": 1, "limit_area": "inside"}),
    ("drop_duplicates", {"subset": ["b"], "ignore_index": True}),
    ("sample", {"n": 8, "replace": True, "ignore_index": True, "weights": "b"}),
    ("sort_values", {"by": ["b"], "kind": "stable", "ignore_index": True}),
    ("sort_index", {"axis": "columns", "ascending": False}),
    ("nlargest", {"n": 2, "columns": ["b"], "keep": "all"}),
    ("reset_index", {"drop": False, "names": "番号"}),
    ("set_index", {"keys": ["g"], "append": True}),
    ("groupby", {"by": ["g"], "sort": False, "agg": "sum"}),
    ("describe", {"percentiles": "0.1, 0.9", "include": "all"}),
    ("value_counts", {"subset": ["g"], "ascending": True}),
    ("corr", {"min_periods": 2, "method": "spearman"}),
    ("cov", {"min_periods": 2, "ddof": 0}),
    ("pivot_table", {"index": "g", "values": ["a"], "fill_value": "0", "margins": True,
                     "aggfunc": "sum"}),
    ("shift", {"columns": ["b"], "fill_value": "0"}),
    ("rank", {"columns": ["a"], "na_option": "top", "pct": True}),
    ("rolling", {"columns": ["b"], "window": 2, "closed": "both", "step": 2}),
    ("ewm", {"columns": ["b"], "param": "alpha", "span": 0.5, "adjust": False,
             "ignore_na": True}),
    ("astype", {"columns": ["g"], "dtype": "float64", "errors": "ignore"}),
    ("to_numeric", {"columns": ["b"], "downcast": "integer"}),
    ("to_datetime", {"columns": ["g"], "dayfirst": True}),
]


@pytest.mark.parametrize("key,extra", NON_DEFAULT, ids=[k for k, _ in NON_DEFAULT])
def test_extra_options_code_matches(key, extra):
    cls = ops.get(key)
    o = autofill(cls.options, list(DF.columns), ["a", "b"])
    o.update(extra)
    out = cls().apply(DF.copy(), o)
    ns = {"df": DF.copy(), "pd": pd, "np": np}
    exec(cls().code(o, DF), ns)
    pd.testing.assert_frame_equal(ns["df"], out, check_dtype=False)


def test_merge_left_on_and_concat_keys():
    right = DF.groupby("g", as_index=False)["b"].sum().rename(columns={"g": "key"})
    m = ops.get("merge")
    o = {"how": "left", "left_on": "g", "right_on": "key", "indicator": True,
         "validate": "many_to_one", "suffixes": "_x, _y"}
    out = m().apply(DF, o, right)
    assert "_merge" in out.columns and len(out) == len(DF)
    ns = {"df": DF.copy(), "pd": pd, "o0": right}
    exec(m().code(o, DF, ["o0"]), ns)
    pd.testing.assert_frame_equal(ns["df"], out)
    c = ops.get("concat")
    o = {"axis": 0, "ignore_index": True, "keys": "前, 後", "join": "inner"}
    out = c().apply(DF, o, DF[["a", "b"]])
    assert list(out.columns) == ["keys", "a", "b"] and out["keys"].tolist()[-1] == "後"
    ns = {"df": DF.copy(), "pd": pd, "o0": DF[["a", "b"]]}
    exec(c().code(o, DF, ["o0"]), ns)
    pd.testing.assert_frame_equal(ns["df"], out)


def test_read_csv_options(tmp_path):
    from csv_plotter.graph.model import Graph, read_csv_kwargs
    p = tmp_path / "x.csv"
    p.write_text("# メモ\nA;B\n1,5;2\n3,5;4\n5,5;6\n", encoding="utf-8")
    o = {"filepath_or_buffer": str(p), "sep": ";", "decimal": ",", "comment": "#",
         "nrows": 2}
    assert read_csv_kwargs(o) == {"sep": ";", "nrows": 2, "decimal": ",", "comment": "#"}
    g = Graph()
    n = g.add("read_csv", o)
    nid = n.id if hasattr(n, "id") else n
    df = g.evaluate(nid)
    assert df["A"].tolist() == [1.5, 3.5]
    assert "sep=';'" in g.script()


def test_expression_can_use_str_and_other_builtins():
    df = pd.DataFrame({"Date": ["2026/12/14", "2026/12/15"], "Time": ["09:00", "10:30"]})
    E = ops.get("expression")()
    out = E.apply(df, {"expr": 'df.assign(Date_Time=df["Date"].astype(str) + " "'
                               ' + df["Time"].astype(str))'})
    assert out["Date_Time"].tolist() == ["2026/12/14 09:00", "2026/12/15 10:30"]
    out = E.apply(df, {"expr": "df.assign(n=len(df), r=round(1.26, 1), s=str(int(3.0)))"})
    assert out["n"].tolist() == [2, 2] and out["r"][0] == 1.3 and out["s"][0] == "3"
    with pytest.raises(NameError):   # ファイル操作や import は使えないまま
        E.apply(df, {"expr": "open('x.txt')"})
    with pytest.raises(NameError):
        E.apply(df, {"expr": "__import__('os')"})


S = pd.DataFrame({"s": ["Ａ1-b_2", " ab ", None, "x-y-z"], "v": [1.5, 2.0, 3.0, 4.0]})
STR_CASES = {
    "replace": {"pat": "-", "repl": "+"}, "contains": {"pat": "b"},
    "startswith": {"pat": "x"}, "endswith": {"pat": "z"}, "match": {"pat": "x"},
    "fullmatch": {"pat": "x.*"}, "extract": {"pat": r"(\w)-(\w)"},
    "split": {"pat": "-"}, "rsplit": {"pat": "-", "n": 1}, "partition": {"sep": "-"},
    "rpartition": {"sep": "-"}, "get_dummies": {"sep": "-"},
    "slice": {"start": "1", "stop": "3"}, "slice_replace": {"start": "0", "stop": "1", "repl": "#"},
    "get": {"i": 0}, "removeprefix": {"prefix": "x"}, "removesuffix": {"suffix": "z"},
    "count": {"pat": "-"}, "find": {"sub": "-"}, "rfind": {"sub": "-", "start": "1"},
    "pad": {"width": 8, "fillchar": "*"}, "center": {"width": 8, "fillchar": "*"},
}


@pytest.mark.parametrize("method", list(STR_METHODS))
def test_str_every_method(method):
    from csv_plotter.ops.strings import METHODS, _label
    from csv_plotter.options import defaults
    cls = ops.get("str")
    o = defaults(cls.options) | {"column": "s", "method": _label(method)}
    o.update(STR_CASES.get(method, {}))
    out = cls().apply(S.copy(), o)
    assert len(out.columns) > len(S.columns)
    ns = {"df": S.copy(), "pd": pd, "np": np}
    exec(cls().code(o, S), ns)
    pd.testing.assert_frame_equal(ns["df"], out, check_dtype=False)
    if METHODS[method][2]:
        assert any(c.startswith(f"s_{method}_") for c in out.columns)


def test_str_examples():
    from csv_plotter.ops.strings import _label
    cls = ops.get("str")
    o = {"column": "s", "method": _label("normalize"), "form": "NFKC", "name": "s"}
    assert cls().apply(S, o)["s"][0] == "A1-b_2"
    o = {"column": "s", "method": _label("split"), "pat": "-", "name": "p"}
    out = cls().apply(S, o)
    assert list(out.loc[3, ["p_0", "p_1", "p_2"]]) == ["x", "y", "z"]
    o = {"column": "v", "method": _label("replace"), "pat": ".", "repl": ",", "regex": False}
    assert cls().apply(S, o)["v_replace"][0] == "1,5"
    with pytest.raises(ValueError, match="pat"):
        cls().apply(S, {"column": "s", "method": _label("contains"), "pat": ""})
