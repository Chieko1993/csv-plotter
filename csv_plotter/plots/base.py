"""グラフ種類の基底クラス。

新しいグラフを足すときは csv_plotter/plots/ にファイルを1つ作り、
PlotType を継承したクラスに @register を付けるだけ。
"""
from __future__ import annotations

from typing import Any, ClassVar, Sequence

import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from csv_plotter.options import Option

# 多くのグラフで共通に使うオプション
COMMON_OPTIONS: tuple[Option, ...] = (
    Option("title", "タイトル", "text", default="", group="体裁"),
    Option("palette", "配色", "choice", default="deep",
           choices=["deep", "muted", "pastel", "bright", "dark", "colorblind",
                    "tab10", "viridis", "Set2"], group="体裁"),
    Option("legend", "凡例を表示", "bool", default=True, group="体裁"),
    Option("grid", "グリッド線", "bool", default=True, group="体裁"),
)


class PlotType:
    """1種類のグラフ。

    - axes_level グラフ: draw(df, opts, ax) で既存の Axes に描く
    - figure_level グラフ (pairplot など): draw_figure(df, opts) で Figure を返す
    """

    key: ClassVar[str] = ""          # 内部ID（英数字）
    label: ClassVar[str] = ""        # メニュー表示名
    order: ClassVar[int] = 100       # 並び順
    figure_level: ClassVar[bool] = False
    options: ClassVar[Sequence[Option]] = ()
    use_common_options: ClassVar[bool] = True

    @classmethod
    def all_options(cls) -> list[Option]:
        opts = list(cls.options)
        if cls.use_common_options:
            opts += list(COMMON_OPTIONS)
        return opts

    def draw(self, df: pd.DataFrame, opts: dict[str, Any], ax: Axes) -> None:
        raise NotImplementedError

    def draw_figure(self, df: pd.DataFrame, opts: dict[str, Any]) -> Figure:
        raise NotImplementedError

    # 共通の後処理
    @staticmethod
    def finish_axes(ax: Axes, opts: dict[str, Any]) -> None:
        if opts.get("title"):
            ax.set_title(opts["title"])
        ax.grid(bool(opts.get("grid", True)), alpha=0.3)
        leg = ax.get_legend()
        if leg is not None and not opts.get("legend", True):
            leg.remove()
