"""散布図（ステップ1の動作確認用。ステップ3でオプションを充実させる）。"""
from __future__ import annotations

import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType


@register
class ScatterPlot(PlotType):
    key = "scatter"
    label = "散布図"
    order = 10
    options = (
        Option("x", "X軸", "column", numeric_only=True),
        Option("y", "Y軸", "column", numeric_only=True),
        Option("hue", "色分け (条件)", "column", optional=True, group="重ね描き"),
        Option("size", "点の大きさ", "float", default=30.0, minimum=1, maximum=500,
               step=5, group="体裁"),
        Option("alpha", "透明度", "float", default=0.8, minimum=0.05, maximum=1.0,
               step=0.05, group="体裁"),
    )

    def draw(self, df, opts, ax):
        sns.scatterplot(
            data=df, x=opts["x"], y=opts["y"], hue=opts.get("hue"),
            s=opts.get("size", 30), alpha=opts.get("alpha", 0.8),
            palette=opts.get("palette") if opts.get("hue") else None, ax=ax,
        )
        self.finish_axes(ax, opts)
