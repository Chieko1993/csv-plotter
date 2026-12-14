"""連続値（数値・時刻）で点の色を連続的に変える散布図の部品。散布図と複数グラフで使う。"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from csv_plotter.options import Option

CMAPS = ["viridis", "plasma", "turbo", "cividis", "magma", "coolwarm", "RdYlBu_r",
         "Spectral_r", "Blues", "Reds"]
GROUP = "色を連続値で (カラーマップ)"

OPTIONS: tuple[Option, ...] = (
    Option("cmap_col", "色を連続的に変える列 (時刻・数値)", "column", optional=True,
           numeric_only=True, datetime_ok=True, group=GROUP,
           help="例: 時刻の列を選ぶと、古い点ほど紫・新しい点ほど黄色になり、"
                "時間とともにどこへ移っていくかが見えます。選ぶと「色で分ける列」より優先"),
    Option("cmap", "カラーマップ", "choice", default="viridis", choices=CMAPS, group=GROUP),
    Option("cmin", "色の範囲の最小 (空=自動)", "text", default="", group=GROUP,
           help="時刻の列なら 2026-12-01 09:00 のように"),
    Option("cmax", "色の範囲の最大 (空=自動)", "text", default="", group=GROUP),
    Option("colorbar", "カラーバーを表示", "bool", default=True, group=GROUP),
    Option("path", "時刻（色の列）の順に点を細い線でつなぐ", "bool", default=False, group=GROUP),
    Option("endpoints", "始点 ▶ と終点 ■ に印を付ける", "bool", default=False, group=GROUP),
)


def _limit(text: Any, is_date: bool, label: str):
    t = str(text or "").strip()
    if not t:
        return None
    if is_date:
        import matplotlib.dates as mdates
        try:
            return float(mdates.date2num(pd.Timestamp(t.replace("/", "-"))))
        except (ValueError, TypeError):
            raise ValueError(f"{label}「{t}」を日時として読めません（例: 2026-12-01 09:00）") from None
    try:
        return float(t)
    except ValueError:
        raise ValueError(f"{label}は数値で入れてください（いまは「{t}」）") from None


def values(s: pd.Series) -> tuple[np.ndarray, bool]:
    """色に使う値（日時は matplotlib の日付の数）と、日時かどうか。"""
    if pd.api.types.is_datetime64_any_dtype(s):
        import matplotlib.dates as mdates
        return np.asarray(mdates.date2num(s.dt.tz_localize(None) if s.dt.tz else s)), True
    if pd.api.types.is_bool_dtype(s):
        return s.astype(float).to_numpy(), False
    if not pd.api.types.is_numeric_dtype(s):
        raise ValueError(f"「{s.name}」は数値・時刻の列ではないので、連続的な色にできません"
                         "（「色で分ける列」なら使えます）")
    return s.to_numpy(dtype=float), False


def draw(ax, df: pd.DataFrame, x: str, y: str, c: str, opts: dict[str, Any], *,
         size: float = 30, alpha: float = 0.8, marker: str = "o", label: str | None = None,
         colorbar: bool | None = None, limits: tuple[float | None, float | None] | None = None):
    """色の列 c の値で色を付けて点を描く。描いた PathCollection を返す。"""
    import matplotlib.dates as mdates
    sub = df[list(dict.fromkeys([x, y, c]))].dropna()   # X と色の列が同じでもよい
    if sub.empty:
        raise ValueError("色の列に値のある点がありません")
    cv, is_date = values(sub[c])
    vmin = _limit(opts.get("cmin"), is_date, "色の範囲の最小")
    vmax = _limit(opts.get("cmax"), is_date, "色の範囲の最大")
    if limits is not None:     # 複数のレイヤーで色の範囲をそろえるとき
        vmin = limits[0] if vmin is None else vmin
        vmax = limits[1] if vmax is None else vmax
    if vmin is not None and vmax is not None and vmin >= vmax:
        raise ValueError("色の範囲は 最小 < 最大 にしてください")
    order = np.argsort(cv, kind="stable")
    xs, ys, cv = sub[x].to_numpy()[order], sub[y].to_numpy()[order], cv[order]
    if opts.get("path"):
        ax.plot(xs, ys, color="0.45", linewidth=0.6, alpha=0.5, zorder=1)
    sc = ax.scatter(xs, ys, c=cv, cmap=opts.get("cmap") or "viridis", vmin=vmin, vmax=vmax,
                    s=size, alpha=alpha, marker=marker, edgecolors="none", label=label,
                    rasterized=len(sub) > 5000, zorder=2)
    if opts.get("endpoints") and len(xs):
        pre = f"{label} " if label else ""
        ax.scatter([xs[0]], [ys[0]], marker=">", s=max(size * 3, 60), facecolor="white",
                   edgecolor="black", linewidth=1.2, zorder=3, label=f"{pre}始点")
        ax.scatter([xs[-1]], [ys[-1]], marker="s", s=max(size * 3, 60), facecolor="black",
                   edgecolor="white", linewidth=1.0, zorder=3, label=f"{pre}終点")
    show_bar = opts.get("colorbar", True) if colorbar is None else colorbar
    if show_bar:
        cb = ax.figure.colorbar(sc, ax=ax, pad=0.02, fraction=0.05)
        cb.set_label(str(c))
        if is_date:
            loc = mdates.AutoDateLocator()
            cb.ax.yaxis.set_major_locator(loc)
            cb.ax.yaxis.set_major_formatter(mdates.ConciseDateFormatter(loc))
    return sc
