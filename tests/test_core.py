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


# ---- テスト報告（グラフ）----
def _survey():
    import numpy as np
    import pandas as pd
    rng = np.random.default_rng(1)
    n = 200
    return pd.DataFrame({"回答者ID": range(1, n + 1), "学年": rng.choice([4, 3, 1, 2], n),
                         "勉強時間_h": rng.uniform(0, 5, n), "GPA": rng.uniform(1, 4, n).round(2),
                         "満足度": rng.integers(1, 6, n)})


def _render(key, df, **o):
    from csv_plotter import plots
    from csv_plotter.options import defaults
    from csv_plotter.render import render
    cls = plots.get(key)
    return render(cls, df, {**defaults(cls.all_options()), **o})


def test_grid_off_really_hides_grid():
    fig = _render("scatter", _survey(), x="勉強時間_h", y="GPA", grid=False)
    ax = fig.axes[0]
    assert not any(l.get_visible() for l in ax.get_xgridlines())


def test_category_order_and_reg_line_colors_match():
    import matplotlib.colors as mc
    fig = _render("scatter", _survey(), x="勉強時間_h", y="GPA", hue="学年", reg=True)
    ax = fig.axes[0]
    leg = [t.get_text() for t in ax.get_legend().get_texts()]
    assert leg == ["1", "2", "3", "4"]
    pts = ax.collections[0]
    # 線の色の順番 = 凡例の順番
    line_colors = [mc.to_hex(l.get_color()) for l in ax.get_lines()]
    hcols = [mc.to_hex(h.get_facecolor()[0] if hasattr(h, "get_facecolor") else h.get_color())
             for h in ax.get_legend().legend_handles]
    assert line_colors[:4] == hcols[:4]


def test_continuous_hue_keeps_legend_small():
    fig = _render("scatter", _survey(), x="勉強時間_h", y="満足度", hue="GPA")
    assert len(fig.axes[0].get_legend().get_texts()) <= 12


def test_box_too_many_groups_is_an_error():
    import pytest
    with pytest.raises(ValueError, match="多すぎます"):
        _render("box", _survey(), ys=["勉強時間_h"], x="GPA")


def test_hist_discrete_and_japanese_ylabel():
    fig = _render("hist", _survey(), cols=["満足度"], discrete=True)
    assert fig.axes[0].get_ylabel() == "度数"
    fig = _render("hist", _survey(), cols=["満足度"], hue="学年", multiple="100%積み上げ")
    assert fig.axes[0].get_ylabel() == "割合"


def test_axis_range_must_be_number_and_log_needs_positive():
    import pytest
    with pytest.raises(ValueError, match="数字以外"):
        _render("scatter", _survey(), x="勉強時間_h", y="GPA", xmin="abc")
    import pandas as pd
    with pytest.raises(ValueError, match="対数"):
        _render("scatter", pd.DataFrame({"a": [0, 1, 2], "b": [1, 2, 3]}), x="a", y="b", logx=True)


def test_line_zigzag_note_and_multi_y_label():
    import pandas as pd
    df = pd.DataFrame({"経過": [0, 1, 2] * 3, "実験": [1] * 3 + [2] * 3 + [3] * 3,
                       "液面": range(9), "フロート": range(9)})
    fig = _render("line", df, x="経過", ys=["液面", "フロート"])
    assert any("色分け" in n for n in fig._notes)
    assert fig.axes[0].get_ylabel() == "液面、フロート"
    assert fig.axes[0].get_legend().get_title().get_text() == ""


def test_pairplot_default_vars_skip_id_and_saves_at_natural_size(tmp_path):
    from PIL import Image
    from csv_plotter.render import save_figure
    fig = _render("pairplot", _survey(), hue="学年")
    labels = {a.get_xlabel() for a in fig.axes}
    assert "回答者ID" not in labels
    nat = fig._natural_size
    fig.set_size_inches(4, 3)            # 画面に押し込まれた状態
    save_figure(fig, tmp_path / "p.png", dpi=50)
    w, h = Image.open(tmp_path / "p.png").size
    assert w > 4 * 50 * 1.5


def test_preferred_numeric_puts_ids_last():
    from csv_plotter.plots.base import preferred_numeric
    order = preferred_numeric(_survey())
    assert order[0] in ("勉強時間_h", "GPA") and order[-1] == "回答者ID"


