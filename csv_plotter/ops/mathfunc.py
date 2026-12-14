"""数学関数（三角関数・対数・指数など）と、標準化・0〜1化。

numpy の関数名 (np.sin, np.log10 …) をそのまま使う。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, py
from csv_plotter.options import Option

TRIG = ("sin", "cos", "tan")
ARC = ("arcsin", "arccos", "arctan")
#: 関数 → 説明
FUNCS: dict[str, str] = {
    "sin": "正弦", "cos": "余弦", "tan": "正接",
    "arcsin": "逆正弦 (-1〜1 → 角度)", "arccos": "逆余弦 (-1〜1 → 角度)", "arctan": "逆正接 (→ 角度)",
    "sinh": "双曲線正弦", "cosh": "双曲線余弦", "tanh": "双曲線正接",
    "deg2rad": "度 → ラジアン", "rad2deg": "ラジアン → 度",
    "log": "自然対数 ln", "log10": "常用対数 log10", "log2": "log2",
    "log1p": "log(1+x)（0 に近い値も正確）", "exp": "e の x 乗", "expm1": "e^x - 1",
    "power": "x の p 乗", "sqrt": "平方根", "cbrt": "立方根", "square": "2乗",
    "reciprocal": "逆数 1/x", "sign": "符号 (-1, 0, 1)",
    "floor": "切り捨て", "ceil": "切り上げ", "trunc": "0 の方へ切り捨て",
}
LABELS = {f"{k} : {v}": k for k, v in FUNCS.items()}
UNITS = ["度 (°)", "ラジアン"]


def _func(opts) -> str:
    f = opts.get("func") or next(iter(LABELS))
    f = LABELS.get(f, f)
    if f not in FUNCS:
        raise ValueError(f"関数「{f}」はありません")
    return f


@register
class NumpyFunc(Operation):
    key = "np"
    category = "列・行の演算"
    order = 40
    doc = "numpy"
    summary = "三角関数・対数・指数・平方根などを列に使う（np.sin, np.log10 …）"
    options = (
        Option("columns", "対象の列", "columns", default="first", numeric_only=True),
        Option("func", "関数 (numpy)", "choice", default=next(iter(LABELS)), choices=list(LABELS)),
        Option("unit", "角度の単位", "choice", default=UNITS[0], choices=UNITS,
               show_if=("func", tuple(k for k, v in LABELS.items() if v in TRIG + ARC)),
               help="sin/cos/tan は入力の角度の単位、arcsin などは結果の角度の単位"),
        Option("p", "p (何乗か)", "float", default=2.0, minimum=-1000, maximum=1000, step=0.5,
               show_if=("func", tuple(k for k, v in LABELS.items() if v == "power"))),
        Option("suffix", "新しい列名の末尾 (空=上書き)", "text", default="_{func}",
               help="{func} は関数名に置き換わります（例: 温度_sin）"),
    )

    def _parts(self, opts):
        self.require(opts, "columns")
        f = _func(opts)
        cols = list(opts["columns"])
        suffix = str(opts.get("suffix", "_{func}")).replace("{func}", f)
        deg = opts.get("unit", UNITS[0]) == UNITS[0]
        return f, cols, [f"{c}{suffix}" for c in cols], deg

    def expr(self, opts) -> str:
        f, cols, _, deg = self._parts(opts)
        x = f"df[{py(cols)}]"
        if f in TRIG and deg:
            return f"np.{f}(np.deg2rad({x}))"
        if f in ARC and deg:
            return f"np.rad2deg(np.{f}({x}))"
        if f == "power":
            return f"np.power({x}, {float(opts.get('p', 2.0))!r})"
        return f"np.{f}({x})"

    def apply(self, df, opts, *others):
        f, cols, new, _ = self._parts(opts)
        bad = [c for c in cols if not pd.api.types.is_numeric_dtype(df[c])]
        if bad:
            raise ValueError(f"数値ではない列があります: {', '.join(map(str, bad))}"
                             "（to_numeric で数値にしてください）")
        with np.errstate(all="ignore"):   # log(負の数) などは NaN になる
            res = eval(self.expr(opts), {"__builtins__": {}, "np": np, "df": df})  # noqa: S307
        out = df.copy()
        out[new] = res.to_numpy()
        return out

    def code(self, opts, df=None, others=()):
        _, _, new, _ = self._parts(opts)
        return f"df[{py(new)}] = {self.expr(opts)}.to_numpy()"


METHODS = {"標準化 (x-平均)/標準偏差": "zscore", "0〜1化 (x-最小)/(最大-最小)": "minmax",
           "平均を引く (x-平均)": "center", "最大で割る x/最大": "maxabs"}


@register
class Normalize(Operation):
    key = "normalize"
    category = "計算・窓関数"
    order = 90
    doc = "pandas.DataFrame.std"
    summary = "標準化（平均0・標準偏差1）や 0〜1 化で、単位の違う列を比べやすくする"
    options = (
        Option("columns", "対象の列", "columns", default="first", numeric_only=True),
        Option("method", "方法", "choice", default=next(iter(METHODS)), choices=list(METHODS)),
        Option("ddof", "ddof (標準偏差の自由度。1=標本, 0=母集団)", "int", default=1,
               minimum=0, maximum=1),
        Option("suffix", "新しい列名の末尾 (空=上書き)", "text", default="_norm"),
    )

    def _expr(self, opts):
        self.require(opts, "columns")
        cols = list(opts["columns"])
        m = METHODS.get(opts.get("method"), opts.get("method") or "zscore")
        x = f"df[{py(cols)}]"
        if m == "zscore":
            e = f"({x} - {x}.mean()) / {x}.std(ddof={int(opts.get('ddof', 1))})"
        elif m == "minmax":
            e = f"({x} - {x}.min()) / ({x}.max() - {x}.min())"
        elif m == "center":
            e = f"{x} - {x}.mean()"
        elif m == "maxabs":
            e = f"{x} / {x}.abs().max()"
        else:
            raise ValueError(f"方法「{m}」はありません")
        new = [f"{c}{opts.get('suffix', '_norm')}" for c in cols]
        return cols, new, e

    def apply(self, df, opts, *others):
        cols, new, e = self._expr(opts)
        out = df.copy()
        out[new] = eval(e, {"__builtins__": {}, "df": df}).to_numpy()  # noqa: S307
        return out

    def code(self, opts, df=None, others=()):
        _, new, e = self._expr(opts)
        return f"df[{py(new)}] = ({e}).to_numpy()"
