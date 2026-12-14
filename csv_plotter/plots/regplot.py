"""回帰プロット（seaborn regplot）。散布図＋回帰直線（多項式も）＋信頼帯、式と R² を表示。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType

CIS = {"95%": 95, "68% (≒1σ)": 68, "99%": 99, "なし": None}


def poly_fit(x: np.ndarray, y: np.ndarray, order: int) -> tuple[np.ndarray, float]:
    """多項式の係数（高次から）と R² を返す。"""
    coef = np.polyfit(x, y, order)
    pred = np.polyval(coef, x)
    ss_res = float(((y - pred) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    return coef, (1 - ss_res / ss_tot) if ss_tot else float("nan")


def equation(coef: np.ndarray) -> str:
    n = len(coef) - 1
    parts = []
    for i, c in enumerate(coef):
        p = n - i
        term = f"{abs(c):.4g}" + ("" if p == 0 else "x" if p == 1 else f"x^{p}")
        parts.append(("-" if c < 0 else "+") + " " + term)
    s = " ".join(parts)
    return "y = " + (s[2:] if s.startswith("+ ") else "-" + s[2:])


@register
class RegPlot(PlotType):
    key = "regplot"
    label = "回帰プロット (regplot)"
    downsample = "random"
    default_max_points = 20_000   # 信頼帯はブートストラップで計算するので控えめに
    order = 15
    options = (
        Option("x", "X軸の列", "column", numeric_only=True),
        Option("y", "Y軸の列", "column", numeric_only=True),
        Option("hue", "色で分ける列 (条件ごとに直線を引く)", "column", optional=True,
               group="重ね描き (条件)"),
        Option("order", "次数 (order。1=直線, 2=2次曲線…)", "int", default=1, minimum=1,
               maximum=6),
        Option("ci", "信頼帯 (ci)", "choice", default="95%", choices=list(CIS)),
        Option("n_boot", "信頼帯の計算回数 (n_boot)", "int", default=200, minimum=50,
               maximum=5000, step=50, help="多いほど帯がなめらかですが遅くなります"),
        Option("truncate", "直線をデータの範囲だけに (truncate)", "bool", default=True),
        Option("show_eq", "式と R² を表示", "bool", default=True),
        Option("scatter", "点も描く (scatter)", "bool", default=True, group="体裁"),
        Option("size", "点の大きさ", "float", default=15.0, minimum=0.5, maximum=500, step=1,
               group="体裁"),
        Option("alpha", "点の透明度", "float", default=0.6, minimum=0.05, maximum=1.0,
               step=0.05, group="体裁"),
        Option("linewidth", "線の太さ", "float", default=2.0, minimum=0.2, maximum=10, step=0.5,
               group="体裁"),
    )

    def draw(self, df, opts, ax):
        x, y, hue = opts.get("x"), opts.get("y"), opts.get("hue")
        if not x or not y:
            raise ValueError("X軸と Y軸の列を選んでください")
        for c in (x, y):
            if not pd.api.types.is_numeric_dtype(df[c]):
                raise ValueError(f"「{c}」は数値の列ではありません（to_numeric で数値にしてください）")
        self.group_count_check(df, hue, "色分け", 12)
        df = self.as_category(df, hue, 1000)
        order = int(opts.get("order", 1) or 1)
        groups = [(None, df)] if not hue else [
            (k, g) for k, g in df.groupby(hue, observed=True, sort=True)]
        colors = self.hue_palette(opts, hue, df) if hue else None
        if colors is None or isinstance(colors, str):
            colors = sns.color_palette(opts.get("palette"), max(1, len(groups)))
        elif isinstance(colors, dict):
            colors = [colors.get(k) for k, _ in groups]
        lines = []
        for (name, g), color in zip(groups, colors):
            g = g[[x, y]].dropna()
            if len(g) <= order:
                self.notes.append(f"{name if name is not None else ''} は点が少ないので直線を引けません")
                continue
            sns.regplot(data=g, x=x, y=y, ax=ax, order=order, ci=CIS.get(opts.get("ci", "95%")),
                        n_boot=int(opts.get("n_boot", 200) or 200), seed=0,
                        truncate=bool(opts.get("truncate", True)),
                        scatter=bool(opts.get("scatter", True)), color=color,
                        label=None if name is None else str(name),
                        scatter_kws={"s": float(opts.get("size", 15.0)),
                                     "alpha": float(opts.get("alpha", 0.6)),
                                     "edgecolors": "none", "rasterized": len(g) > 5000},
                        line_kws={"linewidth": float(opts.get("linewidth", 2.0))})
            coef, r2 = poly_fit(g[x].to_numpy(float), g[y].to_numpy(float), order)
            head = "" if name is None else f"{name}: "
            lines.append((f"{head}{equation(coef)}   R² = {r2:.4f}", color))
        if opts.get("show_eq", True) and lines:
            for i, (text, color) in enumerate(lines):
                ax.text(0.02, 0.98 - i * 0.06, text, transform=ax.transAxes, va="top",
                        fontsize="small", color=color,
                        bbox={"boxstyle": "round", "fc": "white", "ec": "0.8", "alpha": 0.8})
        if hue:
            ax.legend(title=hue)
        self.finish_axes(ax, opts)
