"""点の密度を見る部品: 散布図に重ねる 2次元 KDE の等高線と、hexbin（六角形の密度）。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType

GROUP = "密度 (等高線)"
KDE_MODES = ["なし", "線", "塗りつぶし"]

KDE_OPTIONS: tuple[Option, ...] = (
    Option("kde2d", "密度の等高線 (kdeplot)", "choice", default="なし", choices=KDE_MODES,
           group=GROUP, help="点がどこに集まっているかを等高線で表示します。"
                             "線の詰まっている所ほど点が多い所です"),
    Option("kde_levels", "等高線の本数", "int", default=8, minimum=2, maximum=30, group=GROUP,
           show_if=("kde2d", ("線", "塗りつぶし"))),
    Option("kde_thresh", "薄い所を描かない割合 (0〜0.5)", "float", default=0.05, minimum=0.0,
           maximum=0.5, step=0.01, group=GROUP, show_if=("kde2d", ("線", "塗りつぶし")),
           help="大きくすると、点の少ない外側の線を省きます"),
    Option("kde_bw", "なめらかさ (1=標準、大きいほどなめらか)", "float", default=1.0,
           minimum=0.1, maximum=5.0, step=0.1, group=GROUP,
           show_if=("kde2d", ("線", "塗りつぶし"))),
    Option("kde_by_hue", "色分けの条件ごとに等高線を引く", "bool", default=True, group=GROUP,
           show_if=("kde2d", ("線", "塗りつぶし"))),
    Option("kde_points", "点も描く", "bool", default=True, group=GROUP,
           show_if=("kde2d", ("線", "塗りつぶし")),
           help="オフにすると等高線だけになります"),
    Option("kde_max", "等高線の計算に使う最大点数", "int", default=5000, minimum=200,
           maximum=200000, step=1000, group=GROUP, show_if=("kde2d", ("線", "塗りつぶし")),
           help="点が多いとき、ここまでランダムに選んで計算します（5000 点で約1秒）。"
                "形はほとんど変わりません"),
)


def kde_on(opts) -> bool:
    return (opts.get("kde2d") or "なし") != "なし"


def draw_kde(plot: PlotType, ax, df: pd.DataFrame, x: str, y: str, opts, hue=None,
             palette=None) -> None:
    """散布図の上に 2次元 KDE の等高線を重ねる。"""
    for c in (x, y):
        if not pd.api.types.is_numeric_dtype(df[c]) or pd.api.types.is_bool_dtype(df[c]):
            raise ValueError(f"密度の等高線は数値の列で引けます（「{c}」は数値ではありません）")
    data = df[[c for c in dict.fromkeys((x, y, hue)) if c]].dropna(subset=[x, y])
    if len(data) < 3:
        plot.notes.append("点が少ないので密度の等高線は引きませんでした")
        return
    n = int(opts.get("kde_max") or 5000)
    if len(data) > n:
        data = data.sample(n, random_state=0)
        plot.notes.append(f"密度の等高線は {n:,} 点を選んで計算しました")
    by_hue = hue if (hue and opts.get("kde_by_hue", True)
                     and isinstance(data[hue].dtype, pd.CategoricalDtype)) else None
    fill = opts.get("kde2d") == "塗りつぶし"
    kw = dict(levels=int(opts.get("kde_levels") or 8),
              thresh=float(opts.get("kde_thresh") if opts.get("kde_thresh") is not None else 0.05),
              bw_adjust=float(opts.get("kde_bw") or 1.0), fill=fill, ax=ax,
              warn_singular=False)
    if fill:
        kw["alpha"] = 0.45
    else:
        kw["linewidths"] = 1.0
    if by_hue:
        # 点を描かないときは凡例も等高線の側で出す
        sns.kdeplot(data=data, x=x, y=y, hue=by_hue, palette=palette,
                    legend=not opts.get("kde_points", True),
                    common_norm=False, **kw)
    else:
        if fill:
            kw["cmap"] = "Blues"
        else:
            kw["color"] = "0.15"
        sns.kdeplot(data=data, x=x, y=y, **kw)


@register
class HexbinPlot(PlotType):
    key = "hexbin"
    label = "密度 (hexbin)"
    order = 12
    options = (
        Option("x", "X軸", "column", numeric_only=True),
        Option("y", "Y軸", "column", numeric_only=True),
        Option("gridsize", "六角形の細かさ (横に並ぶ数)", "int", default=50, minimum=5,
               maximum=400, help="大きいほど細かいマス目になります"),
        Option("bins", "色の付け方", "choice", default="点の数",
               choices=["点の数", "点の数 (対数)"],
               help="一部だけ極端に多いときは「対数」にすると、少ない所の違いも見えます"),
        Option("mincnt", "この数より少ないマスは描かない", "int", default=1, minimum=0,
               maximum=100000),
        Option("C", "色にする値の列 (空=点の数)", "column", optional=True, numeric_only=True,
               group="値で色を付ける",
               help="選ぶと、マスごとにこの列の値をまとめて色にします（例: 温度の平均）"),
        Option("reduce", "まとめ方", "choice", default="mean",
               choices=["mean", "median", "max", "min", "sum", "std"], group="値で色を付ける"),
        Option("cmap", "カラーマップ", "choice", default="viridis",
               choices=["viridis", "plasma", "turbo", "cividis", "magma", "Blues", "Greys",
                        "YlOrRd", "coolwarm"], group="体裁"),
        Option("colorbar", "カラーバーを表示", "bool", default=True, group="体裁"),
    )

    def draw(self, df, opts, ax):
        self.require(opts, "x", "y")
        x, y, c = opts["x"], opts["y"], opts.get("C")
        cols = [k for k in dict.fromkeys((x, y, c)) if k]
        for k in cols:
            if not pd.api.types.is_numeric_dtype(df[k]) or pd.api.types.is_bool_dtype(df[k]):
                raise ValueError(f"hexbin は数値の列で描けます（「{k}」は数値ではありません）")
        d = df[cols].dropna()
        if d.empty:
            raise ValueError("描ける点がありません（X・Y が空です）")
        kw = dict(gridsize=int(opts.get("gridsize") or 50), cmap=opts.get("cmap") or "viridis",
                  mincnt=int(opts.get("mincnt") or 0) or None, linewidths=0.2,
                  edgecolors="face")
        if c:
            kw["C"] = d[c].to_numpy(float)
            kw["reduce_C_function"] = getattr(np, {"mean": "mean", "median": "median",
                                                   "max": "max", "min": "min", "sum": "sum",
                                                   "std": "std"}[opts.get("reduce") or "mean"])
            label = f"{c} の {opts.get('reduce') or 'mean'}"
        else:
            if opts.get("bins") == "点の数 (対数)":
                kw["bins"] = "log"
            label = "点の数" + (" (対数)" if kw.get("bins") == "log" else "")
        hb = ax.hexbin(d[x].to_numpy(float), d[y].to_numpy(float), rasterized=True, **kw)
        if opts.get("colorbar", True):
            cb = ax.figure.colorbar(hb, ax=ax)
            cb.set_label(label)
        ax.set_xlabel(x)
        ax.set_ylabel(y)
        o = dict(opts)
        o["legend"] = False
        o.setdefault("grid", False)
        self.finish_axes(ax, o)
