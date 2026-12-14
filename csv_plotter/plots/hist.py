"""ヒストグラム。"""
from __future__ import annotations

import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType

STATS = {"度数": "count", "割合": "probability", "パーセント": "percent", "密度": "density"}
MULTIPLE = {"重ねる (透過)": "layer", "横に並べる": "dodge", "積み上げ": "stack",
            "100%積み上げ": "fill"}
ELEMENTS = {"棒": "bars", "階段": "step", "折れ線": "poly"}
YLABEL = {"count": "度数", "probability": "割合", "percent": "パーセント (%)", "density": "密度"}


@register
class HistPlot(PlotType):
    key = "hist"
    label = "ヒストグラム"
    order = 40
    options = (
        Option("cols", "列 (複数選ぶと重ねて表示)", "columns", default="first", numeric_only=True),
        Option("hue", "色で分ける列", "column", optional=True, group="重ね描き (条件)",
               help="列を1つだけ選んだ時に使えます"),
        Option("multiple", "重ね方", "choice", default="重ねる (透過)",
               choices=list(MULTIPLE), group="重ね描き (条件)"),
        Option("bins", "ビンの数 (0=自動)", "int", default=0, minimum=0, maximum=1000),
        Option("discrete", "整数ごとに数える (段階評価など)", "bool", default=False,
               help="1〜5 の満足度などは ON にすると、棒が数字の真上に隙間なく並びます"),
        Option("stat", "縦軸", "choice", default="度数", choices=list(STATS)),
        Option("common_norm", "全体で正規化 (割合/密度のとき)", "bool", default=False),
        Option("element", "描き方", "choice", default="棒", choices=list(ELEMENTS),
               group="体裁"),
        Option("kde", "なめらかな曲線 (KDE) も描く", "bool", default=False, group="体裁"),
        Option("horizontal", "横向き", "bool", default=False, group="体裁"),
    )

    def draw(self, df, opts, ax):
        cols = opts.get("cols") or []
        if not cols:
            raise ValueError("列を1つ以上チェックしてください")
        hue = opts.get("hue")
        if len(cols) == 1:
            self.group_count_check(df, hue, "色分け", 30)
            data, val = self.as_category(df, hue, 1000), cols[0]
        else:
            if hue:
                raise ValueError("列を複数選んだ時は『色で分ける列』は使えません")
            data, val, hue = self.melt(df, cols, []), "値", "系列"
            data = self.as_category(data, hue)
        kw = {"y": val} if opts.get("horizontal") else {"x": val}
        bins = opts.get("bins") or "auto"
        sns.histplot(data=data, hue=hue, bins=bins,
                     stat=STATS[opts.get("stat", "度数")],
                     multiple=MULTIPLE[opts.get("multiple", "重ねる (透過)")],
                     element=ELEMENTS[opts.get("element", "棒")],
                     common_norm=bool(opts.get("common_norm")),
                     kde=bool(opts.get("kde")), palette=self.hue_palette(opts, hue, data),
                     discrete=True if opts.get("discrete") else None,
                     ax=ax, **kw)
        # 縦軸名を日本語に（100%積み上げは割合）
        mult = MULTIPLE[opts.get("multiple", "重ねる (透過)")]
        name = "割合" if mult == "fill" else YLABEL[STATS[opts.get("stat", "度数")]]
        (ax.set_xlabel if opts.get("horizontal") else ax.set_ylabel)(name)
        if len(cols) > 1:
            (ax.set_ylabel if opts.get("horizontal") else ax.set_xlabel)(
                "、".join(cols) if len(cols) <= 3 else "")
        self.finish_axes(ax, opts)
