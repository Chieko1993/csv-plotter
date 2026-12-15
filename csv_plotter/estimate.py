"""グラフ描画にかかる時間とメモリの見積もり（描く前に表示する目安）。

基準の係数は 100万行×30列のデータで実測した値から決めている。
実際に描画するたびに「実測 / 見積もり」の比を settings の speed_factor に
なめらかに反映するので、使うほどその PC に合った見積もりになる。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from csv_plotter.plots.base import PlotType


@dataclass
class Estimate:
    points: int        # 描画する点（データ）の数
    seconds: float
    bytes: int

    def text(self) -> str:
        sec = ("1秒未満" if self.seconds < 1 else
               f"約 {self.seconds:.0f} 秒" if self.seconds < 90 else
               f"約 {self.seconds / 60:.0f} 分")
        mb = self.bytes / 2**20
        mem = f"約 {mb:.0f} MB" if mb < 1024 else f"約 {mb / 1024:.1f} GB"
        return f"見積もり: 時間 {sec} / メモリ {mem}（描画点数 {self.points:,}）"

    @property
    def heavy(self) -> bool:
        return self.seconds > 20 or self.bytes > 2 * 2**30


def _n_selected(opts: dict[str, Any], key: str, default: int = 1) -> int:
    v = opts.get(key)
    return max(1, len(v)) if isinstance(v, (list, tuple)) and v else default


def estimate(plot_cls: type[PlotType], df: pd.DataFrame, opts: dict[str, Any],
             speed_factor: float = 1.0) -> Estimate:
    rows = len(plot_cls().thin(df, opts))
    key = plot_cls.key
    hue = 1 if opts.get("hue") else 0
    # (1点あたりの秒数, 1点あたりのバイト数, 固定の秒数)
    if key == "scatter":
        pts = rows
        per_s, per_b, base = 4e-6 * (1 + 0.5 * hue + (1.0 if opts.get("reg") else 0)), 200, 0.2
        if (opts.get("kde2d") or "なし") != "なし":   # 等高線は計算に使う点の数で決まる
            nk = min(rows, int(opts.get("kde_max") or 5000))
            groups = 3 if hue and opts.get("kde_by_hue", True) else 1
            base += nk * 2.2e-4 * (1 + 0.3 * (groups - 1))
    elif key == "line":
        k = _n_selected(opts, "ys")
        pts = rows * k
        per_s, per_b, base = 4e-6, 120, 0.2
    elif key == "box":
        k = _n_selected(opts, "ys")
        pts = rows * k
        fast = k > 1 and not opts.get("x") and not hue
        per_s = 3e-8 if fast else 7e-7
        per_b = 16 if fast else 120
        base = 0.2
        if opts.get("points"):
            per_s *= 3
    elif key == "hist":
        k = _n_selected(opts, "cols")
        pts = rows * k
        per_s = 3e-7 * (1 + hue) * (3 if opts.get("kde") else 1)
        per_b, base = 100, 0.2
    elif key == "hexbin":
        pts = rows
        per_s, per_b, base = 2e-7, 40, 0.2
    elif key == "pairplot":
        from csv_plotter.plots.pairplot import pair_vars
        nv = len(pair_vars(df, opts))
        pts = rows * max(1, nv) ** 2
        per_s, per_b, base = 6e-6 * (1 + hue), 250, 0.5 + 0.03 * nv ** 2
    else:
        pts = rows
        per_s, per_b, base = 2e-6, 150, 0.3
    seconds = (base + pts * per_s) * speed_factor
    mem = 60 * 2**20 + pts * per_b
    return Estimate(int(pts), seconds, int(mem))


def update_speed_factor(old: float, est_seconds_raw: float, actual: float) -> float:
    """実測で係数を補正（極端な値に振れないよう、ゆっくり近づける）。"""
    if est_seconds_raw <= 0.3 or actual <= 0:
        return old
    ratio = min(10.0, max(0.1, actual / est_seconds_raw))
    return round(old * 0.7 + ratio * 0.3, 3)
