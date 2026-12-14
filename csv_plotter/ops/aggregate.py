"""集計: groupby, agg, describe, value_counts, corr, cov, pivot_table"""
from __future__ import annotations

import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import FLAT_CODE, Operation, flat_table, py
from csv_plotter.options import Option

CAT = "集計"
FUNCS = ["mean", "sum", "count", "min", "max", "median", "std", "var", "first",
         "last", "nunique", "size"]


@register
class GroupBy(Operation):
    key = "groupby"
    category = CAT
    order = 10
    summary = "条件ごとにまとめて集計（例: 条件ごとの平均）"
    options = (
        Option("by", "by (まとめる列)", "columns", default="first"),
        Option("columns", "集計する列 (空=全部)", "columns", numeric_only=True),
        Option("agg", "agg (集計方法)", "choice", default="mean", choices=FUNCS),
        Option("as_index", "as_index (まとめた列をインデックスに)", "bool", default=False),
        Option("dropna", "dropna (空欄のグループを除く)", "bool", default=True),
    )

    def _gb(self, df, opts):
        self.require(opts, "by")
        return dict(by=list(opts["by"]), as_index=bool(opts.get("as_index", False)),
                    dropna=bool(opts.get("dropna", True)))

    def apply(self, df, opts, *others):
        g = df.groupby(**self._gb(df, opts))
        cols = [c for c in (opts.get("columns") or []) if c not in opts["by"]]
        if cols:
            g = g[cols]
        func = opts.get("agg", "mean")
        if func == "size":
            out = g.size()
        else:
            out = g.agg(func, **self._extra(func, cols))
        return out.to_frame() if isinstance(out, pd.Series) else out

    @staticmethod
    def _extra(func, cols):
        if func in ("count", "size", "first", "last", "nunique") or cols:
            return {}
        return {"numeric_only": True}

    def code(self, opts, df=None, others=()):
        gb = self._gb(df, opts)
        cols = [c for c in (opts.get("columns") or []) if c not in gb["by"]]
        sel = f"[{py(cols)}]" if cols else ""
        func = opts.get("agg", "mean")
        extra = "".join(f", {k}={v}" for k, v in self._extra(func, cols).items())
        tail = ".size()" if func == "size" else f".agg({py(func)}{extra})"
        return (f"df = df.groupby(by={py(gb['by'])}, as_index={gb['as_index']}, "
                f"dropna={gb['dropna']}){sel}{tail}")


@register
class Agg(Operation):
    key = "agg"
    category = CAT
    order = 20
    summary = "列ごとに統計量を計算（複数選択可）"
    options = (
        Option("func", "func (統計量)", "multichoice", default=["mean", "max"],
               choices=[f for f in FUNCS if f != "size"]),
        Option("columns", "対象の列 (空=数値の列すべて)", "columns", numeric_only=True),
    )

    def apply(self, df, opts, *others):
        funcs = list(opts.get("func") or ["mean"])
        cols = list(opts.get("columns") or df.select_dtypes("number").columns)
        return df[cols].agg(funcs)

    def code(self, opts, df=None, others=()):
        funcs = list(opts.get("func") or ["mean"])
        cols = opts.get("columns")
        sel = f"[{py(list(cols))}]" if cols else ".select_dtypes('number')"
        return f"df = df{sel}.agg({py(funcs)})"


@register
class Describe(Operation):
    key = "describe"
    category = CAT
    order = 30
    summary = "基本統計量の一覧 (count, mean, std, min, 25%, 50%, 75%, max)"
    options = (Option("include", "include", "choice", default="number",
                      choices=["number", "all"]),)

    def kwargs(self, df, opts):
        inc = opts.get("include", "number")
        return {"include": "all" if inc == "all" else "number"}


@register
class ValueCounts(Operation):
    key = "value_counts"
    category = CAT
    order = 40
    summary = "値ごとの件数を数える"
    options = (
        Option("subset", "subset (数える列)", "columns", default="first"),
        Option("normalize", "normalize (割合にする)", "bool", default=False),
        Option("sort", "sort (多い順)", "bool", default=True),
        Option("dropna", "dropna (空欄を数えない)", "bool", default=True),
    )

    def kwargs(self, df, opts):
        self.require(opts, "subset")
        return {"subset": list(opts["subset"]), "normalize": bool(opts.get("normalize")),
                "sort": bool(opts.get("sort", True)), "dropna": bool(opts.get("dropna", True))}

    def apply(self, df, opts, *others):
        return df.value_counts(**self.kwargs(df, opts)).reset_index()

    def code(self, opts, df=None, others=()):
        return super().code(opts, df, others) + ".reset_index()"


@register
class Corr(Operation):
    key = "corr"
    category = CAT
    order = 50
    summary = "相関係数の表"
    options = (Option("method", "method", "choice", default="pearson",
                      choices=["pearson", "spearman", "kendall"]),)

    def kwargs(self, df, opts):
        return {"method": opts.get("method", "pearson"), "numeric_only": True}


@register
class Cov(Operation):
    key = "cov"
    category = CAT
    order = 51
    summary = "共分散の表"

    def kwargs(self, df, opts):
        return {"numeric_only": True}


@register
class PivotTable(Operation):
    key = "pivot_table"
    category = CAT
    order = 60
    summary = "クロス集計表（行 × 列 ごとに値を集計）"
    options = (
        Option("index", "index (行にする列)", "column"),
        Option("columns", "columns (列にする列)", "column", optional=True),
        Option("values", "values (集計する列)", "columns", numeric_only=True),
        Option("aggfunc", "aggfunc", "choice", default="mean",
               choices=["mean", "sum", "count", "min", "max", "median", "std"]),
    )

    def kwargs(self, df, opts):
        self.require(opts, "index")
        kw = {"index": opts["index"], "aggfunc": opts.get("aggfunc", "mean")}
        if opts.get("columns"):
            kw["columns"] = opts["columns"]
        if opts.get("values"):
            kw["values"] = list(opts["values"])
        return kw

    # 結果は「学年」などの見出しを普通の列に戻し、列名を1段にする（グラフで選べるように）
    def apply(self, df, opts, *others):
        return flat_table(super().apply(df, opts, *others))

    def code(self, opts, df=None, others=()):
        return super().code(opts, df, others) + "\n" + FLAT_CODE
