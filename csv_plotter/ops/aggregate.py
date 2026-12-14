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
        Option("sort", "sort (グループ名で並べ替える)", "bool", default=True,
               group="細かい設定"),
        Option("observed", "observed (カテゴリ型で、データにない組み合わせを出さない)", "bool",
               default=True, group="細かい設定"),
    )

    def _gb(self, df, opts):
        self.require(opts, "by")
        return dict(by=list(opts["by"]), as_index=bool(opts.get("as_index", False)),
                    dropna=bool(opts.get("dropna", True)), sort=bool(opts.get("sort", True)),
                    observed=bool(opts.get("observed", True)))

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
        args = ", ".join(f"{k}={py(v)}" for k, v in gb.items())
        return f"df = df.groupby({args}){sel}{tail}"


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
                      choices=["number", "all", "object"]),
               Option("percentiles", "percentiles (分位点, カンマ区切り 0〜1)", "text",
                      default="0.25, 0.5, 0.75"))

    def kwargs(self, df, opts):
        inc = opts.get("include", "number")
        kw = {"include": inc if inc in ("all", "object") else "number"}
        txt = str(opts.get("percentiles") or "").strip()
        if txt and txt.replace(" ", "") != "0.25,0.5,0.75":
            try:
                ps = [float(t) for t in txt.split(",") if t.strip()]
            except ValueError:
                raise ValueError("percentiles は 0〜1 の数をカンマ区切りで入れてください") from None
            if any(not 0 <= p <= 1 for p in ps):
                raise ValueError("percentiles は 0〜1 の数です（例: 0.1, 0.9）")
            kw["percentiles"] = ps
        return kw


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
        Option("ascending", "ascending (少ない順にする)", "bool", default=False),
    )

    def kwargs(self, df, opts):
        self.require(opts, "subset")
        return {"subset": list(opts["subset"]), "normalize": bool(opts.get("normalize")),
                "sort": bool(opts.get("sort", True)),
                "ascending": bool(opts.get("ascending", False)),
                "dropna": bool(opts.get("dropna", True))}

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
                      choices=["pearson", "spearman", "kendall"]),
               Option("min_periods", "min_periods (計算に必要な最小の組数)", "int", default=1,
                      minimum=1, maximum=10**7))

    def kwargs(self, df, opts):
        return {"method": opts.get("method", "pearson"),
                "min_periods": int(opts.get("min_periods", 1) or 1), "numeric_only": True}


@register
class Cov(Operation):
    key = "cov"
    category = CAT
    order = 51
    summary = "共分散の表"
    options = (Option("min_periods", "min_periods (計算に必要な最小の組数, 0=指定なし)", "int",
                      default=0, minimum=0, maximum=10**7),
               Option("ddof", "ddof (自由度。1=不偏, 0=標本)", "int", default=1, minimum=0,
                      maximum=10))

    def kwargs(self, df, opts):
        kw = {"ddof": int(opts.get("ddof", 1))}
        if int(opts.get("min_periods", 0) or 0):
            kw["min_periods"] = int(opts["min_periods"])
        return kw

    # 日時の列があると numeric_only=True でも失敗するので、数値の列だけにしてから計算する
    def apply(self, df, opts, *others):
        return df.select_dtypes("number").cov(**self.kwargs(df, opts))

    def code(self, opts, df=None, others=()):
        args = ", ".join(f"{k}={py(v)}" for k, v in self.kwargs(df, opts).items())
        return f"df = df.select_dtypes('number').cov({args})"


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
               choices=["mean", "sum", "count", "min", "max", "median", "std", "var",
                        "first", "last", "nunique", "size"]),
        Option("fill_value", "fill_value (組み合わせがない所に入れる値, 空=空欄)", "text",
               default="", group="細かい設定"),
        Option("margins", "margins (合計の行・列を付ける)", "bool", default=False,
               group="細かい設定"),
        Option("margins_name", "margins_name (合計の名前)", "text", default="All",
               group="細かい設定"),
        Option("dropna", "dropna (全部空欄の列を出さない)", "bool", default=True,
               group="細かい設定"),
        Option("sort", "sort (並べ替える)", "bool", default=True, group="細かい設定"),
    )

    def kwargs(self, df, opts):
        self.require(opts, "index")
        kw = {"index": opts["index"], "aggfunc": opts.get("aggfunc", "mean")}
        fv = str(opts.get("fill_value") or "").strip()
        if fv:
            try:
                kw["fill_value"] = float(fv)
            except ValueError:
                raise ValueError("fill_value は数値を入れてください") from None
        if opts.get("margins"):
            kw["margins"] = True
            kw["margins_name"] = str(opts.get("margins_name") or "All")
        if not opts.get("dropna", True):
            kw["dropna"] = False
        if not opts.get("sort", True):
            kw["sort"] = False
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


RESAMPLE_FUNCS = ["mean", "median", "sum", "min", "max", "first", "last", "count", "std"]


@register
class Resample(Operation):
    key = "resample"
    category = CAT
    order = 25
    summary = "時刻の列で一定の間隔（1分ごと、1時間ごと…）にまとめて集計"
    options = (
        Option("on", "on (日時の列)", "column"),
        Option("rule", "rule (間隔。例: 10s, 1min, 15min, 1h, 1D)", "text", default="1min"),
        Option("func", "集計", "choice", default="mean", choices=RESAMPLE_FUNCS),
        Option("closed", "closed (区間のどちらの端を含むか)", "choice", default="left",
               choices=["left", "right"], group="細かい設定"),
        Option("label", "label (時刻の表示を区間のどちらの端に)", "choice", default="left",
               choices=["left", "right"], group="細かい設定"),
        Option("dropna", "空の区間 (データなし) の行を消す", "bool", default=False),
    )

    def _parts(self, opts, df=None):
        self.require(opts, "on", "rule")
        on, rule = opts["on"], str(opts["rule"]).strip()
        try:
            pd.tseries.frequencies.to_offset(rule)
        except ValueError:
            raise ValueError(f"rule「{rule}」が読めません（例: 10s, 1min, 1h, 1D）") from None
        if df is not None and not pd.api.types.is_datetime64_any_dtype(df[on]):
            raise ValueError(f"「{on}」は日時の列ではありません（to_datetime で日時にしてください）")
        f = opts.get("func", "mean")
        kw = {"on": on}
        for k in ("closed", "label"):
            if opts.get(k, "left") != "left":
                kw[k] = opts[k]
        num = "numeric_only=True" if f in ("mean", "median", "sum", "std") else ""
        return rule, kw, f, num

    def apply(self, df, opts, *others):
        rule, kw, f, num = self._parts(opts, df)
        if df.empty:
            raise ValueError("データが 0 行です")
        r = df.resample(rule, **kw)
        out = getattr(r, f)(numeric_only=True) if num else getattr(r, f)()
        if opts.get("dropna"):
            out = out.dropna(how="all")
        return out.reset_index()

    def code(self, opts, df=None, others=()):
        rule, kw, f, num = self._parts(opts)
        args = ", ".join(f"{k}={py(v)}" for k, v in kw.items())
        tail = ".dropna(how='all')" if opts.get("dropna") else ""
        return f"df = df.resample({py(rule)}, {args}).{f}({num}){tail}.reset_index()"
