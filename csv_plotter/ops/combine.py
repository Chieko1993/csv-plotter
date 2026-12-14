"""結合: merge, concat（2つのノードの出力を組み合わせる）"""
from __future__ import annotations

import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, py, split_list
from csv_plotter.options import Option

CAT = "結合"


@register
class Merge(Operation):
    key = "merge"
    category = CAT
    order = 10
    n_inputs = 2
    input_names = ("left", "right")
    summary = "2つのデータを共通の列（キー）で横に結合"
    options = (
        Option("how", "how", "choice", default="inner",
               choices=["inner", "left", "right", "outer"]),
        Option("on", "on (キーの列名, カンマ区切り。左右で同じ名前のとき)", "text", default=""),
        Option("left_on", "left_on (左のキー, on の代わりに。カンマ区切り)", "text",
               default="", group="細かい設定"),
        Option("right_on", "right_on (右のキー, カンマ区切り)", "text", default="",
               group="細かい設定"),
        Option("suffixes", "suffixes (同名の列の末尾, カンマ区切り)", "text",
               default="_x, _y"),
        Option("indicator", "indicator (どちらにあった行かを _merge 列に出す)", "bool",
               default=False, group="細かい設定"),
        Option("validate", "validate (キーの対応を確かめる)", "choice", default="(なし)",
               choices=["(なし)", "one_to_one", "one_to_many", "many_to_one", "many_to_many"],
               group="細かい設定"),
        Option("sort", "sort (キーで並べ替える)", "bool", default=False, group="細かい設定"),
    )

    def _kw(self, opts):
        def names(k):
            return [str(c) for c in split_list(opts.get(k) or "")]
        suf = [str(s) for s in split_list(opts.get("suffixes", "_x, _y"))] or ["_x", "_y"]
        kw = {"how": opts.get("how", "inner")}
        if names("left_on") or names("right_on"):
            if len(names("left_on")) != len(names("right_on")) or not names("left_on"):
                raise ValueError("left_on と right_on は同じ数だけ入れてください")
            kw["left_on"], kw["right_on"] = names("left_on"), names("right_on")
        else:
            self.require(opts, "on")
            kw["on"] = names("on")
        kw["suffixes"] = suf[:2]
        if opts.get("indicator"):
            kw["indicator"] = True
        if opts.get("validate") not in (None, "", "(なし)"):
            kw["validate"] = opts["validate"]
        if opts.get("sort"):
            kw["sort"] = True
        return kw

    def apply(self, df, opts, *others):
        if not others or others[0] is None:
            raise ValueError("right の入力をつないでください")
        return df.merge(others[0], **self._kw(opts))

    def code(self, opts, df=None, others=()):
        right = others[0] if others else "right"
        args = ", ".join(f"{k}={py(v)}" for k, v in self._kw(opts).items())
        return f"df = df.merge({right}, {args})"


