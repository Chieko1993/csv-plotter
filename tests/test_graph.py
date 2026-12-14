import numpy as np
import pandas as pd
import pytest

from csv_plotter.graph.model import READ_CSV, Graph, GraphError


@pytest.fixture
def csv(tmp_path):
    p = tmp_path / "d.csv"
    pd.DataFrame({"a": [1, 2, 3, 4], "b": [10.0, np.nan, 30, 40],
                  "g": [1, 1, 2, 2]}).to_csv(p, index=False)
    return str(p)


def test_chain_and_cache(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    q = g.add("query", {"expr": "a >= 2"})
    d = g.add("dropna")
    g.connect(s.id, q.id)
    g.connect(q.id, d.id)
    out = g.evaluate(d.id)
    assert out["a"].tolist() == [3, 4]
    assert g.cached(q.id) is not None
    g.set_opts(q.id, {"expr": "a >= 1"})
    assert g.cached(d.id) is None and g.cached(s.id) is not None
    assert g.evaluate(d.id)["a"].tolist() == [1, 3, 4]


def test_disabled_node_passes_through(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    h = g.add("head", {"n": 1})
    g.connect(s.id, h.id)
    g.set_enabled(h.id, False)
    assert len(g.evaluate(h.id)) == 4


def test_merge_two_inputs(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    agg = g.add("groupby", {"by": ["g"], "columns": ["a"], "agg": "sum", "as_index": False})
    m = g.add("merge", {"on": "g", "how": "left", "suffixes": "_x, _sum"})
    g.connect(s.id, agg.id)
    g.connect(s.id, m.id, 0)
    g.connect(agg.id, m.id, 1)
    out = g.evaluate(m.id)
    assert out["a_sum"].tolist() == [3, 3, 7, 7]


def test_cycle_and_errors(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    a = g.add("head")
    b = g.add("tail")
    g.connect(s.id, a.id)
    g.connect(a.id, b.id)
    with pytest.raises(GraphError):
        g.connect(b.id, a.id)
    q = g.add("query", {"expr": "nope >"})
    g.connect(s.id, q.id)
    with pytest.raises(GraphError):
        g.evaluate(q.id)
    assert g.error(q.id)
    with pytest.raises(GraphError, match="入力"):
        g.evaluate(g.add("head").id)


def test_script_runs_and_matches(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    q = g.add("query", {"expr": "a > 1"})
    r = g.add("rolling", {"columns": ["b"], "window": 2, "func": "mean", "suffix": "_r",
                          "center": False, "min_periods": 1})
    g.connect(s.id, q.id)
    g.connect(q.id, r.id)
    ns = {}
    exec(g.script(r.id), ns)
    pd.testing.assert_frame_equal(ns[f"df{r.id}"], g.evaluate(r.id))


def test_save_load_roundtrip(csv, tmp_path):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv}, pos=(10, 20))
    h = g.add("head", {"n": 2})
    g.connect(s.id, h.id)
    p = tmp_path / "flow.json"
    g.save(str(p))
    g2 = Graph.load(str(p))
    assert g2.nodes[h.id].inputs == [s.id] and g2.nodes[s.id].pos == (10, 20)
    assert len(g2.evaluate(h.id)) == 2
    assert g2.add("head").id > h.id


def test_csv_reloaded_when_file_changes(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    assert len(g.evaluate(s.id)) == 4
    import os
    import time
    pd.DataFrame({"a": [1]}).to_csv(csv, index=False)
    os.utime(csv, (time.time() + 5, time.time() + 5))
    assert len(g.evaluate(s.id)) == 1


# ---- テスト報告（ノード）の高優先度 ----
def _src(tmp_path, df):
    from csv_plotter.graph.model import Graph
    p = tmp_path / "s.csv"
    df.to_csv(p, index=False)
    g = Graph()
    s = g.add("read_csv", {"filepath_or_buffer": str(p)})
    return g, s


def test_first_column_default_is_resolved(tmp_path):
    import pandas as pd
    g, s = _src(tmp_path, pd.DataFrame({"x": [3, 1, 2], "y": [1, 2, 3]}))
    for key in ("sort_values", "groupby", "value_counts", "set_index", "astype",
                "to_numeric", "rolling", "nlargest"):
        n = g.add(key)
        g.connect(s.id, n.id)
        g.evaluate(n.id)                       # KeyError: 'f' にならない
        assert "f" not in str(g.script(n.id)).split("by=")[-1][:6]
    n = g.add("sort_values")
    g.connect(s.id, n.id)
    assert g.evaluate(n.id)["x"].tolist() == [1, 2, 3]
    assert g.nodes[n.id].opts["by"] == ["x"]


def test_script_skips_unfinished_nodes(tmp_path):
    import pandas as pd
    g, s = _src(tmp_path, pd.DataFrame({"x": [1, 2]}))
    d = g.add("drop", {"columns": []})
    g.connect(s.id, d.id)
    q = g.add("iloc", {"start": "abc"})
    g.connect(s.id, q.id)
    code = g.script()
    assert "設定が未完成のため省略" in code
    assert "pd.read_csv" in code


def test_datetime_column_is_parsed_and_usable_as_x(tmp_path):
    import pandas as pd
    from csv_plotter import plots
    from csv_plotter.data import load_csv
    from csv_plotter.options import candidate_columns
    p = tmp_path / "t.csv"
    pd.DataFrame({"時刻": ["2026/12/01 09:00:00", "2026/12/01 09:00:10", "2026/12/01 09:00:20"],
                  "液面": [1.0, 2.0, 1.5]}).to_csv(p, index=False)
    df = load_csv(p)
    assert pd.api.types.is_datetime64_any_dtype(df["時刻"])
    x = [o for o in plots.get("line").options if o.key == "x"][0]
    assert "時刻" in candidate_columns(df, x)
    from csv_plotter.options import defaults
    from csv_plotter.render import render
    cls = plots.get("line")
    render(cls, df, {**defaults(cls.all_options()), "x": "時刻", "ys": ["液面"]})


def test_to_datetime_node():
    import pandas as pd
    from csv_plotter import ops
    df = pd.DataFrame({"t": ["2026-12-01 09:00", "x"]})
    out = ops.get("to_datetime")().apply(df, {"columns": ["t"], "format": "", "errors": "coerce"})
    assert pd.api.types.is_datetime64_any_dtype(out["t"]) and out["t"].isna().sum() == 1


def test_clip_round_abs_only_selected_columns():
    import pandas as pd
    from csv_plotter import ops
    df = pd.DataFrame({"id": [10, 20], "v": [-5.55, 9.0]})
    out = ops.get("clip")().apply(df, {"columns": ["v"], "lower": "1", "upper": "4"})
    assert out["id"].tolist() == [10, 20] and out["v"].tolist() == [1, 4]
    r = ops.get("round")().apply(pd.DataFrame({"id": [1.26], "v": [2.26]}), {"columns": ["v"], "decimals": 1})
    assert r["id"].tolist() == [1.26] and r["v"].tolist() == [2.3]
    assert ops.get("abs")().apply(df, {"columns": ["v"]})["v"].tolist() == [5.55, 9.0]


def test_concat_axis1_keeps_column_names():
    import pandas as pd
    from csv_plotter import ops
    a = pd.DataFrame({"液面": [1, 2]})
    b = pd.DataFrame({"液面": [3, 4], "温度": [5, 6]})
    out = ops.get("concat")().apply(a, {"axis": 1, "ignore_index": True}, b)
    assert list(out.columns) == ["液面", "液面_2", "温度"]


def test_pivot_table_is_flat_for_plots():
    import pandas as pd
    from csv_plotter import ops
    df = pd.DataFrame({"学年": [1, 1, 2, 2], "性別": [1, 2, 1, 2], "満足度": [3, 4, 5, 2]})
    out = ops.get("pivot_table")().apply(
        df, {"index": "学年", "columns": "性別", "values": ["満足度"], "aggfunc": "mean"})
    assert list(out.columns) == ["学年", "満足度_1", "満足度_2"]


# ---- テスト報告（ノード）の中優先度 ----
def test_zenkaku_numbers_in_query():
    import pandas as pd
    from csv_plotter.dataops import Condition, apply_query, build_query
    df = pd.DataFrame({"満足度": [1, 5, 4]})
    assert len(apply_query(df, "`満足度` >= ４")) == 2
    assert len(apply_query(df, build_query([Condition("満足度", "isin", "１、５")]))) == 2


def test_filter_like_and_regex_together_is_an_error():
    import pandas as pd
    import pytest
    from csv_plotter import ops
    with pytest.raises(ValueError, match="どれか1つ"):
        ops.get("filter")().apply(pd.DataFrame({"a": [1]}), {"like": "a", "regex": "b"})


def test_rename_to_existing_name_is_an_error():
    import pandas as pd
    import pytest
    from csv_plotter import ops
    with pytest.raises(ValueError, match="もうあります"):
        ops.get("rename")().apply(pd.DataFrame({"a": [1], "学年": [2]}),
                                  {"column": "a", "new": "学年"})


def test_loc_iloc_messages_are_japanese():
    import pandas as pd
    import pytest
    from csv_plotter import ops
    df = pd.DataFrame({"a": [1, 2]})
    with pytest.raises(ValueError, match="番号ではありません"):
        ops.get("iloc")().apply(df, {"row_start": "abc"})
    with pytest.raises(ValueError, match="iloc を使って"):
        ops.get("loc")().apply(df, {"row_start": "a"})


def test_flow_json_finds_csv_after_moving_folder(tmp_path):
    import shutil
    import pandas as pd
    from csv_plotter.graph.model import Graph
    d1 = tmp_path / "a"
    d1.mkdir()
    pd.DataFrame({"x": [1]}).to_csv(d1 / "d.csv", index=False)
    g = Graph()
    g.add("read_csv", {"filepath_or_buffer": str(d1 / "d.csv")})
    g.save(str(d1 / "flow.json"))
    shutil.move(str(d1), str(tmp_path / "b"))
    g2 = Graph.load(str(tmp_path / "b" / "flow.json"))
    n = next(iter(g2.nodes.values()))
    assert len(g2.evaluate(n.id)) == 1


def _line_fig(df, **opts):
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    from csv_plotter import plots
    from csv_plotter.options import defaults
    from csv_plotter.render import render
    cls = plots.get("line")
    fig = render(cls, df, {**defaults(cls.all_options()), **opts})
    FigureCanvasAgg(fig).draw()
    return fig


@pytest.mark.parametrize("fmt, expected", [
    ("自動", "2026/12/01 10:00"),          # ただの数字（「02」「30」）にしない
    ("日付と時刻", "2026/12/01 10:00"),
    ("時刻のみ", "10:00"),
])
def test_trend_datetime_axis_format(fmt, expected):
    t = pd.date_range("2026-12-01 09:00", periods=120, freq="7min")
    df = pd.DataFrame({"t": t, "a": np.arange(120.0)})
    labels = [x.get_text() for x in _line_fig(df, x="t", ys=["a"], date_format=fmt)
              .axes[0].get_xticklabels()]
    assert expected in labels


def test_trend_datetime_axis_date_only_and_custom():
    t = pd.date_range("2026-12-01", periods=72, freq="2h")
    df = pd.DataFrame({"t": t, "a": np.arange(72.0)})
    labels = [x.get_text() for x in _line_fig(df, x="t", ys=["a"], date_format="日付のみ")
              .axes[0].get_xticklabels()]
    assert "2026/12/02" in labels and len(set(labels)) == len(labels)   # 同じ日付が並ばない
    one_day = df.iloc[:6]
    labels = [x.get_text() for x in _line_fig(one_day, x="t", ys=["a"], date_format="日付のみ")
              .axes[0].get_xticklabels()]
    assert labels == ["2026/12/01"]
    labels = [x.get_text() for x in _line_fig(df, x="t", ys=["a"], date_format_custom="%m/%d %H時")
              .axes[0].get_xticklabels()]
    assert "12/02 00時" in labels
    with pytest.raises(ValueError, match="%"):
        _line_fig(df, x="t", ys=["a"], date_format_custom="YYYY")


def test_trend_seconds_shown_when_present():
    t = pd.date_range("2026-12-01 09:00:00", periods=60, freq="5s")
    df = pd.DataFrame({"t": t, "a": np.arange(60.0)})
    labels = [x.get_text() for x in _line_fig(df, x="t", ys=["a"], date_format="時刻のみ")
              .axes[0].get_xticklabels()]
    assert any(lab.count(":") == 2 for lab in labels if lab)


@pytest.mark.parametrize("style, line, marker", [
    ("線でつなぐ", True, False), ("点だけ", False, True), ("線と点", True, True)])
def test_trend_draw_style(style, line, marker):
    df = pd.DataFrame({"x": range(10), "a": np.arange(10.0), "b": np.arange(10.0) * 2,
                       "g": ["p", "q"] * 5})
    for extra in ({"ys": ["a"]}, {"ys": ["a", "b"], "hue": "g"}, {"ys": ["a"], "ys2": ["b"]}):
        ax = _line_fig(df, x="x", draw_style=style, **extra).axes[0]
        data = [ln for a in ax.figure.axes for ln in a.get_lines() if len(ln.get_xdata()) > 1]
        assert data
        assert all((ln.get_linestyle() not in ("None", "none", "")) == line for ln in data)
        assert all((ln.get_marker() not in (None, "None", "")) == marker for ln in data)


def test_trend_old_markers_setting_still_draws_points():
    df = pd.DataFrame({"x": range(5), "a": np.arange(5.0)})
    ax = _line_fig(df, x="x", ys=["a"], markers=True).axes[0]
    assert ax.get_lines()[0].get_marker() == "o"


def test_multi_graph_datetime_format_and_points_only():
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    from csv_plotter import multi
    from csv_plotter.options import defaults
    t = pd.date_range("2026-12-01 09:00", periods=50, freq="10min")
    df = pd.DataFrame({"t": t, "a": np.arange(50.0)})
    lay = multi.Layer(node=1, x="t", y="a", marker="なし", linestyle="なし (点だけ)")
    opts = {**defaults(multi.common_options("line")), "date_format": "時刻のみ"}
    fig = multi.render_layers("line", [(lay, "A", df)], opts)
    FigureCanvasAgg(fig).draw()
    ax = fig.axes[0]
    assert "10:00" in [x.get_text() for x in ax.get_xticklabels()]
    ln = ax.get_lines()[0]
    assert ln.get_linestyle() == "None" and ln.get_marker() == "o"
