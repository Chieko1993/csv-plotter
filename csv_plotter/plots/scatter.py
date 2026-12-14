"""散布図。"""
from __future__ import annotations

import pandas as pd
import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType


@register
class ScatterPlot(PlotType):
    key = "scatter"
    label = "散布図"
    downsample = "random"
    order = 10
    options = (
        Option("x", "X軸", "column", numeric_only=True, datetime_ok=True),
        Option("y", "Y軸", "column", numeric_only=True, datetime_ok=True),
        Option("hue", "色で分ける列", "column", optional=True, group="重ね描き (条件)"),
        Option("style", "マーカー形で分ける列", "column", optional=True,
               group="重ね描き (条件)"),
        Option("reg", "回帰直線を引く", "bool", default=False, group="重ね描き (条件)",
               help="色分けしている場合は条件ごとに引きます"),
        Option("size", "点の大きさ", "float", default=30.0, minimum=1, maximum=500,
               step=5, group="体裁"),
        Option("alpha", "透明度", "float", default=0.8, minimum=0.05, maximum=1.0,
               step=0.05, group="体裁"),
    )

    def draw(self, df, opts, ax):
        self.require(opts, "x", "y")
        x, y, hue, style = opts["x"], opts["y"], opts.get("hue"), opts.get("style")
        df = self.as_category(self.as_category(df, hue), style)
        sns.scatterplot(data=df, x=x, y=y, hue=hue, style=style,
                        s=opts.get("size", 30), alpha=opts.get("alpha", 0.8),
                        palette=self.hue_palette(opts, hue), ax=ax,
                        rasterized=len(df) > 5000)  # PDF を軽くする
        if opts.get("reg") and any(pd.api.types.is_datetime64_any_dtype(df[c]) for c in (x, y)):
            raise ValueError("回帰直線は日時の軸では引けません（回帰直線のチェックを外してください）")
        if opts.get("reg"):
            if hue:
                colors = sns.color_palette(opts.get("palette"), df[hue].nunique())
                for color, (_, sub) in zip(colors, df.groupby(hue, sort=True)):
                    sns.regplot(data=sub, x=x, y=y, scatter=False, ci=None,
                                color=color, ax=ax, line_kws={"lw": 1.5})
            else:
                sns.regplot(data=df, x=x, y=y, scatter=False, ci=None, ax=ax,
                            color="0.2", line_kws={"lw": 1.5})
        self.date_axis(ax, df, x, y)
        self.finish_axes(ax, opts)