@register
class Concat(Operation):
    key = "concat"
    category = CAT
    order = 20
    n_inputs = 2
    input_names = ("objs[0]", "objs[1]")
    doc = "pandas.concat"
    summary = "2つのデータを縦（axis=0）または横（axis=1）につなげる"
    options = (
        Option("axis", "axis (0=縦につなぐ / 1=横に並べる)", "choice", default=0,
               choices=[0, 1]),
        Option("ignore_index", "ignore_index (行番号を振り直す)", "bool", default=True),
        Option("join", "join (縦のとき: outer=列を全部残す / inner=共通の列だけ)", "choice",
               default="outer", choices=["outer", "inner"]),
        Option("keys", "keys (どちらから来た行かの印, カンマ区切り2つ。縦のとき)", "text",
               default="", group="細かい設定"),
    )

    def _extra(self, opts):
        kw = {}
        if opts.get("join", "outer") == "inner":
            kw["join"] = "inner"
        keys = [str(k) for k in split_list(opts.get("keys") or "")]
        if keys:
            if len(keys) != 2:
                raise ValueError("keys は2つ入れてください（例: 前半, 後半）")
            kw["keys"] = keys
        return kw

    def apply(self, df, opts, *others):
        if not others or others[0] is None:
            raise ValueError("2つ目の入力をつないでください")
        axis = int(opts.get("axis", 0))
        if axis == 1:
            # 横に並べるときは列名を残す（ignore_index は列名を番号にしてしまうため使わない）。
            # 行は位置で合わせ、同じ列名は _2 を付けて区別する
            a = df.reset_index(drop=True) if opts.get("ignore_index", True) else df
            b = others[0].reset_index(drop=True) if opts.get("ignore_index", True) else others[0]
            b = b.rename(columns={c: f"{c}_2" for c in b.columns if c in a.columns})
            return pd.concat([a, b], axis=1)
        kw = self._extra(opts)
        if "keys" in kw:  # 印を付けるときは「どこから来たか」を普通の列に戻す
            out = pd.concat([df, others[0]], axis=0, **kw)
            out = out.reset_index(level=0, names="keys")
            return out.reset_index(drop=True) if opts.get("ignore_index", True) else out
        return pd.concat([df, others[0]], axis=0,
                         ignore_index=bool(opts.get("ignore_index", True)), **kw)

    def code(self, opts, df=None, others=()):
        other = others[0] if others else "other"
        if int(opts.get("axis", 0)) == 1:
            ri = ".reset_index(drop=True)" if opts.get("ignore_index", True) else ""
            return (f"b = {other}{ri}\n"
                    f"b = b.rename(columns={{c: f'{{c}}_2' for c in b.columns if c in df.columns}})\n"
                    f"df = pd.concat([df{ri}, b], axis=1)")
        kw = self._extra(opts)
        extra = "".join(f", {k}={py(v)}" for k, v in kw.items())
        if "keys" in kw:
            tail = "\ndf = df.reset_index(drop=True)" if opts.get("ignore_index", True) else ""
            return (f"df = pd.concat([df, {other}], axis=0{extra})\n"
                    f"df = df.reset_index(level=0, names='keys'){tail}")
        return (f"df = pd.concat([df, {other}], axis=0, "
                f"ignore_index={bool(opts.get('ignore_index', True))}{extra})")


ALIGN = ["行の位置で合わせる", "インデックスで合わせる"]


def _need_other(others, what="2つ目の入力 (other)"):
    if not others or others[0] is None:
        raise ValueError(f"{what}をつないでください")
    return others[0]


class _Binary(Operation):
    """2つのデータの四則演算 df.<add/sub/mul/div>(other, fill_value=…)。"""
    category = CAT
    n_inputs = 2
    input_names = ("df", "other")
    options = (
        Option("columns", "計算する列 (未選択=両方にある数値の列)", "columns", numeric_only=True),
        Option("align", "行の合わせ方", "choice", default=ALIGN[0], choices=ALIGN,
               help="位置: 1行目どうし、2行目どうし…で計算 / インデックス: 同じ行ラベルどうし"),
        Option("fill_value", "fill_value (片方だけ空欄のときに使う値。空=空欄のまま)", "text",
               default=""),
        Option("suffix", "新しい列名の末尾 (空=上書き)", "text", default="_{key}",
               help="{key} は add / sub / mul / div に置き換わります"),
    )

    def _parts(self, opts, df=None, other=None):
        cols = list(opts.get("columns") or [])
        if not cols and df is not None and other is not None:
            cols = [c for c in df.select_dtypes("number").columns if c in other.columns]
        if not cols:
            raise ValueError("両方のデータにある数値の列がありません（列を選んでください）")
        if other is not None:
            miss = [c for c in cols if c not in other.columns]
            if miss:
                raise ValueError(f"other にない列: {', '.join(map(str, miss))}")
        kw = {}
        fv = str(opts.get("fill_value", "")).strip()
        if fv:
            try:
                kw["fill_value"] = float(fv)
            except ValueError:
                raise ValueError(f"fill_value は数値で入れてください（今: {fv}）") from None
        suffix = str(opts.get("suffix", "_{key}")).replace("{key}", self.key)
        pos = opts.get("align", ALIGN[0]) == ALIGN[0]
        return cols, kw, [f"{c}{suffix}" for c in cols], pos

    def apply(self, df, opts, *others):
        other = _need_other(others)
        cols, kw, new, pos = self._parts(opts, df, other)
        a, b = df[cols], other[cols]
        if pos:
            if len(a) != len(b):
                self_n, other_n = len(a), len(b)
                raise ValueError(f"行の数が違います（{self_n} 行と {other_n} 行）。"
                                 "head などでそろえるか、インデックスで合わせてください")
            b = b.set_axis(a.index)
        out = df.copy()
        out[new] = getattr(a, self.key)(b, **kw).reindex(df.index).to_numpy()
        return out

    def code(self, opts, df=None, others=()):
        other = others[0] if others else "other"
        cols, kw, new, pos = self._parts(opts)
        b = f"{other}[{py(cols)}]" + (".set_axis(df.index)" if pos else "")
        args = "".join(f", {k}={py(v)}" for k, v in kw.items())
        return (f"df[{py(new)}] = df[{py(cols)}].{self.key}({b}{args})"
                f".reindex(df.index).to_numpy()")


