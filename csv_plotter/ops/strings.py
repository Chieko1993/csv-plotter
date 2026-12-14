"""文字列ノード: pandas の Series.str.<メソッド> をプルダウンで選んで使う。

メソッド名・引数名は pandas と同じ（pandas.Series.str.replace のヘルプがそのまま説明書）。
選んだメソッドで使う引数だけがツリーに表示される（Option.show_if）。
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, py
from csv_plotter.options import Option

CAT = "文字列"

#: メソッド → (説明, 使う引数, 結果が複数の列になるか)
METHODS: dict[str, tuple[str, tuple[str, ...], bool]] = {
    "replace": ("置き換え", ("pat", "repl", "n", "case", "regex"), False),
    "contains": ("含むか (True/False)", ("pat", "case", "regex", "na"), False),
    "startswith": ("で始まるか", ("pat", "na"), False),
    "endswith": ("で終わるか", ("pat", "na"), False),
    "match": ("先頭が正規表現に合うか", ("pat", "case", "na"), False),
    "fullmatch": ("全体が正規表現に合うか", ("pat", "case", "na"), False),
    "extract": ("正規表現の ( ) の部分を取り出す（複数の列）", ("pat", "case"), True),
    "split": ("区切りで分けて複数の列に", ("pat", "n", "regex"), True),
    "rsplit": ("右から区切りで分けて複数の列に", ("pat", "n"), True),
    "partition": ("最初の区切りで3つに分ける", ("sep",), True),
    "rpartition": ("最後の区切りで3つに分ける", ("sep",), True),
    "get_dummies": ("区切りの値ごとに 0/1 の列を作る", ("sep",), True),
    "slice": ("位置で切り出す [start:stop:step]", ("start", "stop", "step"), False),
    "slice_replace": ("位置 [start:stop] を置き換え", ("start", "stop", "repl"), False),
    "get": ("i 番目の文字", ("i",), False),
    "strip": ("両端の空白・文字を消す", ("to_strip",), False),
    "lstrip": ("左端の空白・文字を消す", ("to_strip",), False),
    "rstrip": ("右端の空白・文字を消す", ("to_strip",), False),
    "removeprefix": ("先頭の決まった文字を消す", ("prefix",), False),
    "removesuffix": ("末尾の決まった文字を消す", ("suffix",), False),
    "upper": ("大文字に", (), False),
    "lower": ("小文字に", (), False),
    "title": ("単語の先頭を大文字に", (), False),
    "capitalize": ("先頭だけ大文字に", (), False),
    "swapcase": ("大文字と小文字を入れ替え", (), False),
    "casefold": ("小文字に（比較用に強く）", (), False),
    "normalize": ("全角英数→半角など (NFKC)", ("form",), False),
    "len": ("文字数", (), False),
    "count": ("正規表現に合う回数", ("pat",), False),
    "find": ("最初に見つかった位置 (-1=なし)", ("sub", "start", "end"), False),
    "rfind": ("最後に見つかった位置 (-1=なし)", ("sub", "start", "end"), False),
    "pad": ("指定の幅になるまで埋める", ("width", "side", "fillchar"), False),
    "center": ("中央寄せで埋める", ("width", "fillchar"), False),
    "ljust": ("左寄せで埋める", ("width", "fillchar"), False),
    "rjust": ("右寄せで埋める", ("width", "fillchar"), False),
    "zfill": ("左を 0 で埋める", ("width",), False),
    "repeat": ("繰り返す", ("repeats",), False),
    "wrap": ("指定の幅で改行", ("width",), False),
    "isnumeric": ("数字だけか", (), False),
    "isdigit": ("数字 (0-9) だけか", (), False),
    "isdecimal": ("10進の数字だけか", (), False),
    "isalpha": ("文字だけか", (), False),
    "isalnum": ("文字と数字だけか", (), False),
    "isspace": ("空白だけか", (), False),
    "islower": ("小文字だけか", (), False),
    "isupper": ("大文字だけか", (), False),
    "istitle": ("単語の先頭だけ大文字か", (), False),
}


def _uses(param: str) -> tuple[str, tuple[str, ...]]:
    return ("method", tuple(m for m, (_, ps, _) in METHODS.items() if param in ps))


def _label(m: str) -> str:
    return f"{m} : {METHODS[m][0]}"


LABELS = [_label(m) for m in METHODS]
BY_LABEL = {_label(m): m for m in METHODS}

# 引数の型。"int?" は空欄なら渡さない整数
PARAMS: dict[str, str] = {
    "pat": "text", "repl": "text", "sep": "text", "sub": "text", "to_strip": "text",
    "prefix": "text", "suffix": "text", "fillchar": "text", "n": "int", "i": "int",
    "start": "int?", "stop": "int?", "step": "int?", "end": "int?", "width": "int",
    "repeats": "int", "case": "bool", "regex": "bool", "na": "choice", "side": "choice",
    "form": "choice",
}
NA_CHOICES = {"False (空欄は一致しない)": False, "True (空欄は一致)": True,
              "空欄のまま (NaN)": None}


def _show_if(param: str) -> tuple:
    key, methods = _uses(param)
    return (key, tuple(_label(m) for m in methods))


@register
class Str(Operation):
    key = "str"
    category = CAT
    order = 10
    doc = "pandas.Series.str"
    summary = "文字列の操作（replace / contains / split / extract / strip / upper など）をプルダウンで選ぶ"
    options = (
        Option("column", "対象の列", "column"),
        Option("method", "メソッド (Series.str.~)", "choice", default=_label("replace"),
               choices=LABELS),
        Option("pat", "pat (探す文字・正規表現)", "text", default="", show_if=_show_if("pat"),
               help="split の pat が空欄なら空白で区切ります"),
        Option("repl", "repl (置き換える文字)", "text", default="", show_if=_show_if("repl")),
        Option("sub", "sub (探す文字)", "text", default="", show_if=_show_if("sub")),
        Option("sep", "sep (区切りの文字)", "text", default="|", show_if=_show_if("sep")),
        Option("to_strip", "to_strip (消す文字。空=空白)", "text", default="",
               show_if=_show_if("to_strip")),
        Option("prefix", "prefix (先頭の文字)", "text", default="", show_if=_show_if("prefix")),
        Option("suffix", "suffix (末尾の文字)", "text", default="", show_if=_show_if("suffix")),
        Option("n", "n (最大の回数・分割数。-1=全部)", "int", default=-1, minimum=-1,
               maximum=10_000, show_if=_show_if("n")),
        Option("i", "i (何文字目。0=先頭, -1=最後)", "int", default=0, minimum=-10_000,
               maximum=10_000, show_if=_show_if("i")),
        Option("start", "start (開始位置。空=先頭)", "text", default="", show_if=_show_if("start")),
        Option("stop", "stop (終了位置。空=最後)", "text", default="", show_if=_show_if("stop")),
        Option("step", "step (飛ばす数。空=1)", "text", default="", show_if=_show_if("step")),
        Option("end", "end (探す範囲の終わり。空=最後)", "text", default="",
               show_if=_show_if("end")),
        Option("width", "width (幅・文字数)", "int", default=10, minimum=0, maximum=10_000,
               show_if=_show_if("width")),
        Option("side", "side (埋める側)", "choice", default="left",
               choices=["left", "right", "both"], show_if=_show_if("side")),
        Option("fillchar", "fillchar (埋める文字)", "text", default=" ",
               show_if=_show_if("fillchar")),
        Option("repeats", "repeats (回数)", "int", default=2, minimum=0, maximum=1000,
               show_if=_show_if("repeats")),
        Option("form", "form (正規化の形)", "choice", default="NFKC",
               choices=["NFKC", "NFC", "NFKD", "NFD"], show_if=_show_if("form")),
        Option("case", "case (大文字・小文字を区別)", "bool", default=True,
               show_if=_show_if("case")),
        Option("regex", "regex (pat を正規表現として使う)", "bool", default=False,
               show_if=_show_if("regex")),
        Option("na", "na (空欄のときの結果)", "choice", default=list(NA_CHOICES)[0],
               choices=list(NA_CHOICES), show_if=_show_if("na")),
        Option("name", "結果の列名 (空=列名_メソッド。対象の列名にすると上書き)", "text",
               default=""),
    )

    # ---- 引数を組み立てる（apply と code で共通） ----
    @staticmethod
    def method(opts: dict[str, Any]) -> str:
        m = opts.get("method") or _label("replace")
        m = BY_LABEL.get(m, m)
        if m not in METHODS:
            raise ValueError(f"文字列のメソッド「{m}」はありません")
        return m

    def call_args(self, opts: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        m = self.method(opts)
        kw: dict[str, Any] = {}
        for p in METHODS[m][1]:
            kind = PARAMS[p]
            v = opts.get(p)
            if kind == "text":
                v = "" if v is None else str(v)
                if p == "to_strip":
                    if v:
                        kw[p] = v
                    continue
                if p == "pat" and m in ("split", "rsplit") and v == "":
                    continue          # 空白で区切る
                if p in ("pat", "sub", "sep") and v == "" and m not in ("replace",):
                    raise ValueError(f"{p} を入力してください")
                if p == "fillchar" and len(v) != 1:
                    raise ValueError("fillchar は1文字にしてください")
                if p == "pat" and m == "replace" and v == "":
                    raise ValueError("pat（探す文字）を入力してください")
                kw[p] = v
            elif kind == "int":
                kw[p] = int(v if v not in (None, "") else
                            next(o.default for o in self.options if o.key == p))
            elif kind == "int?":
                s = str(v if v is not None else "").strip()
                if s:
                    try:
                        kw[p] = int(s)
                    except ValueError:
                        raise ValueError(f"{p} は整数で入力してください（今: {s}）") from None
            elif kind == "bool":
                kw[p] = bool(v if v is not None else
                             next(o.default for o in self.options if o.key == p))
            elif p == "na":
                kw[p] = NA_CHOICES.get(v, False) if v is not None else False
            else:   # choice
                kw[p] = v or next(o.default for o in self.options if o.key == p)
        if m == "extract":
            kw["expand"] = True
            kw.setdefault("flags", 0)
            if not kw.pop("case", True):
                import re
                kw["flags"] = int(re.IGNORECASE)
            if kw["flags"] == 0:
                kw.pop("flags")
        if m in ("split", "rsplit"):
            kw["expand"] = True
        if m in ("partition", "rpartition"):
            kw["expand"] = True
        return m, kw

    def _target(self, opts, df=None) -> tuple[str, str]:
        self.require(opts, "column")
        col = opts["column"]
        if df is not None and col not in df.columns:
            raise ValueError(f"列「{col}」がありません")
        m = self.method(opts)
        name = str(opts.get("name") or "").strip() or f"{col}_{m}"
        return col, name

    def apply(self, df, opts, *others):
        col, name = self._target(opts, df)
        m, kw = self.call_args(opts)
        res = getattr(df[col].astype("string").str, m)(**kw)
        df = df.copy()
        if isinstance(res, pd.DataFrame):
            for c in res.columns:
                df[f"{name}_{c}"] = res[c]
        else:
            df[name] = res
        return df

    def code(self, opts, df=None, others=()):
        col, name = self._target(opts)
        m, kw = self.call_args(opts)
        args = ", ".join(f"{k}={py(v)}" for k, v in kw.items())
        call = f"df[{py(col)}].astype('string').str.{m}({args})"
        if METHODS[m][2]:
            return (f"res = {call}\n"
                    f"for c in res.columns:\n    df[f'{{{py(name)}}}_{{c}}'] = res[c]")
        return f"df[{py(name)}] = {call}"
