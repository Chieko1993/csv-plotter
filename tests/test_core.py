import numpy as np
import pandas as pd
import pytest

from csv_plotter import plots
from csv_plotter.data import load_csv, numeric_columns
from csv_plotter.options import autofill
from csv_plotter.render import render, save_figure


@pytest.fixture
def df():
    rng = np.random.default_rng(0)
    return pd.DataFrame({"温度": rng.normal(size=40), "圧力": rng.normal(size=40),
                         "条件": rng.integers(0, 3, size=40)})


def test_registry_has_plots():
    keys = {c.key for c in plots.all_plot_types()}
    assert {"scatter", "line", "box", "hist", "pairplot"} <= keys


def test_load_csv_cp932(tmp_path):
    p = tmp_path / "sjis.csv"
    p.write_bytes("温度,圧力\n1,2\n3,4\n".encode("cp932"))
    d = load_csv(p)
    assert list(d.columns) == ["温度", "圧力"]
    assert numeric_columns(d) == ["温度", "圧力"]


@pytest.mark.parametrize("cls", plots.all_plot_types(), ids=lambda c: c.key)
def test_every_plot_renders_and_saves(cls, df, tmp_path):
    nums = ["温度", "圧力"]
    opts = autofill(cls.all_options(), list(df.columns), nums)
    fig = render(cls, df, opts)
    for ext in ("png", "pdf"):
        out = save_figure(fig, tmp_path / f"{cls.key}.{ext}")
        assert out.stat().st_size > 0


def test_save_rejects_other_formats(df, tmp_path):
    fig = render(plots.get("scatter"), df, {"x": "温度", "y": "圧力"})
    with pytest.raises(ValueError):
        save_figure(fig, tmp_path / "x.jpg")


@pytest.mark.parametrize("cls", plots.all_plot_types(), ids=lambda c: c.key)
def test_every_plot_with_hue(cls, df):
    opts = autofill(cls.all_options(), list(df.columns), ["温度", "圧力"])
    opts["hue"] = "条件"
    if "cols" in opts:      # ヒストグラムは列1つ + 色分け
        opts["cols"] = ["温度"]
    render(cls, df, opts)


def _labels(ax):
    return [t.get_text() for t in ax.get_legend().get_texts()]


def test_line_multiple_columns_overlay(df):
    fig = render(plots.get("line"), df, {"ys": ["温度", "圧力"], "palette": "deep"})
    ax = fig.axes[0]
    assert len(ax.lines) >= 2 and set(_labels(ax)) >= {"温度", "圧力"}
    assert ax.get_xlabel() == "行番号"


def test_line_mean_with_errorbar(df):
    render(plots.get("line"), df, {"x": "条件", "ys": ["温度"], "estimator": "平均",
                                   "errorbar": "標準偏差 (sd)"})


def test_box_group_and_multi(df):
    fig = render(plots.get("box"), df, {"ys": ["温度", "圧力"], "x": "条件",
                                        "points": True, "palette": "deep"})
    assert set(_labels(fig.axes[0])) == {"温度", "圧力"}
    render(plots.get("box"), df, {"ys": ["温度"], "horizontal": True})


def test_hist_options(df):
    for m in ("重ねる (透過)", "横に並べる", "積み上げ", "100%積み上げ"):
        render(plots.get("hist"), df, {"cols": ["温度", "圧力"], "multiple": m,
                                       "bins": 10, "stat": "割合", "kde": True})


def test_scatter_reg_and_axis_options(df):
    fig = render(plots.get("scatter"), df, {
        "x": "温度", "y": "圧力", "hue": "条件", "style": "条件", "reg": True,
        "palette": "deep", "xlabel": "T", "ylim": "", "ymin": "-5", "ymax": "5",
        "legend_loc": "outside", "title": "t"})
    ax = fig.axes[0]
    assert ax.get_xlabel() == "T" and ax.get_ylim() == (-5.0, 5.0)


def test_missing_required_option_message(df):
    with pytest.raises(ValueError, match="未選択"):
        render(plots.get("scatter"), df, {"x": "温度"})