for _k, _s, _o in (("add", "2つのデータの同じ列どうしを足す (df + other)", 30),
                   ("sub", "2つのデータの同じ列どうしを引く (df - other)", 31),
                   ("mul", "2つのデータの同じ列どうしを掛ける (df × other)", 32),
                   ("div", "2つのデータの同じ列どうしを割る (df ÷ other)", 33)):
    register(type(_k.title(), (_Binary,), {"key": _k, "summary": _s, "order": _o}))


@register
class CombineFirst(Operation):
    key = "combine_first"
    category = CAT
    order = 40
    n_inputs = 2
    input_names = ("df", "other")
    summary = "df の空欄を other の同じ場所の値で埋める（足りない行・列は other から足す）"
    options = (
        Option("align", "行の合わせ方", "choice", default=ALIGN[1], choices=ALIGN),
    )

    def apply(self, df, opts, *others):
        other = _need_other(others)
        if opts.get("align", ALIGN[1]) == ALIGN[0]:
            df, other = df.reset_index(drop=True), other.reset_index(drop=True)
        return df.combine_first(other)

    def code(self, opts, df=None, others=()):
        other = others[0] if others else "other"
        if opts.get("align", ALIGN[1]) == ALIGN[0]:
            return (f"df = df.reset_index(drop=True).combine_first("
                    f"{other}.reset_index(drop=True))")
        return f"df = df.combine_first({other})"


@register
class Compare(Operation):
    key = "compare"
    category = CAT
    order = 50
    n_inputs = 2
    input_names = ("df", "other")
    summary = "2つのデータの違う所だけを並べて表示（同じ形のデータどうし）"
    options = (
        Option("align_axis", "align_axis (1=左右に並べる / 0=上下に並べる)", "choice", default=1,
               choices=[1, 0]),
        Option("keep_shape", "keep_shape (同じ所も行・列を残す)", "bool", default=False),
        Option("keep_equal", "keep_equal (同じ値も表示する)", "bool", default=False),
        Option("result_names", "result_names (2つの名前, カンマ区切り)", "text",
               default="self, other"),
    )

    def _kw(self, opts):
        names = [str(x) for x in split_list(opts.get("result_names") or "self, other")]
        if len(names) != 2:
            raise ValueError("result_names は2つ入れてください（例: 前, 後）")
        return {"align_axis": int(opts.get("align_axis", 1)),
                "keep_shape": bool(opts.get("keep_shape")),
                "keep_equal": bool(opts.get("keep_equal")), "result_names": tuple(names)}

    def apply(self, df, opts, *others):
        from csv_plotter.ops.base import flat_table
        other = _need_other(others)
        if df.shape != other.shape or list(df.columns) != list(other.columns):
            raise ValueError(f"形が違います（{df.shape[0]}行×{df.shape[1]}列 と "
                             f"{other.shape[0]}行×{other.shape[1]}列、列名も同じ必要があります）")
        res = df.compare(other.set_axis(df.index), **self._kw(opts))
        return flat_table(res)

    def code(self, opts, df=None, others=()):
        from csv_plotter.ops.base import FLAT_CODE
        other = others[0] if others else "other"
        args = ", ".join(f"{k}={py(v) if not isinstance(v, tuple) else repr(v)}"
                         for k, v in self._kw(opts).items())
        return f"df = df.compare({other}.set_axis(df.index), {args})\n{FLAT_CODE}"


