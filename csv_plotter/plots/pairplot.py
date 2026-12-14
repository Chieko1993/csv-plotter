"""seaborn pairplot（figure-level グラフの例）。"""
from __future__ import annotations

import matplotlib.pyplot as plt
import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType, apply_fonts, preferred_numeric


AUTO_MAX_VARS = 6


def pair_vars(df, opts) -> list[str]:
    """使う列。未選択なら数値列の先頭から最大6列（多すぎるとマス数が爆発するため）。"""
    if opts.get("vars"):
        return list(opts["vars"])
    hue = opts.get("hue")
    from csv_plotter.plots.base import is_id_like
    cols = [c for c in preferred_numeric(df) if c != hue and not is_id_like(df[c], c)]
    return cols[:AUTO_MAX_VARS]


@register
class PairPlot(PlotType):
    key = "pairplot"
    label = "ペアプロット (pairplot)"
    downsample = "random"
    default_max_points = 5_000  # マス数 × 点数で重くなるので控えめに
    order = 50
    figure_level = True
    options = (
        Option("vars", "使う列 (未選択=先頭6列)", "columns", numeric_only=True,
               help="何も選ばなければ数値列の先頭から6列。列数の2乗のマスを描くので多いと重くなります"),
        Option("hue", "色で分ける列", "column", optional=True, group="重ね描き (条件)"),
        Option("kind", "非対角の種類", "choice", default="scatter",
               choices=["scatter", "kde", "hist", "reg"]),
        Option("diag_kind", "対角の種類", "choice", default="auto",
               choices=["auto", "hist", "kde"]),
        Option("corner", "下三角のみ", "bool", default=False),
        Option("size", "点の大きさ (散布図の s)", "float", default=15.0, minimum=0.5,
               maximum=500, step=1, group="体裁",
               help="非対角が scatter / reg のときの点の面積。点が多いときは小さくすると見やすい"),
        Option("alpha", "点の透明度", "float", default=0.8, minimum=0.05, maximum=1.0,
               step=0.05, group="体裁"),
        Option("height", "1マスの大きさ(inch)", "float", default=2.0,
               minimum=1.0, maximum=6.0, step=0.5, group="体裁"),
    )

    def draw_figure(self, df, opts):
        hue = opts.get("hue")
        self.group_count_check(df, hue, "色分け", 30)
        df = self.as_category(df, hue, 1000)
        vars_ = pair_vars(df, opts)
        if not vars_:
            raise ValueError("数値の列がありません")
        kind = opts.get("kind", "scatter")
        pts = {"s": float(opts.get("size", 15.0)), "alpha": float(opts.get("alpha", 0.8)),
               "rasterized": True}
        plot_kws = (pts if kind == "scatter"
                    else {"scatter_kws": pts} if kind == "reg" else None)
        g = sns.pairplot(
            df, vars=vars_, hue=hue,
            kind=kind, diag_kind=opts.get("diag_kind", "auto"),
            corner=bool(opts.get("corner")), height=float(opts.get("height", 2.0)),
            palette=self.hue_palette(opts, hue, df),
            plot_kws=plot_kws,
        )
        if g.legend is not None:
            for h in getattr(g.legend, "legend_handles", []):   # 凡例の点は薄くしない
                if h is not None:
                    h.set_alpha(1)
        if apply_fonts(g.figure, opts):
            g.tight_layout()  # 角度や文字サイズを変えたら余白を詰め直す（凡例は外に残す）
        loc = opts.get("legend_loc", "best")
        if g.legend is not None and loc not in ("best", "outside"):
            sns.move_legend(g, loc, bbox_to_anchor=None, frameon=True)
        # 画面の大きさに押し込まれても、保存は「1マスの大きさ」どおりにする
        g.figure._natural_size = tuple(g.figure.get_size_inches())
        g.figure._grid = g   # 画面の大きさが変わったら g.tight_layout() で詰め直す
        if opts.get("title"):
            g.figure.suptitle(opts["title"], y=1.02)
        if g.legend is not None and not opts.get("legend", True):
            g.legend.remove()
        if not opts.get("grid", True):
            for ax in g.axes.flat:
                if ax is not None:
                    ax.grid(False)
        plt.close(g.figure)  # pyplot の管理から外す（画面側のキャンバスで表示する）
        return g.figure