def test_replace_node():
    import pandas as pd
    from csv_plotter import ops
    out = ops.get("replace")().apply(pd.DataFrame({"性別": [1, 2, 1]}),
                                     {"columns": ["性別"], "mapping": "1＝男性、2=女性"})
    assert out["性別"].tolist() == ["男性", "女性", "男性"]


def test_line_with_second_and_third_y_axes(tmp_path):
    import pandas as pd
    from csv_plotter.render import save_figure
    df = pd.DataFrame({"秒": range(10), "液面": range(10), "フロート": range(10),
                       "温度": [20 + i * 0.1 for i in range(10)], "流量": [100 * i for i in range(10)]})
    fig = _render("line", df, x="秒", ys=["液面", "フロート"], ys2=["温度"], ys3=["流量"],
                  y2label="温度 (℃)", y2min="0", y2max="40")
    assert len(fig.axes) == 3
    assert fig.axes[1].get_ylabel() == "温度 (℃)" and fig.axes[1].get_ylim() == (0, 40)
    assert [t.get_text() for t in fig.axes[0].get_legend().get_texts()] == ["液面", "フロート", "温度", "流量"]
    save_figure(fig, tmp_path / "m.png", dpi=50)


def test_text_axis_is_read_as_datetime_or_rejected_quickly():
    import time
    n = 5000
    t = pd.date_range("2026-12-01", periods=n, freq="s")
    df = pd.DataFrame({"Date": t.strftime("%Y/%m/%d"), "Time": t.strftime("%H:%M:%S"),
                       "v": np.arange(n, dtype=float)})
    df["Date_Time"] = df["Date"] + df["Time"]          # 空白なしでつないだ文字の列
    for key in ("line", "scatter"):
        cls = plots.get(key)
        o = autofill(cls.all_options(), list(df.columns), ["v"])
        o.update({"x": "Date_Time", "y": "v", "ys": ["v"]})
        t0 = time.perf_counter()
        fig = render(cls, df, o)
        assert time.perf_counter() - t0 < 10
        assert any("日時として読みました" in s for s in fig._notes)
    df["code"] = [f"A{i}" for i in range(n)]           # 日時でない文字の列 → すぐエラー
    cls = plots.get("scatter")
    o = autofill(cls.all_options(), list(df.columns), ["v"])
    o.update({"x": "code", "y": "v"})
    with pytest.raises(ValueError, match="to_datetime"):
        render(cls, df, o)


def test_crash_report(tmp_path, monkeypatch):
    from csv_plotter import crash
    monkeypatch.setattr(crash, "report_dir", lambda: tmp_path / "reports")
    crash.breadcrumb("グラフ描画 開始: scatter")
    try:
        raise RuntimeError("test")
    except RuntimeError:
        import sys
        crash.log_exception(*sys.exc_info())
    p = crash.make_report("ノード数: 3")
    text = p.read_text(encoding="utf-8")
    assert "RuntimeError: test" in text and "グラフ描画 開始" in text and "ノード数: 3" in text
    assert "## 今のスレッド" in text


def test_multi_layers_errors_are_clear():
    from csv_plotter.multi import Layer, common_options, render_layers
    from csv_plotter.options import defaults
    a = pd.DataFrame({"t": pd.date_range("2026-01-01", periods=10, freq="h"),
                      "v": np.arange(10.0)})
    b = pd.DataFrame({"t": np.arange(10.0), "v": np.arange(10.0)})
    o = defaults(common_options("line"))
    with pytest.raises(ValueError, match="型がレイヤーでそろって"):
        render_layers("line", [(Layer(1, x="t", y="v"), "A", a), (Layer(2, x="t", y="v"), "B", b)], o)
    with pytest.raises(ValueError, match="列を選んで"):
        render_layers("line", [(Layer(1, x="t"), "A", a)], o)
    with pytest.raises(ValueError, match="表示するレイヤー"):
        render_layers("line", [(Layer(1, x="t", y="v", visible=False), "A", a)], o)
    big = pd.DataFrame({"x": np.arange(200_000.0), "y": np.arange(200_000.0)})
    o["max_points"] = 1000
    fig = render_layers("scatter", [(Layer(1, x="x", y="y"), "A", big)], o)
    assert any("1,000 点" in n for n in fig._notes)


