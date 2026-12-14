"""欠損値・重複: dropna, fillna, ffill, bfill, interpolate, drop_duplicates"""
from __future__ import annotations

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, split_list
from csv_plotter.options import Option

CAT = "欠損値・重複"


@register
class DropNA(Operation):
    key = "dropna"
    category = CAT
    order = 10
    summary = "空欄のある行（または列）を削除"
    options = (
        Option("axis", "axis (index=行を消す / columns=列を消す)", "choice",
               default="index", choices=["index", "columns"]),
        Option("how", "how (any=1つでも空欄 / all=全部空欄)", "choice", default="any",
               choices=["any", "all"]),
        Option("subset", "subset (この列だけ見る, 空=全列)", "columns"),
    )

    def kwargs(self, df, opts):
        kw = {"axis": opts.get("axis", "index"), "how": opts.get("how", "any")}
        if opts.get("subset") and kw["axis"] == "index":
            kw["subset"] = list(opts["subset"])
        return kw


@register
class FillNA(Operation):
    key = "fillna"
    category = CAT
    order = 20
    summary = "空欄を値で埋める"
    options = (
        Option("value", "value (埋める値)", "text", default="0"),
        Option("columns", "対象の列 (空=全列)", "columns"),
    )

    def kwargs(self, df, opts):
        vals = split_list(opts.get("value", ""))
        if not vals:
            raise ValueError("value を入力してください")
        v = vals[0]
        if opts.get("columns"):
            return {"value": {c: v for c in opts["columns"]}}
        return {"value": v}


@register
class FFill(Operation):
    key = "ffill"
    category = CAT
    order = 21
    summary = "空欄を1つ上の値で埋める"


@register
class BFill(Operation):
    key = "bfill"
    category = CAT
    order = 22
    summary = "空欄を1つ下の値で埋める"


@register
class Interpolate(Operation):
    key = "interpolate"
    category = CAT
    order = 23
    summary = "空欄を前後の値から補間（数値の列）"
    options = (Option("method", "method", "choice", default="linear",
                      choices=["linear", "nearest", "index"]),
               Option("limit_direction", "limit_direction", "choice", default="forward",
                      choices=["forward", "backward", "both"]))

    def kwargs(self, df, opts):
        return {"method": opts.get("method", "linear"),
                "limit_direction": opts.get("limit_direction", "forward")}

    def apply(self, df, opts, *others):
        df = df.copy()
        num = df.select_dtypes("number").columns
        df[num] = df[num].interpolate(**self.kwargs(df, opts))
        return df

    def code(self, opts, df=None, others=()):
        args = ", ".join(f"{k}={v!r}" for k, v in self.kwargs(df, opts).items())
        return ("num = df.select_dtypes('number').columns\n"
                f"df[num] = df[num].interpolate({args})")


@register
class DropDuplicates(Operation):
    key = "drop_duplicates"
    category = CAT
    order = 30
    summary = "重複した行を削除"
    options = (
        Option("subset", "subset (この列で重複を判定, 空=全列)", "columns"),
        Option("keep", "keep (残す行)", "choice", default="first",
               choices=["first", "last", "False"]),
    )

    def kwargs(self, df, opts):
        keep = opts.get("keep", "first")
        kw = {"keep": False if keep == "False" else keep}
        if opts.get("subset"):
            kw["subset"] = list(opts["subset"])
        return kw
