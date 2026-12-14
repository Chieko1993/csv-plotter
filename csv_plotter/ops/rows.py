"""行の抽出・並べ替え: query, loc, iloc, head, tail, sample, sort_values, ..."""
from __future__ import annotations

import pandas as pd

from csv_plotter.dataops import zen2han, zen2han_expr
from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, py, split_list
from csv_plotter.options import Option

CAT = "行の抽出・並べ替え"


def _opt_int(text):
    t = zen2han(str(text)).strip()
    if t == "":
        return None
    try:
        return int(float(t))
    except ValueError:
        raise ValueError(f"「{t}」は番号ではありません。iloc には 0 から始まる行番号・列番号を入れてください") from None


def _label(text):
    """loc 用のインデックスラベル。数値に見えれば数値。"""
    t = zen2han(str(text)).strip()
    if t == "":
        return None
    v = split_list(t)
    return v[0] if v else t


@register
class Query(Operation):
    key = "query"
    category = CAT
    order = 10
    summary = "条件に合う行を抽出。条件はグループごとに and / or で組み合わせられます"
    options = (Option("expr", "expr (条件式)", "text", default="",
                      help="例: `温度` > 20 and `条件` == 1"),)

    def kwargs(self, df, opts):
        self.require(opts, "expr")
        return {"expr": zen2han_expr(opts["expr"])}

    # 条件が未入力のときはエラーにせず、すべての行をそのまま通す
    def apply(self, df, opts, *others):
        if not str(opts.get("expr") or "").strip():
            return df
        return super().apply(df, opts, *others)

    def code(self, opts, df=None, others=()):
        if not str(opts.get("expr") or "").strip():
            return "df = df  # query: 条件が未入力なので全行をそのまま通す"
        return super().code(opts, df, others)


def _slice_code(a, b, step=None):
    s = f"{'' if a is None else py(a)}:{'' if b is None else py(b)}"
    return s + (f":{step}" if step is not None else "")


@register
class Loc(Operation):
    key = "loc"
    category = CAT
    order = 20
    summary = "インデックスのラベルと列名で範囲を切り出す（終わりも含む）"
    options = (
        Option("row_start", "行: 開始ラベル (空=最初)", "text", default=""),
        Option("row_stop", "行: 終了ラベル (空=最後, 含む)", "text", default=""),
        Option("col_start", "列: 開始", "column", optional=True),
        Option("col_stop", "列: 終了 (含む)", "column", optional=True),
    )

    def _parts(self, opts):
        return (_label(opts.get("row_start", "")), _label(opts.get("row_stop", "")),
                opts.get("col_start"), opts.get("col_stop"))

    def apply(self, df, opts, *others):
        a, b, c, d = self._parts(opts)
        numeric_index = pd.api.types.is_numeric_dtype(df.index)
        for v in (a, b):
            if v is not None and numeric_index and isinstance(v, str):
                raise ValueError(f"行のラベルは数字です（「{v}」は見つかりません）。"
                                 "番号で切り出すなら iloc を使ってください")
        return df.loc[a:b, c:d]

    def code(self, opts, df=None, others=()):
        a, b, c, d = self._parts(opts)
        return f"df = df.loc[{_slice_code(a, b)}, {_slice_code(c, d)}]"


@register
class ILoc(Operation):
    key = "iloc"
    category = CAT
    order = 21
    summary = "行番号・列番号 (0始まり) で範囲を切り出す（終わりは含まない）"
    options = (
        Option("row_start", "行: start (空=最初)", "text", default=""),
        Option("row_stop", "行: stop (空=最後, 含まない)", "text", default=""),
        Option("row_step", "行: step (空=1, 2なら1行おき)", "text", default=""),
        Option("col_start", "列: start", "text", default=""),
        Option("col_stop", "列: stop", "text", default=""),
    )

    def _parts(self, opts):
        return [_opt_int(opts.get(k, "")) for k in
                ("row_start", "row_stop", "row_step", "col_start", "col_stop")]

    def apply(self, df, opts, *others):
        a, b, s, c, d = self._parts(opts)
        return df.iloc[a:b:s, c:d]

    def code(self, opts, df=None, others=()):
        a, b, s, c, d = self._parts(opts)
        return f"df = df.iloc[{_slice_code(a, b, s)}, {_slice_code(c, d)}]"


@register
class Head(Operation):
    key = "head"
    category = CAT
    order = 30
    summary = "先頭の n 行"
    options = (Option("n", "n", "int", default=5, minimum=0, maximum=10**9),)

    def kwargs(self, df, opts):
        return {"n": int(opts.get("n", 5))}


@register
class Tail(Head):
    key = "tail"
    order = 31
    summary = "末尾の n 行"


