"""箱ひげ図。"""
from __future__ import annotations

import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType


@register
class BoxPlot(PlotType):
    key = "box"
    label = "箱ひげ図"
    order = 30
    options = (
        Option("ys", "値の列 (複数選ぶと横に並べる)", "columns", default="first", numeric_only=True),
        Option("x", "グループ分けする列", "column", optional=True,
               help="例: 条件の列を選ぶと条件ごとに箱が並びます"),
        Option("hue", "色で分ける列", "column", optional=True, group="重ね描き (条件)"),
        Option("points", "データ点も重ねる", "bool", default=False, group="重ね描き (条件)"),
        Option("horizontal", "横向き", "bool", default=False, group="体裁"),
        Option("width", "箱の幅 (1.0=隣の箱とくっつく)", "float", default=0.8, minimum=0.1,
               maximum=1.0, step=0.05, group="体裁",
               help="色で分けても、1つのグループに色が1つだけなら幅は割られません"),
    )

    def draw(self, df, opts, ax):
        ys = opts.get("ys") or []
        if not ys:
            raise ValueError("値の列を1つ以上チェックしてください")
        x, hue = opts.get("x"), opts.get("hue")
        if len(ys) > 1 and not x and not hue:
            self._draw_columns_fast(df, ys, opts, ax)
            self.finish_axes(ax, opts)
            return
        self.group_count_check(df, x, "グループ分け")
        self.group_count_check(df, hue, "色分け", 30)
        df = self.as_category(self.as_category(df, x, 1000), hue, 1000)
        if len(ys) == 1:
            data, cat, val = df, x, ys[0]
        else:
            data, val = self.melt(df, ys, [x, hue]), "値"
            if x:   # グループ列 × 複数の値列 → 色で値列を分ける
                cat, hue = x, (hue or "系列")
                if hue != "系列":
                    raise ValueError("値を複数選んだ時は『グループ』と『色』の両方は使えません")
            else:
                cat = "系列"
        if cat is None:
            xx, yy = (val, None) if opts.get("horizontal") else (None, val)
        else:
            xx, yy = (val, cat) if opts.get("horizontal") else (cat, val)
        pal = self.hue_palette(opts, hue, data)
        dodge = self.needs_dodge(data, cat, hue)
        sns.boxplot(data=data, x=xx, y=yy, hue=hue, palette=pal,
                    width=opts.get("width", 0.8), ax=ax, dodge=dodge,
                    showfliers=not opts.get("points"))
        if opts.get("points"):
            sns.stripplot(data=data, x=xx, y=yy, hue=hue, dodge=dodge,
                          palette=pal, color=None if hue else "0.25",
                          size=3, alpha=0.6, ax=ax, legend=False)
        if len(ys) > 1:
            (ax.set_xlabel if opts.get("horizontal") else ax.set_ylabel)(
                "、".join(ys) if len(ys) <= 3 else "")
            if not x:
                (ax.set_ylabel if opts.get("horizontal") else ax.set_xlabel)("")
        self.finish_axes(ax, opts)

    @staticmethod
    def needs_dodge(data, cat, hue) -> bool:
        """色分けで箱を横にずらして並べる必要があるか。

        グループ（日付など）ごとに色が1つしかないとき（例: グループと同じ意味の列で色分け）
        に並べると、箱の幅が色の数で割られて細くなり、位置もずれる。そのときは並べない。
        """
        if not hue:
            return False
        if not cat:
            return True
        if cat == hue:
            return False
        counts = data[[cat, hue]].dropna().drop_duplicates().groupby(cat, observed=True).size()
        return bool((counts > 1).any())

    @staticmethod
    def _draw_columns_fast(df, ys, opts, ax):
        """列ごとの箱ひげを matplotlib で直接描く（100万行×多数列でも速い）。"""
        data = [df[c].dropna().to_numpy() for c in ys]
        horizontal = bool(opts.get("horizontal"))
        bp = ax.boxplot(data, tick_labels=ys, orientation="horizontal" if horizontal
                        else "vertical", widths=opts.get("width", 0.8),
                        patch_artist=True, showfliers=not opts.get("points"),
                        medianprops={"color": "0.15"})
        for patch, color in zip(bp["boxes"], sns.color_palette(opts.get("palette"), len(ys))):
            patch.set_facecolor(color)
        if opts.get("points"):
            import numpy as np
            rng = np.random.default_rng(0)
            for i, arr in enumerate(data, start=1):
                if len(arr) > 2000:
                    arr = rng.choice(arr, 2000, replace=False)
                jitter = rng.uniform(-0.15, 0.15, len(arr)) + i
                xy = (arr, jitter) if horizontal else (jitter, arr)
                ax.scatter(*xy, s=4, color="0.25", alpha=0.5, rasterized=True)
        (ax.set_xlabel if horizontal else ax.set_ylabel)("、".join(ys) if len(ys) <= 3 else "")
