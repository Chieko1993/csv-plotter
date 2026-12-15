"""グラフ描画と保存（GUI 非依存なのでテストしやすい）。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from matplotlib.figure import Figure

from csv_plotter.plots.base import PlotType, apply_fonts

SAVE_FORMATS = {".png": "png", ".pdf": "pdf"}


def render(plot_cls: type[PlotType], df: pd.DataFrame, opts: dict[str, Any],
           figure: Figure | None = None) -> Figure:
    """グラフを描いた Figure を返す。

    axes-level グラフは渡された figure を再利用し、figure-level グラフ
    (pairplot 等) は seaborn が作った新しい Figure を返す。
    """
    plot = plot_cls()
    df = plot.thin(df, opts)
    if plot_cls.figure_level:
        fig = plot.draw_figure(df, opts)
        apply_fonts(fig, opts)  # 余白の詰め直しは各グラフ側で（凡例の位置を知っているため）
        fig._notes = list(plot.notes)
        fig._alerts = list(plot.alerts)
        return fig
    fig = figure if figure is not None else Figure(figsize=(7, 5))
    fig.clear()
    ax = fig.add_subplot(111)
    plot.draw(df, opts, ax)
    _limit_legends(fig, plot.notes, plot.alerts)
    apply_fonts(fig, opts)
    fig.tight_layout()
    fig._notes = list(plot.notes)
    fig._alerts = list(plot.alerts)
    return fig


def _limit_legends(fig: Figure, notes: list[str], alerts: list[str] | None = None) -> None:
    """凡例の項目が多すぎるときは凡例を消す（何千項目もあると描画が固まり、落ちることがある）。"""
    from csv_plotter.plots.base import MAX_LEGEND
    for ax in fig.axes:
        leg = ax.get_legend()
        if leg is not None and len(leg.get_texts()) > MAX_LEGEND:
            n = len(leg.get_texts())
            leg.remove()
            msg = (f"凡例が {n:,} 項目になったので、凡例は表示していません。\n"
                   "項目が多すぎる凡例は描画が止まったり、アプリが落ちたりする原因になるためです。\n"
                   "色分けの列に、種類の少ない列を選ぶと凡例が出ます。")
            notes.append(msg)
            if alerts is not None:
                alerts.append(msg)


def save_figure(fig: Figure, path: str | Path, dpi: int = 200,
                size: tuple[float, float] | None = None) -> Path:
    """PNG / PDF に保存する。size (inch) を指定するとその大きさで保存する。"""
    path = Path(path)
    fmt = SAVE_FORMATS.get(path.suffix.lower())
    if fmt is None:
        raise ValueError("保存できるのは .png と .pdf だけです")
    old = tuple(fig.get_size_inches())
    w, h = size or (0, 0)
    natural = getattr(fig, "_natural_size", None)
    if natural and not (w or h):
        # pairplot などは画面の大きさではなく、本来の大きさ（1マスの大きさ × 列数）で保存する
        w, h = natural
    if w or h:
        fig.set_size_inches(w or old[0], h or old[1])
    try:
        fig.savefig(path, format=fmt, dpi=dpi, bbox_inches="tight")
    finally:
        if w or h:
            fig.set_size_inches(*old)
    return path
