"""棒グラフ（seaborn barplot / countplot）。"""
from __future__ import annotations

import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType

ESTIMATORS = {"平均 (mean)": "mean", "中央値 (median)": "median", "合計 (sum)": "sum",
              "最大 (max)": "max", "最小 (min)": "min", "件数 (countplot)": "count"}
ERRORBARS = {"なし": None, "標準偏差 (sd)": "sd", "標準誤差 (se)": "se",
             "95%信頼区間 (ci)": ("ci", 95)}
ORDERS = ["データの順", "名前の順", "値の大きい順", "値の小さい順"]


@register
class BarPlot(PlotType):
    key = "bar"
    label = "棒グラフ (barplot)"
    order = 35
    options = (
        Option("x", "グループ (棒を並べる列)", "column", optional=True,
               help="例: 条件の列。数値の列でも、値ごとに1本の棒になります"),
        Option("ys", "値の列 (複数選ぶと色で分けて並べる)", "columns", default="first",
               numeric_only=True, help="集計が『件数』のときは使いません"),
        Option("estimator", "集計 (estimator)", "choice", default="平均 (mean)",
               choices=list(ESTIMATORS)),
        Option("errorbar", "誤差棒 (errorbar)", "choice", default="なし", choices=list(ERRORBARS)),
        Option("hue", "色で分ける列", "column", optional=True, group="重ね描き (条件)"),
        Option("order", "棒の並び順", "choice", default="データの順", choices=ORDERS),
        Option("labels", "棒の上に値を書く", "bool", default=False, group="体裁"),
        Option("label_fmt", "値の書式", "text", default="{:.3g}", group="体裁",
               help="例: {:.1f} → 12.3、{:,.0f} → 1,234"),
        Option("horizontal", "横向き", "bool", default=False, group="体裁"),
        Option("width", "棒の幅", "float", default=0.8, minimum=0.1, maximum=1.0, step=0.1,
               group="体裁"),
    )

    def draw(self, df, opts, ax):
        x, hue = opts.get("x"), opts.get("hue")
        est = ESTIMATORS.get(opts.get("estimator", "平均 (mean)"), "mean")
        ys = list(opts.get("ys") or [])
        self.group_count_check(df, x, "グループ", 100)
        self.group_count_check(df, hue, "色分け", 30)
        df = self.as_category(self.as_category(df, x, 1000), hue, 1000)
        horizontal = bool(opts.get("horizontal"))
        if est == "count":
            if not x and not hue:
                raise ValueError("件数を数えるときは『グループ』か『色で分ける列』を選んでください")
            cat = x or hue
            data, val = df, None
        else:
            if not ys:
                raise ValueError("値の列を1つ以上チェックしてください")
            if len(ys) == 1:
                data, val, cat = df, ys[0], x
            else:
                if x and hue:
                    raise ValueError("値を複数選んだ時は『グループ』と『色』の両方は使えません")
                data, val = self.melt(df, ys, [x, hue]), "値"
                cat, hue = (x, "系列") if x else ("系列", hue)
        order = self._order(data, cat, val, est, opts.get("order", "データの順"))
        pal = self.hue_palette(opts, hue, data) if hue else None
        width = float(opts.get("width", 0.8))
        if est == "count":
            kw = {"y": cat} if horizontal else {"x": cat}
            sns.countplot(data=data, hue=hue if hue != cat else None, order=order, palette=pal,
                          width=width, ax=ax, **kw)
            (ax.set_xlabel if horizontal else ax.set_ylabel)("件数")
        else:
            xx, yy = (val, cat) if horizontal else (cat, val)
            sns.barplot(data=data, x=xx, y=yy, hue=hue, order=order, palette=pal,
                        estimator=est, errorbar=ERRORBARS.get(opts.get("errorbar", "なし")),
                        width=width, capsize=0.2, ax=ax, err_kws={"linewidth": 1})
            if len(ys) > 1:
                (ax.set_xlabel if horizontal else ax.set_ylabel)(
                    "、".join(ys) if len(ys) <= 3 else "")
        if opts.get("labels"):
            fmt = opts.get("label_fmt") or "{:.3g}"
            try:
                fmt.format(1.0)
            except (ValueError, IndexError, KeyError):
                raise ValueError(f"値の書式「{fmt}」が読めません（例: {{:.1f}}）") from None
            for cont in ax.containers:
                if hasattr(cont, "datavalues"):
                    ax.bar_label(cont, labels=[fmt.format(v) for v in cont.datavalues],
                                 fontsize="small", padding=2)
        self.finish_axes(ax, opts)

    @staticmethod
    def _order(data, cat, val, est, how):
        if not cat or cat not in data.columns:
            return None
        s = data[cat]
        names = list(s.cat.categories) if hasattr(s, "cat") else list(dict.fromkeys(s.dropna()))
        if how == "名前の順":
            return sorted(names, key=str)
        if how in ("値の大きい順", "値の小さい順"):
            g = data.groupby(cat, observed=True)
            v = g.size() if est == "count" else g[val].agg(est)
            return list(v.sort_values(ascending=how == "値の小さい順").index)
        if hasattr(s, "cat"):
            return names
        return list(dict.fromkeys(s.dropna()))