def test_ticks_and_minor_grid():
    from matplotlib.ticker import AutoMinorLocator, MultipleLocator
    df = pd.DataFrame({"x": np.arange(100.0), "y": np.arange(100.0) ** 0.5,
                       "t": pd.date_range("2026-01-01", periods=100, freq="h")})
    cls = plots.get("scatter")
    o = autofill(cls.all_options(), list(df.columns), ["x", "y"])
    o.update({"x": "x", "y": "y", "xstep": "10", "xminor": 5, "yticks": 4, "grid_minor": True,
              "grid_axis": "横線だけ (Y)"})
    fig = render(cls, df, o)
    ax = fig.axes[0]
    assert isinstance(ax.xaxis.get_major_locator(), MultipleLocator)
    assert 0.0 in ax.get_xticks() and 10.0 in ax.get_xticks()
    assert isinstance(ax.xaxis.get_minor_locator(), AutoMinorLocator)
    assert len([t for t in ax.get_yticks() if 0 <= t <= 10]) <= 6
    assert not any(line.get_visible() for line in ax.get_xgridlines())   # 縦線は引かない
    # 日時の軸: 数は使える、間隔はエラーで案内
    cls = plots.get("line")
    o = autofill(cls.all_options(), list(df.columns), ["y"])
    o.update({"x": "t", "ys": ["y"], "xticks": 4})
    fig = render(cls, df, o)
    assert 2 <= len(fig.axes[0].get_xticks()) <= 8
    o["xstep"] = "1"
    with pytest.raises(ValueError, match="日時"):
        render(cls, df, o)
    # 箱ひげの条件の軸は変えない（エラーにならない）
    cls = plots.get("box")
    o = autofill(cls.all_options(), list(df.columns), ["y"])
    o.update({"xticks": 3, "yticks": 3})
    render(cls, df.assign(g=np.arange(100) % 3), o)


def test_scatter_colormap_by_time_with_path_and_endpoints():
    n = 300
    df = pd.DataFrame({"t": pd.date_range("2026-12-01", periods=n, freq="min"),
                       "x": np.arange(n) % 17, "y": np.arange(n) % 11, "g": np.arange(n) % 3})
    cls = plots.get("scatter")
    o = autofill(cls.all_options(), list(df.columns), ["x", "y"])
    o.update({"x": "x", "y": "y", "cmap_col": "t", "hue": "g", "path": True, "endpoints": True,
              "cmin": "2026-12-01 01:00"})
    fig = render(cls, df, o)
    assert len(fig.axes) == 2                                   # 本体 + カラーバー
    assert fig.axes[1].get_ylabel() == "t"
    labels = [t.get_text() for t in fig.axes[0].get_legend().get_texts()]
    assert labels == ["始点", "終点"]
    assert any("色で分ける列" in s for s in fig._notes)
    o["cmin"] = "あした"
    with pytest.raises(ValueError, match="日時として読めません"):
        render(cls, df, o)
    o.update({"cmin": "", "cmap_col": "x", "path": False, "endpoints": False, "colorbar": False})
    fig = render(cls, df, o)
    assert len(fig.axes) == 1 and fig.axes[0].get_legend() is None


def test_multi_scatter_colormap_layers_share_range():
    from csv_plotter.multi import Layer, common_options, render_layers
    from csv_plotter.options import defaults
    a = pd.DataFrame({"t": pd.date_range("2026-12-01", periods=50, freq="h"),
                      "x": np.arange(50.0), "y": np.arange(50.0)})
    b = a.iloc[25:].assign(y=lambda d: d.y + 5)
    o = defaults(common_options("scatter"))
    items = [(Layer(1, x="x", y="y", cmap_col="t"), "A", a),
             (Layer(2, x="x", y="y", cmap_col="t", marker="■"), "B", b)]
    fig = render_layers("scatter", items, o)
    cols = [c for c in fig.axes[0].collections if c.get_array() is not None]
    assert len(cols) == 2 and cols[0].get_clim() == cols[1].get_clim()
    assert len(fig.axes) == 2      # カラーバーは1つだけ



