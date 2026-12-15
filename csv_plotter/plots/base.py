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
           minimum=0, maximum=40, step=1, group="細かい設定 (文字・角度)"),
    Option("tick_fontsize", "目盛りの文字サイズ (0=自動)", "float", default=0.0,
           minimum=0, maximum=40, step=1, group="細かい設定 (文字・角度)"),
    Option("xlabel_rotation", "X軸名の角度", "float", default=0.0,
           minimum=-90, maximum=90, step=15, group="細かい設定 (文字・角度)"),
    Option("ylabel_rotation", "Y軸名の角度 (90=縦書き, 0=横書き)", "float", default=90.0,
           minimum=-90, maximum=90, step=15, group="細かい設定 (文字・角度)",
           help="pairplot で左の軸名が重なるときは 0 (横書き) や 45 にすると読みやすくなります"),
    Option("xtick_rotation", "X目盛りの角度", "float", default=0.0,
           minimum=-90, maximum=90, step=15, group="細かい設定 (文字・角度)",
           help="数字が横に重なるときは 45 や 90 に"),
    Option("ytick_rotation", "Y目盛りの角度", "float", default=0.0,
           minimum=-90, maximum=90, step=15, group="細かい設定 (文字・角度)"),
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
#: 日時の軸の表示 → strftime の書式（None = 自動で決める / "concise" = matplotlib の短縮表示）
DATE_FORMATS: dict[str, str | None] = {
    "自動": None,
    "日付と時刻": "%Y/%m/%d %H:%M",
    "日付のみ": "%Y/%m/%d",
    "時刻のみ": "%H:%M",
    "短縮表示 (月・日・時を省略)": "concise",
}


def date_format_for(values: pd.Series, opts: dict[str, Any] | None) -> str:
    """日時の値と設定から、目盛りの書式（strftime / "concise"）を決める。"""
    opts = opts or {}
    custom = str(opts.get("date_format_custom") or "").strip()
    if custom:
        if "%" not in custom:
            raise ValueError(f"日時の書式「{custom}」に % が入っていません"
                             "（例: %Y/%m/%d %H:%M）")
        return custom
    choice = opts.get("date_format") or "自動"
    fmt = DATE_FORMATS.get(choice)
    v = pd.to_datetime(pd.Series(values).dropna())
    # 秒まで出すのは、秒の値があって、全体が10分以内のとき（それより長いと目盛りは分の区切りになり、
    # 「09:15:00」の :00 が並ぶだけで横に長くなる）
    span = (v.max() - v.min()) if len(v) else pd.Timedelta(0)
    has_sec = (bool(len(v)) and span <= pd.Timedelta(minutes=10)
               and bool(((v.dt.second != 0) | (v.dt.microsecond != 0)).any()))
    if fmt is None:   # 自動
        midnight = bool(len(v)) and bool((v == v.dt.normalize()).all())
        if midnight:
            return DATE_FORMATS["日付のみ"]
        fmt = DATE_FORMATS["日付と時刻"]
    if fmt != "concise" and has_sec and fmt.endswith("%H:%M"):
        fmt += ":%S"
    return fmt