@register
class Sample(Operation):
    key = "sample"
    category = CAT
    order = 32
    summary = "ランダムに行を取り出す（n か frac のどちらか）"
    options = (
        Option("n", "n (行数, 0=使わない)", "int", default=1000, minimum=0, maximum=10**9),
        Option("frac", "frac (割合, n=0 のとき)", "float", default=0.1, minimum=0,
               maximum=1, step=0.05),
        Option("random_state", "random_state (乱数の種)", "int", default=0, minimum=0,
               maximum=2**31 - 1),
        Option("replace", "replace (同じ行を何度も選んでよい)", "bool", default=False,
               group="細かい設定"),
        Option("weights", "weights (この列の値が大きい行ほど選ばれやすい)", "column",
               optional=True, numeric_only=True, group="細かい設定"),
        Option("ignore_index", "ignore_index (行番号を振り直す)", "bool", default=False,
               group="細かい設定"),
    )

    def kwargs(self, df, opts):
        n = int(opts.get("n", 0) or 0)
        kw = {"n": n} if n else {"frac": float(opts.get("frac", 0.1))}
        if kw.get("n", 0) > len(df) > 0 and not opts.get("replace"):
            kw["n"] = len(df)
        kw["random_state"] = int(opts.get("random_state", 0))
        for k in ("replace", "ignore_index"):
            if opts.get(k):
                kw[k] = True
        if opts.get("weights"):
            kw["weights"] = opts["weights"]
        return kw


@register
class SortValues(Operation):
    key = "sort_values"
    category = CAT
    order = 40
    summary = "列の値で並べ替え"
    options = (
        Option("by", "by (並べ替える列, 上から優先)", "columns", default="first"),
        Option("ascending", "ascending (昇順)", "bool", default=True),
        Option("na_position", "na_position (空欄の位置)", "choice", default="last",
               choices=["last", "first"]),
        Option("kind", "kind (並べ替えの方法。stable=同じ値の順番を保つ)", "choice",
               default="quicksort", choices=["quicksort", "mergesort", "heapsort", "stable"],
               group="細かい設定"),
        Option("ignore_index", "ignore_index (行番号を振り直す)", "bool", default=False,
               group="細かい設定"),
    )

    def kwargs(self, df, opts):
        self.require(opts, "by")
        kw = {"by": list(opts["by"]), "ascending": bool(opts.get("ascending", True)),
              "na_position": opts.get("na_position", "last")}
        if opts.get("kind", "quicksort") != "quicksort":
            kw["kind"] = opts["kind"]
        if opts.get("ignore_index"):
            kw["ignore_index"] = True
        return kw


@register
class SortIndex(Operation):
    key = "sort_index"
    category = CAT
    order = 41
    summary = "インデックスで並べ替え"
    options = (Option("ascending", "ascending (昇順)", "bool", default=True),
               Option("axis", "axis (index=行を並べ替え / columns=列名で列を並べ替え)", "choice",
                      default="index", choices=["index", "columns"]),
               Option("na_position", "na_position (空欄の位置)", "choice", default="last",
                      choices=["last", "first"], group="細かい設定"),
               Option("ignore_index", "ignore_index (行番号を振り直す)", "bool", default=False,
                      group="細かい設定"))

    def kwargs(self, df, opts):
        kw = {"ascending": bool(opts.get("ascending", True))}
        if opts.get("axis", "index") != "index":
            kw["axis"] = opts["axis"]
        if opts.get("na_position", "last") != "last":
            kw["na_position"] = opts["na_position"]
        if opts.get("ignore_index"):
            kw["ignore_index"] = True
        return kw


@register
class NLargest(Operation):
    key = "nlargest"
    category = CAT
    order = 42
    summary = "指定列の値が大きい順に n 行"
    options = (
        Option("n", "n", "int", default=10, minimum=1, maximum=10**9),
        Option("columns", "columns", "columns", default="first", numeric_only=True),
        Option("keep", "keep (同じ値が並んだとき: first/last=どちらを残す, all=全部残す)",
               "choice", default="first", choices=["first", "last", "all"]),
    )

    def kwargs(self, df, opts):
        self.require(opts, "columns")
        return {"n": int(opts.get("n", 10)), "columns": list(opts["columns"]),
                "keep": opts.get("keep", "first")}


@register
class NSmallest(NLargest):
    key = "nsmallest"
    order = 43
    summary = "指定列の値が小さい順に n 行"


@register
class ResetIndex(Operation):
    key = "reset_index"
    category = CAT
    order = 50
    summary = "インデックスを 0,1,2,… に振り直す"
    options = (Option("drop", "drop (元のインデックスを列に残さない)", "bool", default=True),
               Option("names", "names (列に戻すときの列名, 空=index)", "text", default="",
                      group="細かい設定"))

    def kwargs(self, df, opts):
        kw = {"drop": bool(opts.get("drop", True))}
        if not kw["drop"] and str(opts.get("names") or "").strip():
            kw["names"] = str(opts["names"]).strip()
        return kw


@register
class SetIndex(Operation):
    key = "set_index"
    category = CAT
    order = 51
    summary = "列をインデックスにする（loc で使うラベルになる）"
    options = (
        Option("keys", "keys (インデックスにする列)", "columns", default="first"),
        Option("drop", "drop (その列を列から外す)", "bool", default=True),
        Option("append", "append (今のインデックスに追加する)", "bool", default=False,
               group="細かい設定"),
        Option("verify_integrity", "verify_integrity (重複があればエラーにする)", "bool",
               default=False, group="細かい設定"),
    )

    def kwargs(self, df, opts):
        self.require(opts, "keys")
        keys = list(opts["keys"])
        kw = {"keys": keys[0] if len(keys) == 1 else keys,
              "drop": bool(opts.get("drop", True))}
        for k in ("append", "verify_integrity"):
            if opts.get(k):
                kw[k] = True
        return kw