def test_save_with_size(df, tmp_path):
    from matplotlib.image import imread
    fig = render(plots.get("scatter"), df, {"x": "温度", "y": "圧力"})
    out = save_figure(fig, tmp_path / "a.png", dpi=100, size=(4, 3))
    h, w = imread(out).shape[:2]
    assert 300 <= w <= 480 and 200 <= h <= 360
    assert tuple(fig.get_size_inches()) == (7, 5)


def test_thin_random_and_stride():
    big = pd.DataFrame({"a": np.arange(1000.0), "b": np.arange(1000.0)})
    sc, ln = plots.get("scatter")(), plots.get("line")()
    assert len(sc.thin(big, {"max_points": 100})) == 100
    assert sc.thin(big, {"max_points": 0}) is big
    s = ln.thin(big, {"max_points": 300})
    assert len(s) <= 300 and s.index.is_monotonic_increasing
    assert plots.get("hist")().thin(big, {"max_points": 10}) is big  # 統計系は間引かない


def test_box_many_columns_fast_path(df):
    fig = render(plots.get("box"), df, {"ys": ["温度", "圧力", "条件"], "points": True,
                                        "palette": "deep"})
    assert [t.get_text() for t in fig.axes[0].get_xticklabels()] == ["温度", "圧力", "条件"]


def test_estimate_grows_with_data(df):
    from csv_plotter.estimate import estimate, update_speed_factor
    big = pd.concat([df] * 2000, ignore_index=True)
    small = estimate(plots.get("scatter"), df, {"x": "温度", "y": "圧力", "max_points": 0})
    large = estimate(plots.get("scatter"), big, {"x": "温度", "y": "圧力", "max_points": 0})
    thin = estimate(plots.get("scatter"), big, {"x": "温度", "y": "圧力", "max_points": 1000})
    assert small.seconds < large.seconds and thin.points == 1000
    pair = estimate(plots.get("pairplot"), big, {"max_points": 0})
    assert pair.points == len(big) * 9  # 数値列3つ and "見積もり" in pair.text()
    assert update_speed_factor(1.0, 10, 20) > 1.0


def test_pairplot_point_size_and_label_font():
    import numpy as np
    import pandas as pd
    from csv_plotter import plots
    from csv_plotter.options import defaults
    from csv_plotter.render import render
    df = pd.DataFrame(np.random.default_rng(0).normal(size=(50, 3)), columns=list("abc"))
    cls = plots.get("pairplot")
    opts = {**defaults(cls.all_options()), "size": 3.0, "label_fontsize": 18.0, "tick_fontsize": 7.0}
    fig = render(cls, df, opts)
    ax = fig.axes[1]                       # 非対角のマス
    assert ax.collections[0].get_sizes()[0] == 3.0
    left = [a for a in fig.axes if a.get_ylabel()][0]
    assert left.yaxis.label.get_fontsize() == 18.0
    # 普通のグラフにも効く
    sc = plots.get("scatter")
    o = {**defaults(sc.all_options()), "x": "a", "y": "b", "label_fontsize": 20.0}
    f2 = render(sc, df, o)
    assert f2.axes[0].xaxis.label.get_fontsize() == 20.0


def test_label_and_tick_rotation():
    import numpy as np
    import pandas as pd
    from csv_plotter import plots
    from csv_plotter.options import defaults
    from csv_plotter.render import render
    df = pd.DataFrame(np.random.default_rng(0).normal(size=(30, 3)), columns=list("abc"))
    cls = plots.get("pairplot")
    o = {**defaults(cls.all_options()), "ylabel_rotation": 0.0, "xtick_rotation": 45.0}
    fig = render(cls, df, o)
    left = [a for a in fig.axes if a.get_ylabel()][0]
    assert left.yaxis.label.get_rotation() == 0.0
    bottom = [a for a in fig.axes if a.get_xlabel()][0]
    assert bottom.xaxis.get_major_ticks()[0].label1.get_rotation() == 45.0
