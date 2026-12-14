"""結合: merge, concat（2つのノードの出力を組み合わせる）"""
from __future__ import annotations

import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, py, split_list
from csv_plotter.options import Option

CAT = "結合"


@register
class Merge(Operation):
    key = "merge"
    category = CAT
    order = 10
    n_inputs = 2
    input_names = ("left", "right")
    summary = "2つのデータを共通の列（キー）で横に結合"
    options = (
        Option("how", "how", "choice", default="inner",
               choices=["inner", "left", "right", "outer"]),
        Option("on", "on (キーの列名, カンマ区切り。左右で同じ名前のとき)", "text", default=""),
        Option("left_on", "left_on (左のキー, on の代わりに。カンマ区切り)", "text",
               default="", group="細かい設定"),
        Option("right_on", "right_on (右のキー, カンマ区切り)", "text", default="",
               group="細かい設定"),
        Option("suffixes", "suffixes (同名の列の末尾, カンマ区切り)", "text",
               default="_x, _y"),
        Option("indicator", "indicator (どちらにあった行かを _merge 列に出す)", "bool",
               default=False, group="細かい設定"),
        Option("validate", "validate (キーの対応を確かめる)", "choice", default="(なし)",
               choices=["(なし)", "one_to_one", "one_to_many", "many_to_one", "many_to_many"],
               group="細かい設定"),
        Option("sort", "sort (キーで並べ替える)", "bool", default=False, group="細かい設定"),
    )

    def _kw(self, opts):
        def names(k):
            return [str(c) for c in split_list(opts.get(k) or "")]
        suf = [str(s) for s in split_list(opts.get("suffixes", "_x, _y"))] or ["_x", "_y"]
        kw = {"how": opts.get("how", "inner")}
        if names("left_on") or names("right_on"):
            if len(names("left_on")) != len(names("right_on")) or not names("left_on"):
                raise ValueError("left_on と right_on は同じ数だけ入れてください")
            kw["left_on"], kw["right_on"] = names("left_on"), names("right_on")
        else:
            self.require(opts, "on")
            kw["on"] = names("on")
        kw["suffixes"] = suf[:2]
        if opts.get("indicator"):
            kw["indicator"] = True
        if opts.get("validate") not in (None, "", "(なし)"):
            kw["validate"] = opts["validate"]
        if opts.get("sort"):
            kw["sort"] = True
        return kw

    def apply(self, df, opts, *others):
        if not others or others[0] is None:
            raise ValueError("right の入力をつないでください")
        return df.merge(others[0], **self._kw(opts))

    def code(self, opts, df=None, others=()):
        right = others[0] if others else "right"
        args = ", ".join(f"{k}={py(v)}" for k, v in self._kw(opts).items())
        return f"df = df.merge({right}, {args})"


@register
class Concat(Operation):
    key = "concat"
    category = CAT
    order = 20
    n_inputs = 2
    input_names = ("objs[0]", "objs[1]")
    doc = "pandas.concat"
    summary = "2つのデータを縦（axis=0）または横（axis=1）につなげる"
    options = (
        Option("axis", "axis (0=縦につなぐ / 1=横に並べる)", "choice", default=0,
               choices=[0, 1]),
        Option("ignore_index", "ignore_index (行番号を振り直す)", "bool", default=True),
        Option("join", "join (縦のとき: outer=列を全部残す / inner=共通の列だけ)", "choice",
               default="outer", choices=["outer", "inner"]),
        Option("keys", "keys (どちらから来た行かの印, カンマ区切り2つ。縦のとき)", "text",
               default="", group="細かい設定"),
    )

    def _extra(self, opts):
        kw = {}
        if opts.get("join", "outer") == "inner":
            kw["join"] = "inner"
        keys = [str(k) for k in split_list(opts.get("keys") or "")]
        if keys:
            if len(keys) != 2:
                raise ValueError("keys は2つ入れてください（例: 前半, 後半）")
            kw["keys"] = keys
        return kw

    def apply(self, df, opts, *others):
        if not others or others[0] is None:
            raise ValueError("2つ目の入力をつないでください")
        axis = int(opts.get("axis", 0))
        if axis == 1:
            # 横に並べるときは列名を残す（ignore_index は列名を番号にしてしまうため使わない）。
            # 行は位置で合わせ、同じ列名は _2 を付けて区別する
            a = df.reset_index(drop=True) if opts.get("ignore_index", True) else df
            b = others[0].reset_index(drop=True) if opts.get("ignore_index", True) else others[0]
            b = b.rename(columns={c: f"{c}_2" for c in b.columns if c in a.columns})
            return pd.concat([a, b], axis=1)
        kw = self._extra(opts)
        if "keys" in kw:  # 印を付けるときは「どこから来たか」を普通の列に戻す
            out = pd.concat([df, others[0]], axis=0, **kw)
            out = out.reset_index(level=0, names="keys")
            return out.reset_index(drop=True) if opts.get("ignore_index", True) else out
        return pd.concat([df, others[0]], axis=0,
                         ignore_index=bool(opts.get("ignore_index", True)), **kw)

    def code(self, opts, df=None, others=()):
        other = others[0] if others else "other"
        if int(opts.get("axis", 0)) == 1:
            ri = ".reset_index(drop=True)" if opts.get("ignore_index", True) else ""
            return (f"b = {other}{ri}\n"
                    f"b = b.rename(columns={{c: f'{{c}}_2' for c in b.columns if c in df.columns}})\n"
                    f"df = pd.concat([df{ri}, b], axis=1)")
        kw = self._extra(opts)
        extra = "".join(f", {k}={py(v)}" for k, v in kw.items())
        if "keys" in kw:
            tail = "\ndf = df.reset_index(drop=True)" if opts.get("ignore_index", True) else ""
            return (f"df = pd.concat([df, {other}], axis=0{extra})\n"
                    f"df = df.reset_index(level=0, names='keys'){tail}")
        return (f"df = pd.concat([df, {other}], axis=0, "
                f"ignore_index={bool(opts.get('ignore_index', True))}{extra})")
