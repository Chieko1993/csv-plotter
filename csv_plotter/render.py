"""グラフ描画と保存（GUI 非依存なのでテストしやすい）。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from matplotlib.figure import Figure

from csv_plotter.plots.base import PlotType

SAVE_FORMATS = {".png": "png", ".pdf": "pdf"}


def render(plot_cls: type[PlotType], df: pd.DataFrame, opts: dict[str, Any],
           figure: Figure | None = None) -> Figure:
    """グラフを描いた Figure を返す。

    axes-level グラフは渡された figure を再利用し、figure-level グラフ
    (pairplot 等) は seaborn が作った新しい Figure を返す。
    """
    plot = plot_cls()
    if plot_cls.figure_level:
        return plot.draw_figure(df, opts)
    fig = figure if figure is not None else Figure(figsize=(7, 5))
    fig.clear()
    ax = fig.add_subplot(111)
    plot.draw(df, opts, ax)
    fig.tight_layout()
    return fig


def save_figure(fig: Figure, path: str | Path, dpi: int = 200) -> Path:
    path = Path(path)
    fmt = SAVE_FORMATS.get(path.suffix.lower())
    if fmt is None:
        raise ValueError("保存できるのは .png と .pdf だけです")
    fig.savefig(path, format=fmt, dpi=dpi, bbox_inches="tight")
    return path