@register
class MergeAsof(Operation):
    key = "merge_asof"
    category = CAT
    order = 15
    n_inputs = 2
    input_names = ("left", "right")
    doc = "pandas.merge_asof"
    summary = "時刻などが一番近い行どうしを横に結合（ぴったり同じ時刻がなくてもOK）"
    options = (
        Option("on", "on (時刻・数値のキーの列名。左右で同じとき)", "text", default=""),
        Option("left_on", "left_on (左のキー。on の代わりに)", "text", default="",
               group="細かい設定"),
        Option("right_on", "right_on (右のキー)", "text", default="", group="細かい設定"),
        Option("by", "by (さらに一致させる列, カンマ区切り。例: 装置)", "text", default=""),
        Option("direction", "direction (backward=直前 / forward=直後 / nearest=一番近い)",
               "choice", default="backward", choices=["backward", "forward", "nearest"]),
        Option("tolerance", "tolerance (これ以上離れたら結合しない。例: 5s, 1min, 0.5)", "text",
               default=""),
        Option("allow_exact_matches", "allow_exact_matches (同じ値も結合する)", "bool",
               default=True),
        Option("suffixes", "suffixes (同名の列の末尾, カンマ区切り)", "text", default="_x, _y"),
    )

    def _kw(self, opts, left=None):
        kw: dict = {}
        lo, ro = str(opts.get("left_on") or "").strip(), str(opts.get("right_on") or "").strip()
        if lo or ro:
            if not (lo and ro):
                raise ValueError("left_on と right_on は両方入れてください")
            kw["left_on"], kw["right_on"] = lo, ro
        else:
            self.require(opts, "on")
            kw["on"] = str(opts["on"]).strip()
        by = [str(c) for c in split_list(opts.get("by") or "")]
        if by:
            kw["by"] = by
        kw["direction"] = opts.get("direction", "backward")
        tol = str(opts.get("tolerance") or "").strip()
        if tol:
            key = kw.get("left_on", kw.get("on"))
            is_time = left is not None and key in left.columns and \
                pd.api.types.is_datetime64_any_dtype(left[key])
            if is_time or (left is None and not tol.replace(".", "", 1).isdigit()):
                try:
                    kw["tolerance"] = pd.Timedelta(tol)
                except ValueError:
                    raise ValueError(f"tolerance「{tol}」が読めません（例: 5s, 1min）") from None
            else:
                try:
                    f = float(tol)
                except ValueError:
                    raise ValueError(f"tolerance は数値で入れてください（今: {tol}）") from None
                kw["tolerance"] = int(f) if left is not None and key in left.columns and \
                    pd.api.types.is_integer_dtype(left[key]) and f.is_integer() else f
        if not opts.get("allow_exact_matches", True):
            kw["allow_exact_matches"] = False
        suf = [str(s) for s in split_list(opts.get("suffixes", "_x, _y"))] or ["_x", "_y"]
        kw["suffixes"] = tuple(suf[:2])
        return kw

    def apply(self, df, opts, *others):
        right = _need_other(others, "right の入力")
        kw = self._kw(opts, df)
        lk, rk = kw.get("left_on", kw.get("on")), kw.get("right_on", kw.get("on"))
        for side, d, k in (("左", df, lk), ("右", right, rk)):
            if k not in d.columns:
                raise ValueError(f"{side}のデータに列「{k}」がありません")
            if d[k].isna().any():
                raise ValueError(f"{side}のキー「{k}」に空欄があります（dropna で消してください）")
        return pd.merge_asof(df.sort_values(lk), right.sort_values(rk), **kw)

    def code(self, opts, df=None, others=()):
        right = others[0] if others else "right"
        kw = self._kw(opts, df)
        lk, rk = kw.get("left_on", kw.get("on")), kw.get("right_on", kw.get("on"))
        parts = []
        for k, v in kw.items():
            if isinstance(v, pd.Timedelta):
                parts.append(f"{k}=pd.Timedelta({str(v)!r})")
            elif isinstance(v, tuple):
                parts.append(f"{k}={v!r}")
            else:
                parts.append(f"{k}={py(v)}")
        return (f"df = pd.merge_asof(df.sort_values({py(lk)}), "
                f"{right}.sort_values({py(rk)}), {', '.join(parts)})")
