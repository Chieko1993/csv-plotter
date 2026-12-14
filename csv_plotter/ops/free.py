"""自由記述: GUI にない pandas 操作を式で書く（逃げ道）。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation
from csv_plotter.options import Option

import builtins as _b

#: 式の中で使える Python の組み込み関数（ファイル操作や import などの危ないものは入れない）
SAFE_BUILTINS = {k: getattr(_b, k) for k in (
    "str", "int", "float", "bool", "complex", "len", "round", "abs", "min", "max", "sum",
    "range", "list", "dict", "tuple", "set", "frozenset", "sorted", "reversed", "enumerate",
    "zip", "map", "filter", "any", "all", "isinstance", "slice", "pow", "divmod", "repr",
    "format", "chr", "ord", "True", "False", "None")}


@register
class Expression(Operation):
    key = "expression"
    category = "自由記述"
    order = 10
    doc = "pandas.DataFrame"
    summary = "df を使った pandas の式を書く。結果が新しい df になります"
    options = (Option("expr", "df =", "text", default="df",
                      help="例: df[df['温度'] > 20].groupby('条件').mean()\n"
                           "使える名前: df, pd, np と str, int, float, len, round など"),)

    def apply(self, df, opts, *others):
        self.require(opts, "expr")
        out = eval(opts["expr"], {"__builtins__": SAFE_BUILTINS},  # noqa: S307
                   {"df": df, "pd": pd, "np": np})  # noqa: S307
        if isinstance(out, pd.Series):
            out = out.to_frame()
        if not isinstance(out, pd.DataFrame):
            out = pd.DataFrame({"結果": [out]})
        return out

    def code(self, opts, df=None, others=()):
        return f"df = {opts.get('expr', 'df')}"