def set_date_format(ax: Axes, which: str, values: pd.Series,
                    opts: dict[str, Any] | None) -> None:
    """日時の軸の目盛りを「2026/12/01 09:00」「09:00」などで表示する。"""
    import matplotlib.dates as mdates
    axis = ax.xaxis if which == "x" else ax.yaxis
    fmt = date_format_for(values, opts)
    loc = mdates.AutoDateLocator()
    has_time = any(k in fmt for k in ("%H", "%I", "%M", "%S", "%p"))
    v = pd.to_datetime(pd.Series(values).dropna())
    if fmt != "concise" and not has_time and len(v):
        # 日付だけの表示で1時間ごとの目盛りにすると、同じ日付が並ぶので1日単位にする
        days = (v.max() - v.min()) / pd.Timedelta(days=1)
        if v.min().normalize() == v.max().normalize():
            # 1日の中だけのデータ: 目盛りは真ん中に日付を1つだけ
            from matplotlib.ticker import FixedLocator
            loc = FixedLocator([mdates.date2num(v.min() + (v.max() - v.min()) / 2)])
        elif days <= 60:
            loc = mdates.DayLocator(interval=max(1, int(-(-days // 8))))
    has_date = any(k in fmt for k in ("%d", "%m", "%y", "%Y", "%b"))
    if fmt != "concise" and has_time and not has_date and len(v):
        # 時刻だけの表示で1日ごとの目盛りにすると「00:00」が並ぶので時間単位にする
        hours = (v.max() - v.min()) / pd.Timedelta(hours=1)
        if hours >= 3:
            step = next((h for h in (1, 2, 3, 4, 6, 12) if hours / h <= 10), 12)
            loc = mdates.HourLocator(byhour=range(0, 24, step))
    axis.set_major_locator(loc)
    if fmt == "concise":
        axis.set_major_formatter(mdates.ConciseDateFormatter(loc))
        axis._csv_date_fmt = None
        return
    axis.set_major_formatter(mdates.DateFormatter(fmt))
    axis._csv_date_fmt = fmt
    # 日付と時刻の両方を出すと横に長いので、X 軸は斜めにして重ならないようにする
    # （「X目盛りの角度」を指定したときはそちらが優先）
    long = has_time and any(k in fmt for k in ("%d", "%m", "%y", "%Y", "%b", "%S"))
    if which == "x" and long and not float((opts or {}).get("xtick_rotation", 0) or 0):
        ax.tick_params(axis="x", labelrotation=30)
        for t in ax.get_xticklabels():
            t.set_horizontalalignment("right")


AXIS_OPTIONS: tuple[Option, ...] = (
    Option("xlabel", "X軸ラベル (空=列名)", "text", default="", group="軸"),
    Option("ylabel", "Y軸ラベル (空=列名)", "text", default="", group="軸"),
    Option("logx", "X軸を対数に", "bool", default=False, group="軸"),
    Option("logy", "Y軸を対数に", "bool", default=False, group="軸"),
    Option("xmin", "X最小 (空=自動)", "text", default="", group="軸"),
    Option("xmax", "X最大 (空=自動)", "text", default="", group="軸"),
    Option("ymin", "Y最小 (空=自動)", "text", default="", group="軸"),
    Option("ymax", "Y最大 (空=自動)", "text", default="", group="軸"),
    Option("date_format", "日時の軸の表示", "choice", default="自動",
           choices=list(DATE_FORMATS), group="軸", show_if=("@datetime", ()),
           help="X軸（またはY軸）が日時の列のときの目盛りの書き方。"
                "自動 = 日付と時刻（時刻がすべて 0:00 なら日付だけ、2時間以内で秒があれば秒まで）"),
    Option("date_format_custom", "日時の書式を直接指定 (空=上の選択)", "text", default="",
           group="軸", show_if=("@datetime", ()), help="例: %Y/%m/%d → 2026/12/01、%m/%d %H:%M → 12/01 09:30、"
                            "%H:%M:%S → 09:30:15"),
    Option("xticks", "X: 目盛り（数値）の数 (0=自動)", "int", default=0, minimum=0, maximum=100,
           group="目盛り・グリッド線",
           help="おおよその数です。きりのいい値になるよう少し増減します"),
    Option("xstep", "X: 目盛りの間隔 (空=自動。数より優先)", "text", default="",
           group="目盛り・グリッド線", help="例: 0.5 なら 0, 0.5, 1.0 … に目盛り（日時の軸では使えません）"),
    Option("xminor", "X: 補助目盛りの分割数 (0=なし, 2=間に1本)", "int", default=0, minimum=0,
           maximum=20, group="目盛り・グリッド線"),
    Option("yticks", "Y: 目盛り（数値）の数 (0=自動)", "int", default=0, minimum=0, maximum=100,
           group="目盛り・グリッド線"),
    Option("ystep", "Y: 目盛りの間隔 (空=自動。数より優先)", "text", default="",
           group="目盛り・グリッド線"),
    Option("yminor", "Y: 補助目盛りの分割数 (0=なし, 2=間に1本)", "int", default=0, minimum=0,
           maximum=20, group="目盛り・グリッド線"),
    Option("grid_axis", "主グリッド線を引く向き", "choice", default="両方",
           choices=["両方", "縦線だけ (X)", "横線だけ (Y)"], group="目盛り・グリッド線"),
    Option("grid_minor", "補助グリッド線（補助目盛りの線）", "bool", default=False,
           group="目盛り・グリッド線"),
)


def apply_ticks(ax: Axes, opts: dict[str, Any]) -> None:
    """目盛りの数・間隔・補助目盛り・グリッド線（主/補助）を設定する。

    文字（カテゴリ）の軸は目盛りの位置が決まっているので変えない。
    """
    import matplotlib.dates as mdates
    from matplotlib.ticker import AutoMinorLocator, FixedLocator, MaxNLocator, MultipleLocator

    for p, axis, log_key in (("x", ax.xaxis, "logx"), ("y", ax.yaxis, "logy")):
        if isinstance(axis.get_major_locator(), FixedLocator):
            continue   # 箱ひげの「条件」の軸など
        is_date = isinstance(axis.get_major_locator(), mdates.DateLocator) or isinstance(
            axis.get_major_formatter(), (mdates.ConciseDateFormatter, mdates.AutoDateFormatter,
                                         mdates.DateFormatter))
        is_log = bool(opts.get(log_key))
        n = int(opts.get(f"{p}ticks", 0) or 0)
        step = _num(opts.get(f"{p}step", ""), f"{p.upper()}の目盛りの間隔")
        if step is not None and step <= 0:
            raise ValueError(f"{p.upper()}の目盛りの間隔は 0 より大きくしてください")
        if is_date:
            if step is not None:
                raise ValueError(f"{p.upper()}軸は日時なので、目盛りの間隔は使えません。"
                                 "目盛りの数で指定してください")
            if n:
                loc = mdates.AutoDateLocator(minticks=max(1, n - 1), maxticks=n + 1)
                axis.set_major_locator(loc)
                fmt = getattr(axis, "_csv_date_fmt", None)
                axis.set_major_formatter(mdates.DateFormatter(fmt) if fmt
                                         else mdates.ConciseDateFormatter(loc))
        elif not is_log:
            if step is not None:
                lo, hi = (ax.get_xlim() if p == "x" else ax.get_ylim())
                if abs(hi - lo) / step > 500:
                    raise ValueError(f"{p.upper()}の目盛りの間隔 {step:g} は細かすぎます"
                                     f"（{abs(hi - lo) / step:,.0f} 本になります）")
                axis.set_major_locator(MultipleLocator(step))
            elif n:
                axis.set_major_locator(MaxNLocator(nbins=n, steps=[1, 2, 2.5, 5, 10]))
        minor = int(opts.get(f"{p}minor", 0) or 0)
        if minor >= 2 and not is_log:
            axis.set_minor_locator(AutoMinorLocator(minor))
        elif opts.get("grid_minor") and not is_log and not is_date:
            axis.set_minor_locator(AutoMinorLocator())
    if opts.get("grid", True):
        which = {"縦線だけ (X)": "x", "横線だけ (Y)": "y"}.get(opts.get("grid_axis", "両方"), "both")
        ax.grid(False)
        ax.grid(True, which="major", axis=which, alpha=0.3)
        if opts.get("grid_minor"):
            ax.grid(True, which="minor", axis=which, alpha=0.35, linestyle=":", linewidth=0.8)
    elif opts.get("grid_minor"):
        ax.grid(True, which="minor", alpha=0.35, linestyle=":", linewidth=0.8)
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


def _num(text: Any, label: str = "") -> float | None:
    t = str(text if text is not None else "").strip()
    if t == "":
        return None
    try:
        return float(t)
    except ValueError:
        raise ValueError(f"{label or '範囲'}に数字以外（「{t}」）が入っています") from None


DIVERGING = {"coolwarm"}
COLUMN_KINDS = {"column", "columns"}
MAX_GROUPS = 30   # 色分け・グループ分けで「カテゴリ」として扱う最大の種類数
MAX_LEGEND = 60   # 凡例に並べてよい最大の数（これより多いと描画が固まり、Windows では落ちることがある）


def is_id_like(s: pd.Series, name: str = "") -> bool:
    """回答者ID・連番のような、グラフの軸にしても意味の薄い列か。"""
    import re
    if re.search(r"(^|_)(id|ID|Id)$|^(id|ID)|番号$|^No\.?$", str(name)):
        return True
    if not pd.api.types.is_integer_dtype(s) or len(s) < 10:
        return False
    return s.is_unique and s.is_monotonic_increasing


def is_code_like(s: pd.Series) -> bool:
    """性別(1/2)・学年(1〜4) のような、数字で書いた区分の列か。"""
    return (pd.api.types.is_integer_dtype(s) and s.nunique() <= 6 and len(s) >= 10)


def preferred_numeric(df: pd.DataFrame) -> list[str]:
    """初期値に選ぶ数値列の順番: 普通の測定値 → 区分の列 → ID・連番。"""
    nums = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])
            and not pd.api.types.is_bool_dtype(df[c])]
    good = [c for c in nums if not is_id_like(df[c], c) and not is_code_like(df[c])]
    code = [c for c in nums if c not in good and not is_id_like(df[c], c)]
    rest = [c for c in nums if c not in good and c not in code]
    return [str(c) for c in good + code + rest]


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

    #: 描いたあとに画面に出す注意（例: 同じXに複数の値があります）
    notes: list[str]

    def __init__(self) -> None:
        self.notes = []
        #: notes のうち、ポップアップでも知らせるもの（自動で描き方を変えたときなど）
        self.alerts: list[str] = []

    def alert(self, msg: str) -> None:
        """描き方を自動で変えたときの知らせ。画面の注記に加えて、ポップアップでも出す。"""
        self.notes.append(msg)
        self.alerts.append(msg)

    @staticmethod
    def is_continuous(df: pd.DataFrame, col: str | None, max_levels: int = MAX_GROUPS) -> bool:
        """色分けに使うには種類が多すぎる数値の列か（GPA・高さなど）。"""
        if not col or not pd.api.types.is_numeric_dtype(df[col]):
            return False
        n = df[col].nunique()
        if pd.api.types.is_integer_dtype(df[col]) or (df[col].dropna() % 1 == 0).all():
            return n > max_levels
        return n > 12

    @classmethod
    def as_category(cls, df: pd.DataFrame, col: str | None,
                    max_levels: int = MAX_GROUPS) -> pd.DataFrame:
        """条件の列 (例: 学年 1,2,3,4) を色分け用のカテゴリにする。

        並び順は「出てきた順」ではなく小さい順（数字）/ 五十音・アルファベット順（文字）。
        """
        if not col or col not in df.columns or isinstance(df[col].dtype, pd.CategoricalDtype):
            return df
        s = df[col]
        if pd.api.types.is_numeric_dtype(s):
            if cls.is_continuous(df, col, max_levels):
                return df
            vals = sorted(s.dropna().unique())
            fmt = (lambda v: str(int(v))) if all(float(v).is_integer() for v in vals) else str
            labels = [fmt(v) for v in vals]
            mapping = dict(zip(vals, labels))
            df = df.copy()
            df[col] = pd.Categorical(s.map(mapping), categories=labels, ordered=True)
            return df
        if pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s):
            cats = sorted(s.dropna().astype(str).unique())
            df = df.copy()
            df[col] = pd.Categorical(s.astype("string"), categories=cats, ordered=True)
        return df

    #: 文字の列を数値の軸（散布図・トレンドの X/Y）に使ってよい種類の数の上限。
    #: これを超えると目盛りが何万個にもなり、描画に何分もかかる（固まったように見える）
    TEXT_AXIS_MAX = 300

    def text_axis(self, df: pd.DataFrame, col: str | None, label: str) -> pd.DataFrame:
        """軸に文字の列が選ばれたとき: 日時に読めれば日時にし、種類が多すぎればエラーにする。"""
        if not col or col not in df.columns:
            return df
        s = df[col]
        if not (pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s)):
            return df
        from csv_plotter.data import looks_like_datetime, to_datetime
        if looks_like_datetime(s):
            conv = to_datetime(s)
            if conv.notna().sum() >= s.notna().sum() * 0.95:
                df = df.copy()
                df[col] = conv
                self.notes.append(f"{label}の「{col}」は文字の列だったので、日時として読みました")
                return df
        n = s.nunique()
        if n > self.TEXT_AXIS_MAX:
            raise ValueError(
                f"{label}の「{col}」は文字の列で、値の種類が {n:,} 個あります。\n"
                f"このまま描くと目盛りが {n:,} 個になり、とても時間がかかります（固まったように見えます）。\n"
                "日時なら to_datetime ノードで日時に、数値なら to_numeric ノードで数値にしてから"
                "選んでください。\n"
                "（日付と時刻をつなぐときは df[\"Date\"] + \" \" + df[\"Time\"] のように空白を入れると、"
                "日時として読めます）")
        return df

    @classmethod
    def group_check(cls, df: pd.DataFrame, col: str | None, what: str,
                    limit: int = MAX_LEGEND) -> None:
        """色分けなどに使う列の種類が多すぎないか（凡例が何千行にもなって固まるのを防ぐ）。

        数値の連続値（グラデーションで色を付ける）はそのまま通す。日時の列は種類が多いと止める。
        """
        if not col or col not in df.columns:
            return
        if pd.api.types.is_numeric_dtype(df[col]) and not pd.api.types.is_bool_dtype(df[col]):
            return
        n = df[col].nunique()
        if n > limit:
            hint = ("日時の列は、散布図なら「色を連続的に変える列」に選んでください。"
                    if pd.api.types.is_datetime64_any_dtype(df[col]) else "")
            raise ValueError(f"「{col}」は {n:,} 種類あるので、{what}には多すぎます（{limit} 種類まで）。"
                             f"{hint}種類の少ない列を選ぶか、ノードで区切った列を作ってください")

    @staticmethod
    def group_count_check(df: pd.DataFrame, col: str | None, what: str,
                          limit: int = 60) -> None:
        if col and df[col].nunique() > limit:
            raise ValueError(
                f"「{col}」は {df[col].nunique():,} 種類あるので、{what}には多すぎます。"
                f"種類の少ない列（学年・条件など）を選ぶか、ノードの eval などで区切った列を作ってください")

    @staticmethod
    def melt(df: pd.DataFrame, value_cols: list[str], id_cols: list[str],
             var_name: str = "系列", value_name: str = "値") -> pd.DataFrame:
        """複数列を1つのグラフに重ねるため縦長に変換する。"""
        ids = [c for c in dict.fromkeys(id_cols) if c and c not in value_cols]
        return df.melt(id_vars=ids, value_vars=value_cols,
                       var_name=var_name, value_name=value_name)

    @staticmethod
    def hue_palette(opts: dict[str, Any], hue: str | None, df: pd.DataFrame | None = None):
        """色分けの配色。カテゴリの数に合わせた色のリストを返す。

        - 連続値（GPA など）のときは viridis などのグラデーション
        - coolwarm のような「真ん中が白っぽい」配色で奇数個のときは、真ん中の薄い色を避ける
        """
        import seaborn as sns
        pal = opts.get("palette")
        if not hue:
            return None
        if df is None or hue not in df.columns:
            return pal
        if not isinstance(df[hue].dtype, pd.CategoricalDtype) and \
                pd.api.types.is_numeric_dtype(df[hue]):
            return pal if pal in ("viridis", "plasma", "coolwarm") else "viridis"
        n = (len(df[hue].cat.categories) if isinstance(df[hue].dtype, pd.CategoricalDtype)
             else df[hue].nunique())
        if pal in DIVERGING and n % 2 == 1 and n > 1:
            cols = sns.color_palette(pal, n + 1)
            del cols[(n + 1) // 2]
            return cols
        return sns.color_palette(pal, n)

    # 共通の後処理
    @staticmethod
    def date_axis(ax: Axes, df: pd.DataFrame, x: str | None, y: str | None = None,
                  opts: dict[str, Any] | None = None) -> None:
        """日時の軸は「2026/12/01 09:00」のような読みやすい目盛りにする（設定「日時の軸の表示」）。"""
        for col, which in ((x, "x"), (y, "y")):
            if col and col in df.columns and pd.api.types.is_datetime64_any_dtype(df[col]):
                set_date_format(ax, which, df[col], opts)

    @staticmethod
    def finish_axes(ax: Axes, opts: dict[str, Any]) -> None:
        if opts.get("title"):
            ax.set_title(opts["title"])
        if opts.get("xlabel"):
            ax.set_xlabel(opts["xlabel"])
        if opts.get("ylabel"):
            ax.set_ylabel(opts["ylabel"])
        for flag, axis, name in (("logx", "x", "X"), ("logy", "y", "Y")):
            if opts.get(flag):
                lo = ax.dataLim.x0 if axis == "x" else ax.dataLim.y0
                if lo <= 0:
                    raise ValueError(f"{name}軸を対数にできません: 0 以下の値があります（最小 {lo:g}）。"
                                     "ノードの query で 0 より大きい行だけにしてから描いてください")
                (ax.set_xscale if axis == "x" else ax.set_yscale)("log")
        x0, x1 = _num(opts.get("xmin", ""), "X最小"), _num(opts.get("xmax", ""), "X最大")
        if x0 is not None or x1 is not None:
            ax.set_xlim(left=x0, right=x1)
        y0, y1 = _num(opts.get("ymin", ""), "Y最小"), _num(opts.get("ymax", ""), "Y最大")
        if y0 is not None or y1 is not None:
            ax.set_ylim(bottom=y0, top=y1)
        # ax.grid(False, alpha=...) は「表示する」と解釈されるので、消すときは引数なしで
        if opts.get("grid", True):
            ax.grid(True, alpha=0.3)
        else:
            ax.grid(False)
        apply_ticks(ax, opts)
        leg = ax.get_legend()
        if leg is None:
            return
        if not opts.get("legend", True):
            leg.remove()
            return
        if leg.get_title().get_text() in ("系列", "値"):   # 内部で付けた名前は出さない
            leg.set_title(None)
        import seaborn as sns

        loc = opts.get("legend_loc", "best")
        if loc == "outside":
            sns.move_legend(ax, "upper left", bbox_to_anchor=(1.02, 1), frameon=False)
        elif loc != "best":
            sns.move_legend(ax, loc)
