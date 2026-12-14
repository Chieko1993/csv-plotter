"""グラフ種類の基底クラス。

新しいグラフを足すときは csv_plotter/plots/ にファイルを1つ作り、
PlotType を継承したクラスに @register を付けるだけ。
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, ClassVar, Sequence

import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from csv_plotter.options import Option

PALETTES = ["deep", "muted", "pastel", "bright", "dark", "colorblind",
            "tab10", "Set1", "Set2", "viridis", "plasma", "coolwarm"]

# 多くのグラフで共通に使うオプション
LOOK_OPTIONS: tuple[Option, ...] = (
    Option("title", "タイトル", "text", default="", group="体裁"),
    Option("palette", "配色", "choice", default="deep", choices=PALETTES, group="体裁"),
    Option("legend", "凡例を表示", "bool", default=True, group="体裁"),
    Option("legend_loc", "凡例の位置", "choice", default="best",
           choices=["best", "upper right", "upper left", "lower right",
                    "lower left", "outside"], group="体裁"),
    Option("grid", "グリッド線", "bool", default=True, group="体裁"),
    Option("label_fontsize", "軸名の文字サイズ (0=自動)", "float", default=0.0,
           minimum=0, maximum=40, step=1, group="体裁"),
    Option("tick_fontsize", "目盛りの文字サイズ (0=自動)", "float", default=0.0,
           minimum=0, maximum=40, step=1, group="体裁"),
    Option("xlabel_rotation", "X軸名の角度", "float", default=0.0,
           minimum=-90, maximum=90, step=15, group="体裁"),
    Option("ylabel_rotation", "Y軸名の角度 (90=縦書き, 0=横書き)", "float", default=90.0,
           minimum=-90, maximum=90, step=15, group="体裁",
           help="pairplot で左の軸名が重なるときは 0 (横書き) や 45 にすると読みやすくなります"),
    Option("xtick_rotation", "X目盛りの角度", "float", default=0.0,
           minimum=-90, maximum=90, step=15, group="体裁",
           help="数字が横に重なるときは 45 や 90 に"),
    Option("ytick_rotation", "Y目盛りの角度", "float", default=0.0,
           minimum=-90, maximum=90, step=15, group="体裁"),
)


def apply_fonts(fig, opts: dict[str, Any]) -> bool:
    """全部の軸の「軸名」「目盛り」の文字サイズと角度をそろえて変える。変えたら True。"""
    lab = float(opts.get("label_fontsize") or 0)
    tick = float(opts.get("tick_fontsize") or 0)
    xl = float(opts.get("xlabel_rotation", 0) or 0)
    yl = float(opts.get("ylabel_rotation", 90) if opts.get("ylabel_rotation") is not None else 90)
    xt = float(opts.get("xtick_rotation", 0) or 0)
    yt = float(opts.get("ytick_rotation", 0) or 0)
    if not lab and not tick and not xl and yl == 90 and not xt and not yt:
        return False
    for ax in fig.axes:
        if lab:
            ax.xaxis.label.set_fontsize(lab)
            ax.yaxis.label.set_fontsize(lab)
        if tick:
            ax.tick_params(axis="both", labelsize=tick)
        if xl:
            ax.xaxis.label.set_rotation(xl)
        if yl != 90:
            # 横書きに近いときは右寄せにして目盛りの数字とぶつからないようにする
            ax.yaxis.label.set_rotation(yl)
            ax.yaxis.label.set_horizontalalignment("right" if abs(yl) < 60 else "center")
            ax.yaxis.label.set_verticalalignment("center")
        if xt:
            ax.tick_params(axis="x", labelrotation=xt)
            for t in ax.get_xticklabels():
                t.set_horizontalalignment("right" if 0 < xt < 90 else
                                          "left" if -90 < xt < 0 else "center")
        if yt:
            ax.tick_params(axis="y", labelrotation=yt)
    return True
AXIS_OPTIONS: tuple[Option, ...] = (
    Option("xlabel", "X軸ラベル (空=列名)", "text", default="", group="軸"),
    Option("ylabel", "Y軸ラベル (空=列名)", "text", default="", group="軸"),
    Option("logx", "X軸を対数に", "bool", default=False, group="軸"),
    Option("logy", "Y軸を対数に", "bool", default=False, group="軸"),
    Option("xmin", "X最小 (空=自動)", "text", default="", group="軸"),
    Option("xmax", "X最大 (空=自動)", "text", default="", group="軸"),
    Option("ymin", "Y最小 (空=自動)", "text", default="", group="軸"),
    Option("ymax", "Y最大 (空=自動)", "text", default="", group="軸"),
)
SPEED_OPTIONS: tuple[Option, ...] = (
    Option("max_points", "描画する最大点数 (0=全点)", "int", default=100_000,
           minimum=0, maximum=100_000_000, step=10_000, group="速度",
           help="データが多いときは間引いて描きます（統計値は変わりません）"),
)
SAVE_OPTIONS: tuple[Option, ...] = (
    Option("save_width", "保存時の幅 inch (0=画面のまま)", "float", default=0.0,
           minimum=0, maximum=50, step=0.5, group="保存"),
    Option("save_height", "保存時の高さ inch (0=画面のまま)", "float", default=0.0,
           minimum=0, maximum=50, step=0.5, group="保存"),
    Option("dpi", "PNG の解像度 (dpi)", "int", default=200, minimum=50,
           maximum=1200, step=50, group="保存"),
)


def _num(text: Any) -> float | None:
    try:
        return float(str(text).strip())
    except ValueError:
        return None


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
    #: 点が多いときの間引き方: "random"(散布図向き) / "stride"(時系列向き) / None
    downsample: ClassVar[str | None] = None
    default_max_points: ClassVar[int] = 100_000

    @classmethod
    def all_options(cls) -> list[Option]:
        opts = list(cls.options)
        if cls.downsample:
            opts += [replace(o, default=cls.default_max_points) if o.key == "max_points"
                     else o for o in SPEED_OPTIONS]
        if cls.use_common_options:
            opts += list(LOOK_OPTIONS)
            if not cls.figure_level:
                opts += list(AXIS_OPTIONS)
        opts += list(SAVE_OPTIONS)
        return opts

    def draw(self, df: pd.DataFrame, opts: dict[str, Any], ax: Axes) -> None:
        raise NotImplementedError

    def draw_figure(self, df: pd.DataFrame, opts: dict[str, Any]) -> Figure:
        raise NotImplementedError

    def thin(self, df: pd.DataFrame, opts: dict[str, Any]) -> pd.DataFrame:
        """描画用に間引く。max_points 以下ならそのまま返す。"""
        n = int(opts.get("max_points", 0) or 0)
        if not self.downsample or n <= 0 or len(df) <= n:
            return df
        if self.downsample == "stride":
            step = -(-len(df) // n)  # 切り上げ
            return df.iloc[::step]
        return df.sample(n=n, random_state=0).sort_index()

    # ---------- 部品 ----------
    @staticmethod
    def require(opts: dict[str, Any], *keys: str) -> None:
        missing = [k for k in keys if not opts.get(k)]
        if missing:
            raise ValueError("必要なオプションが未選択です: " + ", ".join(missing))

    @staticmethod
    def as_category(df: pd.DataFrame, col: str | None, max_levels: int = 30) -> pd.DataFrame:
        """数値の条件列 (例: 1,2,3) を色分け用のカテゴリとして扱う。"""
        if col and pd.api.types.is_numeric_dtype(df[col]) and df[col].nunique() <= max_levels:
            df = df.copy()
            df[col] = df[col].astype("string")
        return df

    @staticmethod
    def melt(df: pd.DataFrame, value_cols: list[str], id_cols: list[str],
             var_name: str = "系列", value_name: str = "値") -> pd.DataFrame:
        """複数列を1つのグラフに重ねるため縦長に変換する。"""
        ids = [c for c in dict.fromkeys(id_cols) if c and c not in value_cols]
        return df.melt(id_vars=ids, value_vars=value_cols,
                       var_name=var_name, value_name=value_name)

    @staticmethod
    def hue_palette(opts: dict[str, Any], hue: str | None):
        return opts.get("palette") if hue else None

    # 共通の後処理
    @staticmethod
    def date_axis(ax: Axes, df: pd.DataFrame, x: str | None, y: str | None = None) -> None:
        """日時の軸は「12-01 09:00」のような読みやすい目盛りにする。"""
        import matplotlib.dates as mdates
        for col, axis in ((x, ax.xaxis), (y, ax.yaxis)):
            if col and col in df.columns and pd.api.types.is_datetime64_any_dtype(df[col]):
                loc = mdates.AutoDateLocator()
                axis.set_major_locator(loc)
                axis.set_major_formatter(mdates.ConciseDateFormatter(loc))

    @staticmethod
    def finish_axes(ax: Axes, opts: dict[str, Any]) -> None:
        if opts.get("title"):
            ax.set_title(opts["title"])
        if opts.get("xlabel"):
            ax.set_xlabel(opts["xlabel"])
        if opts.get("ylabel"):
            ax.set_ylabel(opts["ylabel"])
        if opts.get("logx"):
            ax.set_xscale("log")
        if opts.get("logy"):
            ax.set_yscale("log")
        x0, x1 = _num(opts.get("xmin", "")), _num(opts.get("xmax", ""))
        if x0 is not None or x1 is not None:
            ax.set_xlim(left=x0, right=x1)
        y0, y1 = _num(opts.get("ymin", "")), _num(opts.get("ymax", ""))
        if y0 is not None or y1 is not None:
            ax.set_ylim(bottom=y0, top=y1)
        ax.grid(bool(opts.get("grid", True)), alpha=0.3)
        leg = ax.get_legend()
        if leg is None:
            return
        if not opts.get("legend", True):
            leg.remove()
            return
        import seaborn as sns

        loc = opts.get("legend_loc", "best")
        if loc == "outside":
            sns.move_legend(ax, "upper left", bbox_to_anchor=(1.02, 1), frameon=False)
        elif loc != "best":
            sns.move_legend(ax, loc)
