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
        Option("on", "on (キーの列名, カンマ区切り)", "text", default=""),
        Option("suffixes", "suffixes (同名の列の末尾, カンマ区切り)", "text",
               default="_x, _y"),
    )

    def _kw(self, opts):
        self.require(opts, "on")
        suf = [str(s) for s in split_list(opts.get("suffixes", "_x, _y"))] or ["_x", "_y"]
        return {"how": opts.get("how", "inner"),
                "on": [str(c) for c in split_list(opts["on"])], "suffixes": suf[:2]}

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
    )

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
        return pd.concat([df, others[0]], axis=0,
                         ignore_index=bool(opts.get("ignore_index", True)))

    def code(self, opts, df=None, others=()):
        other = others[0] if others else "other"
        if int(opts.get("axis", 0)) == 1:
            ri = ".reset_index(drop=True)" if opts.get("ignore_index", True) else ""
            return (f"b = {other}{ri}\n"
                    f"b = b.rename(columns={{c: f'{{c}}_2' for c in b.columns if c in df.columns}})\n"
                    f"df = pd.concat([df{ri}, b], axis=1)")
        return (f"df = pd.concat([df, {other}], axis=0, "
                f"ignore_index={bool(opts.get('ignore_index', True))})")
