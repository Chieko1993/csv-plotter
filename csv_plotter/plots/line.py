"""トレンド（折れ線）グラフ。"""
from __future__ import annotations

import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType

INDEX = "(行番号)"


@register
class LinePlot(PlotType):
    key = "line"
    label = "トレンド (折れ線)"
    downsample = "stride"
    order = 20
    options = (
        Option("x", "X軸 (なし=行番号。日時の列も可)", "column", optional=True, numeric_only=True,
               datetime_ok=True),
        Option("ys", "Y軸の列 (複数選ぶと重ねて表示)", "columns", default="first", numeric_only=True),
        Option("hue", "色で分ける列", "column", optional=True, group="重ね描き (条件)",
               help="Y を複数選んだ場合は線の形 (実線/破線) で分けます"),
        Option("estimator", "同じXが複数あるとき", "choice", default="そのまま結ぶ",
               choices=["そのまま結ぶ", "平均", "中央値"]),
        Option("errorbar", "ばらつきの帯", "choice", default="なし",
               choices=["なし", "標準偏差 (sd)", "95%信頼区間 (ci)"]),
        Option("markers", "点を表示", "bool", default=False, group="体裁"),
        Option("linewidth", "線の太さ", "float", default=1.5, minimum=0.2,
               maximum=10, step=0.5, group="体裁"),
    )

    def draw(self, df, opts, ax):
        ys = opts.get("ys") or []
        if not ys:
            raise ValueError("Y軸の列を1つ以上チェックしてください")
        x, hue = opts.get("x"), opts.get("hue")
        df = self.as_category(df, hue).reset_index(names=INDEX)
        if x is None:
            x = INDEX
        est = {"そのまま結ぶ": None, "平均": "mean", "中央値": "median"}[
            opts.get("estimator", "そのまま結ぶ")]
        err = {"なし": None, "標準偏差 (sd)": "sd", "95%信頼区間 (ci)": ("ci", 95)}[
            opts.get("errorbar", "なし")]
        if est is None:
            err = None
        kw = dict(estimator=est, errorbar=err, marker="o" if opts.get("markers") else None,
                  linewidth=opts.get("linewidth", 1.5), ax=ax, sort=True)
        if len(ys) == 1:
            sns.lineplot(data=df, x=x, y=ys[0], hue=hue,
                         palette=self.hue_palette(opts, hue), **kw)
        else:
            long = self.melt(df, ys, [x, hue])
            if hue:
                sns.lineplot(data=long, x=x, y="値", hue=hue, style="系列",
                             palette=opts.get("palette"), **kw)
            else:
                sns.lineplot(data=long, x=x, y="値", hue="系列",
                             palette=opts.get("palette"), **kw)
        if x == INDEX:
            ax.set_xlabel("行番号")
        self.date_axis(ax, df, x)
        self.finish_axes(ax, opts)
