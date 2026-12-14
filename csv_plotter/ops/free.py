"""自由記述: GUI にない pandas 操作を式で書く（逃げ道）。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation
from csv_plotter.options import Option


@register
class Expression(Operation):
    key = "expression"
    category = "自由記述"
    order = 10
    doc = "pandas.DataFrame"
    summary = "df を使った pandas の式を書く。結果が新しい df になります"
    options = (Option("expr", "df =", "text", default="df",
                      help="例: df[df['温度'] > 20].groupby('条件').mean()\n"
                           "使える名前: df, pd, np"),)

    def apply(self, df, opts, *others):
        self.require(opts, "expr")
        out = eval(opts["expr"], {"__builtins__": {}}, {"df": df, "pd": pd, "np": np})  # noqa: S307
        if isinstance(out, pd.Series):
            out = out.to_frame()
        if not isinstance(out, pd.DataFrame):
            out = pd.DataFrame({"結果": [out]})
        return out

    def code(self, opts, df=None, others=()):
        return f"df = {opts.get('expr', 'df')}"
