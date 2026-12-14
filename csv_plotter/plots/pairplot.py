"""seaborn pairplot（figure-level グラフの例）。"""
from __future__ import annotations

import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType


@register
class PairPlot(PlotType):
    key = "pairplot"
    label = "ペアプロット (pairplot)"
    order = 50
    figure_level = True
    options = (
        Option("vars", "使う列", "columns", numeric_only=True,
               help="何も選ばなければ数値列すべて"),
        Option("hue", "色分け (条件)", "column", optional=True, group="重ね描き"),
        Option("kind", "非対角の種類", "choice", default="scatter",
               choices=["scatter", "kde", "hist", "reg"]),
        Option("diag_kind", "対角の種類", "choice", default="auto",
               choices=["auto", "hist", "kde"]),
        Option("corner", "下三角のみ", "bool", default=False),
        Option("height", "1マスの大きさ(inch)", "float", default=2.0,
               minimum=1.0, maximum=6.0, step=0.5, group="体裁"),
    )

    def draw_figure(self, df, opts):
        g = sns.pairplot(
            df, vars=opts.get("vars") or None, hue=opts.get("hue"),
            kind=opts.get("kind", "scatter"), diag_kind=opts.get("diag_kind", "auto"),
            corner=bool(opts.get("corner")), height=float(opts.get("height", 2.0)),
            palette=opts.get("palette") if opts.get("hue") else None,
        )
        if opts.get("title"):
            g.figure.suptitle(opts["title"], y=1.02)
        if g.legend is not None and not opts.get("legend", True):
            g.legend.remove()
        return g.figure
