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
        Option("thresh", "thresh (空欄でない値がこの数未満なら削除, 0=使わない。how より優先)",
               "int", default=0, minimum=0, maximum=10**7, group="細かい設定"),
        Option("ignore_index", "ignore_index (行番号を振り直す)", "bool", default=False,
               group="細かい設定"),
    )

    def kwargs(self, df, opts):
        kw = {"axis": opts.get("axis", "index")}
        if int(opts.get("thresh", 0) or 0):
            kw["thresh"] = int(opts["thresh"])
        else:
            kw["how"] = opts.get("how", "any")
        if opts.get("subset") and kw["axis"] == "index":
            kw["subset"] = list(opts["subset"])
        if opts.get("ignore_index"):
            kw["ignore_index"] = True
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
    options = (
        Option("limit", "limit (続けて埋める最大の数, 0=制限なし)", "int", default=0,
               minimum=0, maximum=10**7),
        Option("limit_area", "limit_area (inside=値に挟まれた空欄だけ / outside=端だけ)",
               "choice", default="(なし)", choices=["(なし)", "inside", "outside"]),
    )

    def kwargs(self, df, opts):
        kw = {}
        if int(opts.get("limit", 0) or 0):
            kw["limit"] = int(opts["limit"])
        if opts.get("limit_area") in ("inside", "outside"):
            kw["limit_area"] = opts["limit_area"]
        return kw


@register
class BFill(Operation):
    key = "bfill"
    category = CAT
    order = 22
    summary = "空欄を1つ下の値で埋める"
    options = FFill.options
    kwargs = FFill.kwargs


@register
class Interpolate(Operation):
    key = "interpolate"
    category = CAT
    order = 23
    summary = "空欄を前後の値から補間（数値の列）"
    options = (Option("method", "method", "choice", default="linear",
                      choices=["linear", "index", "values", "pad"]),
               Option("limit_direction", "limit_direction", "choice", default="forward",
                      choices=["forward", "backward", "both"]),
               Option("limit", "limit (続けて補間する最大の数, 0=制限なし)", "int", default=0,
                      minimum=0, maximum=10**7, group="細かい設定"),
               Option("limit_area", "limit_area (inside=値に挟まれた空欄だけ / outside=端だけ)",
                      "choice", default="(なし)", choices=["(なし)", "inside", "outside"],
                      group="細かい設定"))

    def kwargs(self, df, opts):
        kw = {"method": opts.get("method", "linear"),
              "limit_direction": opts.get("limit_direction", "forward")}
        if int(opts.get("limit", 0) or 0):
            kw["limit"] = int(opts["limit"])
        if opts.get("limit_area") in ("inside", "outside"):
            kw["limit_area"] = opts["limit_area"]
        return kw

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
        Option("ignore_index", "ignore_index (行番号を振り直す)", "bool", default=False,
               group="細かい設定"),
    )

    def kwargs(self, df, opts):
        keep = opts.get("keep", "first")
        kw = {"keep": False if keep == "False" else keep}
        if opts.get("subset"):
            kw["subset"] = list(opts["subset"])
        if opts.get("ignore_index"):
            kw["ignore_index"] = True
        return kw
