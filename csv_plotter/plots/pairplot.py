"""seaborn pairplot（figure-level グラフの例）。"""
from __future__ import annotations

import matplotlib.pyplot as plt
import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType


@register
class PairPlot(PlotType):
    key = "pairplot"
    label = "ペアプロット (pairplot)"
    downsample = "random"
    default_max_points = 5_000  # マス数 × 点数で重くなるので控えめに
    order = 50
    figure_level = True
    options = (
        Option("vars", "使う列", "columns", numeric_only=True,
               help="何も選ばなければ数値列すべて"),
        Option("hue", "色で分ける列", "column", optional=True, group="重ね描き (条件)"),
        Option("kind", "非対角の種類", "choice", default="scatter",
               choices=["scatter", "kde", "hist", "reg"]),
        Option("diag_kind", "対角の種類", "choice", default="auto",
               choices=["auto", "hist", "kde"]),
        Option("corner", "下三角のみ", "bool", default=False),
        Option("height", "1マスの大きさ(inch)", "float", default=2.0,
               minimum=1.0, maximum=6.0, step=0.5, group="体裁"),
    )

    def draw_figure(self, df, opts):
        hue = opts.get("hue")
        df = self.as_category(df, hue)
        vars_ = opts.get("vars") or [c for c in df.select_dtypes("number").columns
                                     if c != hue]
        if not vars_:
            raise ValueError("数値の列がありません")
        g = sns.pairplot(
            df, vars=vars_, hue=hue,
            kind=opts.get("kind", "scatter"), diag_kind=opts.get("diag_kind", "auto"),
            corner=bool(opts.get("corner")), height=float(opts.get("height", 2.0)),
            palette=self.hue_palette(opts, hue),
            plot_kws={"rasterized": True} if opts.get("kind", "scatter") == "scatter" else None,
        )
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
