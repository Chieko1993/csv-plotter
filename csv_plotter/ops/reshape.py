"""変形: melt, pivot"""
from __future__ import annotations

from csv_plotter.ops import register
from csv_plotter.ops.base import FLAT_CODE, Operation, flat_table
from csv_plotter.options import Option

CAT = "変形"


@register
class Melt(Operation):
    key = "melt"
    category = CAT
    order = 10
    summary = "横長 → 縦長（複数の列を「列名」と「値」の2列にまとめる）"
    options = (
        Option("id_vars", "id_vars (そのまま残す列)", "columns"),
        Option("value_vars", "value_vars (まとめる列, 空=残り全部)", "columns"),
        Option("var_name", "var_name", "text", default="variable"),
        Option("value_name", "value_name", "text", default="value"),
    )

    def kwargs(self, df, opts):
        kw = {"var_name": opts.get("var_name") or "variable",
              "value_name": opts.get("value_name") or "value"}
        if opts.get("id_vars"):
            kw["id_vars"] = list(opts["id_vars"])
        if opts.get("value_vars"):
            kw["value_vars"] = list(opts["value_vars"])
        return kw


@register
class Pivot(Operation):
    key = "pivot"
    category = CAT
    order = 20
    summary = "縦長 → 横長（同じ組み合わせが重複すると失敗。その時は pivot_table）"
    options = (
        Option("index", "index (行にする列)", "column"),
        Option("columns", "columns (列にする列)", "column"),
        Option("values", "values (値の列)", "column", optional=True),
    )

    def kwargs(self, df, opts):
        self.require(opts, "index", "columns")
        kw = {"index": opts["index"], "columns": opts["columns"]}
        if opts.get("values"):
            kw["values"] = opts["values"]
        return kw

    def apply(self, df, opts, *others):
        return flat_table(super().apply(df, opts, *others))

    def code(self, opts, df=None, others=()):
        return super().code(opts, df, others) + "\n" + FLAT_CODE
