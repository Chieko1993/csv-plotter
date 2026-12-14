"""列・行どうしの演算: assign（2つの列や値の計算・文字列結合）, aggregate（行ごとに複数列を集計）,
str.cat（複数の列を文字列にしてつなぐ）"""
from __future__ import annotations

import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, py
from csv_plotter.options import Option

CAT = "列・行の演算"
OPERATORS = ["+", "-", "*", "/", "//", "%", "**", "==", "!=", ">", ">=", "<", "<="]
STR_OK = {"+", "==", "!="}


def _value(text: str):
    """右側の定数: 数値に見えれば数値、そうでなければ文字列。"""
    t = str(text).strip()
    try:
        f = float(t)
        return int(f) if f.is_integer() and "." not in t and "e" not in t.lower() else f
    except ValueError:
        return t


@register
class Assign(Operation):
    key = "assign"
    category = CAT
    order = 10
    summary = "列どうし・列と値を計算して新しい列に（数値も文字列もOK。文字列にして結合も）"
    options = (
        Option("left", "left (左の列)", "column", default="first"),
        Option("operator", "演算子", "choice", default="+", choices=OPERATORS),
        Option("right", "right (右の列, なし=下の値を使う)", "column", optional=True),
        Option("value", "value (右が列でないときの値)", "text", default="",
               help="数値に見えれば数値、それ以外は文字列として使います"),
        Option("astype_str", "astype(str) (両方を文字列にしてから計算 = 文字列の結合)", "bool",
               default=False),
        Option("sep", "sep (文字列結合のときの区切り, 例: _ )", "text", default=""),
        Option("shift", "shift (右側を何行ずらすか。1=1行前の値と計算)", "int", default=0,
               minimum=-10**6, maximum=10**6, group="細かい設定"),
        Option("name", "新しい列名 (空=自動)", "text", default=""),
    )

    def _parts(self, df, opts):
        self.require(opts, "left")
        op = opts.get("operator", "+")
        if op not in OPERATORS:
            raise ValueError(f"演算子 {op} は使えません")
        as_str = bool(opts.get("astype_str"))
        right = opts.get("right") or None
        if right is None and str(opts.get("value", "")).strip() == "" and not as_str:
            raise ValueError("right の列か value を入れてください")
        if as_str and op not in STR_OK:
            raise ValueError(f"文字列どうしでは {op} は使えません（+ で結合、== / != で比較）")
        name = str(opts.get("name") or "").strip()
        if not name:
            name = f"{opts['left']}{op}{right if right else opts.get('value', '')}"
        return op, as_str, right, name

    def apply(self, df, opts, *others):
        op, as_str, right, name = self._parts(df, opts)
        a = df[opts["left"]]
        b = df[right] if right else (str(opts.get("value", "")) if as_str
                                     else _value(opts.get("value", "")))
        if as_str:
            a = a.astype(str)
            if right:
                b = b.astype(str)
        if isinstance(b, pd.Series) and int(opts.get("shift", 0) or 0):
            b = b.shift(int(opts["shift"]))
        if as_str and op == "+" and opts.get("sep"):
            a = a + str(opts["sep"])
        df = df.copy()
        df[name] = eval(f"a {op} b", {}, {"a": a, "b": b})  # noqa: S307  op は一覧から選んだもの
        return df

    def code(self, opts, df=None, others=()):
        op, as_str, right, name = self._parts(df, opts)
        a = f"df[{py(opts['left'])}]"
        if right:
            b = f"df[{py(right)}]"
            if as_str:
                b += ".astype(str)"
            if int(opts.get("shift", 0) or 0):
                b += f".shift({int(opts['shift'])})"
        else:
            b = py(str(opts.get("value", "")) if as_str else _value(opts.get("value", "")))
        if as_str:
            a += ".astype(str)"
            if op == "+" and opts.get("sep"):
                a += f" + {py(str(opts['sep']))}"
        return f"df[{py(name)}] = {a} {op} {b}"


ROW_FUNCS = ["sum", "mean", "median", "min", "max", "std", "var", "prod", "count"]


@register
class Aggregate(Operation):
    key = "aggregate"
    category = CAT
    order = 20
    doc = "pandas.DataFrame.aggregate"
    summary = "行ごとに、選んだ複数の列を集計して新しい列に（axis=1。例: 3回の測定の平均）"
    options = (
        Option("columns", "対象の列", "columns", default="first", numeric_only=True),
        Option("func", "func (集計方法)", "choice", default="sum", choices=ROW_FUNCS),
        Option("skipna", "skipna (空欄を無視)", "bool", default=True),
        Option("name", "新しい列名 (空=自動)", "text", default=""),
    )

    def _parts(self, opts):
        self.require(opts, "columns")
        func = opts.get("func", "sum")
        if func not in ROW_FUNCS:
            raise ValueError(f"func {func} は使えません")
        name = str(opts.get("name") or "").strip() or f"{func}_" + "_".join(map(str, opts["columns"]))
        kw = {"axis": 1}
        if func != "count":
            kw["skipna"] = bool(opts.get("skipna", True))
        return list(opts["columns"]), func, kw, name

    def apply(self, df, opts, *others):
        cols, func, kw, name = self._parts(opts)
        df = df.copy()
        df[name] = getattr(df[cols], func)(**kw)
        return df

    def code(self, opts, df=None, others=()):
        cols, func, kw, name = self._parts(opts)
        args = ", ".join(f"{k}={py(v)}" for k, v in kw.items())
        return f"df[{py(name)}] = df[{py(cols)}].{func}({args})"


@register
class StrCat(Operation):
    key = "str.cat"
    category = CAT
    order = 30
    doc = "pandas.Series.str.cat"
    summary = "複数の列を文字列にして1つにつなぐ（例: 年_月_日 → 2026_12_14）"
    options = (
        Option("columns", "つなぐ列 (上から順に)", "columns", default="first"),
        Option("sep", "sep (区切り)", "text", default="_"),
        Option("na_rep", "na_rep (空欄の代わりの文字, 空=結果も空欄)", "text", default=""),
        Option("name", "新しい列名 (空=自動)", "text", default=""),
    )

    def _parts(self, opts):
        self.require(opts, "columns")
        cols = list(opts["columns"])
        sep = str(opts.get("sep", ""))
        name = str(opts.get("name") or "").strip() or (sep or "+").join(map(str, cols))
        kw = {"sep": sep}
        if str(opts.get("na_rep", "")):
            kw["na_rep"] = str(opts["na_rep"])
        return cols, kw, name

    def apply(self, df, opts, *others):
        cols, kw, name = self._parts(opts)
        df = df.copy()
        s = df[cols].astype("string")
        df[name] = s[cols[0]].str.cat([s[c] for c in cols[1:]], **kw) if len(cols) > 1 \
            else s[cols[0]]
        return df

    def code(self, opts, df=None, others=()):
        cols, kw, name = self._parts(opts)
        args = ", ".join(f"{k}={py(v)}" for k, v in kw.items())
        if len(cols) == 1:
            return f"df[{py(name)}] = df[{py(cols[0])}].astype('string')"
        return (f"s = df[{py(cols)}].astype('string')\n"
                f"df[{py(name)}] = s[{py(cols[0])}].str.cat("
                f"[s[c] for c in {py(cols[1:])}], {args})")
