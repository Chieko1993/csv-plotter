"""列の操作: filter, drop, rename, eval, astype, round, ..."""
from __future__ import annotations

import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, py
from csv_plotter.options import Option

CAT = "列の操作"


@register
class Filter(Operation):
    key = "filter"
    category = CAT
    order = 10
    summary = "列を選ぶ（items: 列を指定 / like: 名前に含む / regex: 正規表現）"
    options = (
        Option("items", "items (残す列)", "columns"),
        Option("like", "like (列名に含む文字)", "text", default=""),
        Option("regex", "regex (列名の正規表現)", "text", default=""),
    )

    def kwargs(self, df, opts):
        if opts.get("items"):
            return {"items": list(opts["items"])}
        if opts.get("like"):
            return {"like": opts["like"]}
        if opts.get("regex"):
            return {"regex": opts["regex"]}
        raise ValueError("items / like / regex のどれかを指定してください")

    def apply(self, df, opts, *others):
        return df.filter(axis=1, **self.kwargs(df, opts))


@register
class Drop(Operation):
    key = "drop"
    category = CAT
    order = 11
    summary = "列を削除"
    options = (Option("columns", "columns (消す列)", "columns"),)

    def kwargs(self, df, opts):
        self.require(opts, "columns")
        return {"columns": list(opts["columns"])}


@register
class Rename(Operation):
    key = "rename"
    category = CAT
    order = 12
    summary = "列名を変更"
    options = (
        Option("column", "変更する列", "column"),
        Option("new", "新しい列名", "text", default=""),
    )

    def kwargs(self, df, opts):
        self.require(opts, "column", "new")
        return {"columns": {opts["column"]: opts["new"]}}


@register
class Eval(Operation):
    key = "eval"
    category = CAT
    order = 20
    summary = "計算した列を追加（例: 比 = `A` / `B`）"
    options = (Option("expr", "expr (新しい列 = 式)", "text", default="",
                      help="例: 差 = `温度` - `基準`   (列名はバッククォートで囲むと安全)"),)

    def kwargs(self, df, opts):
        self.require(opts, "expr")
        return {"expr": opts["expr"]}

    def apply(self, df, opts, *others):
        out = df.eval(**self.kwargs(df, opts))
        if isinstance(out, pd.Series):
            raise ValueError("「新しい列名 = 式」の形で書いてください")
        return out


@register
class AsType(Operation):
    key = "astype"
    category = CAT
    order = 30
    summary = "列の型を変換"
    options = (
        Option("columns", "変換する列", "columns", default="first"),
        Option("dtype", "dtype", "choice", default="float64",
               choices=["float64", "float32", "int64", "Int64", "string", "category",
                        "bool"]),
    )

    def kwargs(self, df, opts):
        self.require(opts, "columns")
        return {"dtype": {c: opts.get("dtype", "float64") for c in opts["columns"]}}


@register
class ToNumeric(Operation):
    key = "to_numeric"
    category = CAT
    order = 31
    doc = "pandas.to_numeric"
    summary = "文字の列を数値に（変換できない値は空欄に）"
    options = (Option("columns", "変換する列", "columns", default="first"),
               Option("errors", "errors", "choice", default="coerce",
                      choices=["coerce", "raise"]))

    def apply(self, df, opts, *others):
        self.require(opts, "columns")
        df = df.copy()
        for c in opts["columns"]:
            df[c] = pd.to_numeric(df[c], errors=opts.get("errors", "coerce"))
        return df

    def code(self, opts, df=None, others=()):
        cols = py(list(opts.get("columns") or []))
        return (f"df[{cols}] = df[{cols}].apply(pd.to_numeric, "
                f"errors={py(opts.get('errors', 'coerce'))})")


@register
class Round(Operation):
    key = "round"
    category = CAT
    order = 40
    summary = "小数点以下を丸める"
    options = (Option("decimals", "decimals (桁数)", "int", default=2, minimum=-10,
                      maximum=15),)

    def kwargs(self, df, opts):
        return {"decimals": int(opts.get("decimals", 2))}


@register
class Abs(Operation):
    key = "abs"
    category = CAT
    order = 41
    summary = "絶対値（数値の列だけ）"

    def apply(self, df, opts, *others):
        df = df.copy()
        num = df.select_dtypes("number").columns
        df[num] = df[num].abs()
        return df

    def code(self, opts, df=None, others=()):
        return "num = df.select_dtypes('number').columns\ndf[num] = df[num].abs()"


@register
class Clip(Operation):
    key = "clip"
    category = CAT
    order = 42
    summary = "値を下限〜上限に収める"
    options = (Option("lower", "lower (空=なし)", "text", default=""),
               Option("upper", "upper (空=なし)", "text", default=""))

    def kwargs(self, df, opts):
        def f(t):
            t = str(t).strip()
            return None if t == "" else float(t)
        return {"lower": f(opts.get("lower", "")), "upper": f(opts.get("upper", ""))}

    def apply(self, df, opts, *others):
        df = df.copy()
        num = df.select_dtypes("number").columns
        df[num] = df[num].clip(**self.kwargs(df, opts))
        return df


@register
class Transpose(Operation):
    key = "transpose"
    category = "変形"
    order = 90
    summary = "行と列を入れ替える (df.T)"