def test_heatmap_corr_and_pivot():
    rng = np.random.default_rng(0)
    d = pd.DataFrame({"T": np.repeat([20, 40, 60], 20), "P": np.tile([1, 2], 30),
                      "a": rng.normal(size=60), "b": rng.normal(size=60)})
    cls = plots.get("heatmap")
    ax = render(cls, d, {"mode": "相関行列 (corr)", "cols": ["a", "b", "T"],
                         "triangle": True}).axes[0]
    assert len(ax.texts) == 6            # 3×3 の下三角（対角含む）
    ax = render(cls, d, {"mode": "2つの列で集計 (pivot_table)", "index": "T", "columns": "P",
                         "values": "a", "aggfunc": "平均 (mean)"}).axes[0]
    assert len(ax.texts) == 6 and ax.get_ylabel() == "T"
    with pytest.raises(ValueError, match="書式"):
        render(cls, d, {"mode": "相関行列 (corr)", "fmt": "zz"})


def test_regplot_equation_and_hue():
    from csv_plotter.plots.regplot import equation, poly_fit
    x = np.arange(50.0)
    coef, r2 = poly_fit(x, 2 * x + 1, 1)
    assert abs(r2 - 1) < 1e-9 and equation(coef).startswith("y = 2x + 1")
    d = pd.DataFrame({"x": np.r_[x, x], "y": np.r_[2 * x, -x], "g": ["A"] * 50 + ["B"] * 50})
    ax = render(plots.get("regplot"), d, {"x": "x", "y": "y", "hue": "g", "order": 2,
                                          "ci": "なし"}).axes[0]
    assert sum("R²" in t.get_text() for t in ax.texts) == 2


def test_bar_estimators_and_count():
    d = pd.DataFrame({"c": ["b", "a", "b", "c", "a", "b"], "v": [1, 2, 3, 4, 5, 6.0]})
    cls = plots.get("bar")
    ax = render(cls, d, {"x": "c", "ys": ["v"], "estimator": "合計 (sum)",
                         "order": "値の大きい順", "labels": True}).axes[0]
    assert [t.get_text() for t in ax.get_xticklabels()] == ["b", "a", "c"]
    assert [p.get_height() for p in ax.patches] == [10, 7, 4]
    ax = render(cls, d, {"x": "c", "estimator": "件数 (countplot)", "order": "名前の順"}).axes[0]
    assert [p.get_height() for p in ax.patches] == [2, 3, 1]


@pytest.mark.parametrize("mode", ["線", "塗りつぶし"])
def test_scatter_density_contours(df, mode):
    fig = render(plots.get("scatter"), df, {"x": "温度", "y": "圧力", "hue": "条件",
                                            "kde2d": mode, "kde_max": 200})
    ax = fig.axes[0]
    from matplotlib.collections import PathCollection
    # 点（PathCollection）のほかに等高線が増えている
    assert len(ax.collections) > sum(isinstance(c, PathCollection) for c in ax.collections) or \
        len(ax.collections) > 2


def test_scatter_density_only_contours_and_text_column_error(df):
    fig = render(plots.get("scatter"), df, {"x": "温度", "y": "圧力", "kde2d": "線",
                                            "kde_points": False})
    from matplotlib.collections import PathCollection
    assert not any(isinstance(c, PathCollection) and len(c.get_offsets()) == len(df)
                   for c in fig.axes[0].collections)
    d = df.assign(t=["a"] * len(df))
    with pytest.raises(ValueError, match="数値"):
        render(plots.get("scatter"), d, {"x": "t", "y": "圧力", "kde2d": "線"})


def test_hexbin_counts_and_value_color(df):
    fig = render(plots.get("hexbin"), df, {"x": "温度", "y": "圧力", "gridsize": 10})
    hb = fig.axes[0].collections[0]
    assert hb.get_array().sum() == df[["温度", "圧力"]].dropna().shape[0]
    fig = render(plots.get("hexbin"), df, {"x": "温度", "y": "圧力", "C": "圧力",
                                           "reduce": "max", "bins": "点の数 (対数)"})
    assert "圧力 の max" in fig.axes[1].get_ylabel()


