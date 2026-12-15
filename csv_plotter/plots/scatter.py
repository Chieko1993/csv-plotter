"""散布図。"""
from __future__ import annotations

import pandas as pd
import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots import colormap, density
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
        Option("jitter", "点を少しずらす (0=しない)", "float", default=0.0, minimum=0.0,
               maximum=0.5, step=0.05, group="体裁",
               help="1〜5 の段階評価どうしなど、点がぴったり重なるときに。"
                    "目盛り1つ分に対する割合（0.15 くらいがおすすめ）。値そのものは変わりません"),
        *colormap.OPTIONS,
        *density.KDE_OPTIONS,
    )

    def draw(self, df, opts, ax):
        self.require(opts, "x", "y")
        x, y, hue, style = opts["x"], opts["y"], opts.get("hue"), opts.get("style")
        if x == y:
            self.notes.append("X と Y に同じ列が選ばれています")
        df = self.text_axis(self.text_axis(df, x, "X軸"), y, "Y軸")
        cmc = opts.get("cmap_col")
        if not cmc and hue and pd.api.types.is_datetime64_any_dtype(df[hue]):
            # 日時で色分けすると、時刻の数だけ凡例が並んで固まる（4,000 個で落ちた）。
            # 色を連続的に変える（カラーマップ）に切り替える
            cmc = hue
            opts = {**opts, "cmap_col": hue, "hue": None}
            self.alert(f"「{hue}」は日時の列なので、色分け（色で分ける列）ではなく"
                       "「色を連続的に変える列」（カラーマップ）に切り替えて描きました。\n"
                       f"日時のまま色分けすると、時刻の数（{df[hue].nunique():,} 個）だけ凡例が並び、"
                       "描画が止まったりアプリが落ちたりするためです。\n"
                       "時刻ごとに区切って色分けしたいときは、ノードで「午前/午後」などの列を作ってください。")
        if not cmc:
            self.group_check(df, hue, "色分け")
            self.group_check(df, style, "マーカー形の分け方", 12)
        if cmc:
            return self._draw_colormap(df, opts, ax, x, y, cmc)
        df = self.as_category(self.as_category(df, hue), style)
        pal = self.hue_palette(opts, hue, df)
        plot_df = df
        j = float(opts.get("jitter") or 0)
        if j > 0:
            import numpy as np
            rng = np.random.default_rng(0)
            plot_df = df.copy()
            for c in dict.fromkeys((x, y)):
                if pd.api.types.is_numeric_dtype(df[c]):
                    vals = np.sort(df[c].dropna().unique())
                    step = float(np.min(np.diff(vals))) if len(vals) > 1 else 1.0
                    plot_df[c] = df[c] + rng.uniform(-j, j, len(df)) * step
        kde = density.kde_on(opts)
        if not kde or opts.get("kde_points", True):
            sns.scatterplot(data=plot_df, x=x, y=y, hue=hue, style=style,
                            s=opts.get("size", 30), alpha=opts.get("alpha", 0.8),
                            palette=pal, ax=ax,
                            rasterized=len(df) > 5000)  # PDF を軽くする
        if kde:
            density.draw_kde(self, ax, df, x, y, opts, hue=hue, palette=pal)
            ax.set_xlabel(x)
            ax.set_ylabel(y)
        if opts.get("reg") and any(pd.api.types.is_datetime64_any_dtype(df[c]) for c in (x, y)):
            raise ValueError("回帰直線は日時の軸では引けません（回帰直線のチェックを外してください）")
        if opts.get("reg"):
            if hue and isinstance(df[hue].dtype, pd.CategoricalDtype):
                # 点と同じ順番・同じ色で、条件ごとの線を引く
                for color, cat in zip(pal, df[hue].cat.categories):
                    sub = df[df[hue] == cat]
                    if len(sub) >= 2:
                        sns.regplot(data=sub, x=x, y=y, scatter=False, ci=None,
                                    color=color, ax=ax, line_kws={"lw": 1.5})
            else:
                if hue:
                    self.notes.append("色分けの列が連続値なので、回帰直線は全体で1本にしました")
                sns.regplot(data=df, x=x, y=y, scatter=False, ci=None, ax=ax,
                            color="0.2", line_kws={"lw": 1.5})
        self.date_axis(ax, df, x, y, opts=opts)
        self.finish_axes(ax, opts)

    def _draw_colormap(self, df, opts, ax, x, y, c):
        """時刻・数値の列で色を連続的に変える（時間とともにどこへ移るかを見る用）。"""
        df = self.text_axis(df, c, "色の列")
        if opts.get("hue") and opts.get("hue") != c:
            self.notes.append("「色を連続的に変える列」を使ったので、「色で分ける列」は使っていません")
        if opts.get("style"):
            self.notes.append("カラーマップのときは「マーカー形で分ける列」は使えません")
        if opts.get("reg"):
            if any(pd.api.types.is_datetime64_any_dtype(df[k]) for k in (x, y)):
                raise ValueError("回帰直線は日時の軸では引けません（回帰直線のチェックを外してください）")
        kde = density.kde_on(opts)
        if not kde or opts.get("kde_points", True):
            colormap.draw(ax, df, x, y, c, opts, size=float(opts.get("size", 30)),
                          alpha=float(opts.get("alpha", 0.8)))
        if kde:
            density.draw_kde(self, ax, df, x, y, opts)
        if opts.get("reg"):
            sns.regplot(data=df, x=x, y=y, scatter=False, ci=None, ax=ax, color="0.2",
                        line_kws={"lw": 1.5})
        ax.set_xlabel(x)
        ax.set_ylabel(y)
        self.date_axis(ax, df, x, y, opts=opts)
        o = dict(opts)
        if not opts.get("endpoints"):
            o["legend"] = False        # 色はカラーバーで分かるので凡例はなし
        elif opts.get("legend", True):
            ax.legend(loc="best")
        self.finish_axes(ax, o)