def test_scatter_hue_datetime_uses_colormap_not_huge_legend():
    """日時の列で色分けすると、凡例が 4,000 項目になって Windows で落ちていた。"""
    n = 4193
    d = pd.DataFrame({"a": np.random.rand(n), "b": np.random.rand(n),
                      "t": pd.date_range("2026-11-08 02:00", periods=n, freq="1s")})
    fig = render(plots.get("scatter"), d, {"x": "a", "y": "b", "hue": "t"})
    assert fig.axes[0].get_legend() is None
    assert any("カラーマップ" in m for m in fig._notes)
    assert len(fig.axes) == 2          # カラーバー


def test_too_many_groups_is_a_clear_error():
    n = 500
    d = pd.DataFrame({"a": np.arange(n), "b": np.arange(n), "s": [f"id{i}" for i in range(n)]})
    with pytest.raises(ValueError, match="多すぎます"):
        render(plots.get("scatter"), d, {"x": "a", "y": "b", "hue": "s"})
    with pytest.raises(ValueError, match="多すぎます"):
        render(plots.get("line"), d, {"x": "a", "ys": ["b"], "hue": "s"})
    # 連続値の数値はグラデーションなのでそのまま描ける
    render(plots.get("scatter"), d, {"x": "a", "y": "b", "hue": "b"})


def test_render_drops_oversized_legend():
    from matplotlib.figure import Figure
    from csv_plotter.render import _limit_legends
    fig = Figure()
    ax = fig.add_subplot(111)
    for i in range(80):
        ax.plot([0, 1], [i, i], label=str(i))
    ax.legend()
    notes = []
    _limit_legends(fig, notes)
    assert ax.get_legend() is None and notes


def _box_widths(fig):
    """描いた箱 (PathPatch) の幅を X 方向の大きさで返す。"""
    from matplotlib.patches import PathPatch
    ax = fig.axes[0]
    out = []
    for p in ax.patches:
        if isinstance(p, PathPatch):
            xs = p.get_path().vertices[:, 0]
            out.append(round(float(xs.max() - xs.min()), 3))
    return out


def test_box_width_not_split_when_hue_matches_group():
    """日付ごとに色が1つだけの色分けで、箱が色の数で割られて細くならない。"""
    rng = np.random.default_rng(1)
    days = pd.to_datetime(["2026-01-01", "2026-01-03", "2026-01-04", "2026-01-06"])
    d = pd.DataFrame({"日付": np.repeat(days, 50), "値": rng.normal(size=200)})
    d["ロット"] = d["日付"].dt.strftime("L%d")
    fig = render(plots.get("box"), d, {"ys": ["値"], "x": "日付", "hue": "ロット"})
    w = _box_widths(fig)
    assert len(w) == 4 and all(abs(v - 0.8) < 0.02 for v in w), w
    # 箱の中心が目盛りの位置にある（横にずれない）
    ax = fig.axes[0]
    xs = [p.get_path().vertices[:, 0] for p in ax.patches if type(p).__name__ == "PathPatch"]
    centers = sorted(round(float(v.max() + v.min()) / 2, 2) for v in xs)
    assert centers == [0.0, 1.0, 2.0, 3.0]
    fig = render(plots.get("box"), d, {"ys": ["値"], "x": "日付", "hue": "日付"})
    assert all(abs(v - 0.8) < 0.02 for v in _box_widths(fig))
    fig = render(plots.get("box"), d, {"ys": ["値"], "x": "日付", "hue": "ロット", "width": 0.5})
    assert all(abs(v - 0.5) < 0.02 for v in _box_widths(fig))


def test_box_hue_still_dodges_when_nested():
    """1つのグループに色が2つ以上あるときは今までどおり横に並べる。"""
    rng = np.random.default_rng(2)
    d = pd.DataFrame({"条件": np.repeat(["A", "B"], 40), "群": np.tile(["x", "y"], 40),
                      "値": rng.normal(size=80)})
    fig = render(plots.get("box"), d, {"ys": ["値"], "x": "条件", "hue": "群"})
    w = _box_widths(fig)
    assert len(w) == 4 and all(v < 0.5 for v in w), w


def test_multi_box_width_option():
    from csv_plotter import multi
    keys = {o.key: o for o in multi.common_options("box")}
    assert keys["box_width"].default == 0.8
    assert "box_width" not in {o.key for o in multi.common_options("scatter")}
