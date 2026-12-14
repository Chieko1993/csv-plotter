"""計算・窓関数: rolling, ewm, diff, shift, cumsum, pct_change, rank ..."""
from __future__ import annotations

from typing import Any, ClassVar

import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, py
from csv_plotter.options import Option

CAT = "計算・窓関数"
TARGET = Option("columns", "対象の列", "columns", default="first", numeric_only=True)
SUFFIX = Option("suffix", "新しい列名の末尾 (空=上書き)", "text", default="")


class _ColumnTransform(Operation):
    """選んだ列に df[cols].<key>(...) を適用し、上書きまたは新しい列として追加する。"""

    category = CAT
    extra: ClassVar[tuple[Option, ...]] = ()

    @classmethod
    def _opts(cls):
        return (TARGET, *cls.extra, Option("suffix", "新しい列名の末尾 (空=上書き)",
                                           "text", default=f"_{cls.key}"))

    def call(self, sub: pd.DataFrame, opts: dict[str, Any]) -> pd.DataFrame:
        return getattr(sub, self.key)(**self.kwargs(sub, opts))

    def call_code(self, opts) -> str:
        args = ", ".join(f"{k}={py(v)}" for k, v in self.kwargs(pd.DataFrame(), opts).items())
        return f".{self.key}({args})"

    def apply(self, df, opts, *others):
        self.require(opts, "columns")
        cols = list(opts["columns"])
        res = self.call(df[cols], opts)
        df = df.copy()
        suffix = opts.get("suffix", "")
        for c in cols:
            df[f"{c}{suffix}"] = res[c]
        return df

    def code(self, opts, df=None, others=()):
        cols = list(opts.get("columns") or [])
        new = [f"{c}{opts.get('suffix', '')}" for c in cols]
        return f"df[{py(new)}] = df[{py(cols)}]{self.call_code(opts)}"


def transform(key: str, summary: str, order: int, extra=(), kwargs=None):
    cls = type(key.title().replace("_", ""), (_ColumnTransform,), {
        "key": key, "summary": summary, "order": order, "extra": tuple(extra)})
    cls.options = cls._opts()
    if kwargs:
        cls.kwargs = kwargs
    return register(cls)


PERIODS = Option("periods", "periods (何行前と比べるか)", "int", default=1,
                 minimum=-10**6, maximum=10**6)
transform("diff", "1つ前の行との差", 20, [PERIODS],
          lambda self, df, o: {"periods": int(o.get("periods", 1))})
transform("shift", "行をずらす（前の値を隣に並べる）", 21, [PERIODS],
          lambda self, df, o: {"periods": int(o.get("periods", 1))})
transform("pct_change", "1つ前の行からの変化率", 22, [PERIODS],
          lambda self, df, o: {"periods": int(o.get("periods", 1))})
transform("cumsum", "累積和", 30)
transform("cummax", "累積最大", 31)
transform("cummin", "累積最小", 32)
transform("rank", "順位", 40, [Option("ascending", "ascending (小さい方が1位)", "bool",
                                      default=True),
                               Option("method", "method (同順位の扱い)", "choice",
                                      default="average",
                                      choices=["average", "min", "max", "first", "dense"])],
          lambda self, df, o: {"ascending": bool(o.get("ascending", True)),
                               "method": o.get("method", "average")})


WINDOW_FUNCS = ["mean", "sum", "median", "std", "var", "min", "max", "count"]


@register
class Rolling(_ColumnTransform):
    key = "rolling"
    summary = "移動平均など（直近 window 行で計算）"
    order = 10
    extra = (
        Option("window", "window (行数)", "int", default=10, minimum=1, maximum=10**7),
        Option("center", "center (中央に揃える)", "bool", default=False),
        Option("min_periods", "min_periods (0=window と同じ)", "int", default=0,
               minimum=0, maximum=10**7),
        Option("func", "集計", "choice", default="mean", choices=WINDOW_FUNCS),
    )

    def kwargs(self, df, opts):
        kw = {"window": int(opts.get("window", 10)), "center": bool(opts.get("center"))}
        if int(opts.get("min_periods", 0) or 0):
            kw["min_periods"] = int(opts["min_periods"])
        return kw

    def call(self, sub, opts):
        return getattr(sub.rolling(**self.kwargs(sub, opts)), opts.get("func", "mean"))()

    def call_code(self, opts):
        return super().call_code(opts) + f".{opts.get('func', 'mean')}()"


Rolling.options = Rolling._opts()


@register
class Ewm(_ColumnTransform):
    key = "ewm"
    summary = "指数移動平均"
    order = 11
    extra = (Option("span", "span", "float", default=10, minimum=1, maximum=1e7),)

    def kwargs(self, df, opts):
        return {"span": float(opts.get("span", 10))}

    def call(self, sub, opts):
        return sub.ewm(**self.kwargs(sub, opts)).mean()

    def call_code(self, opts):
        return super().call_code(opts) + ".mean()"


Ewm.options = Ewm._opts()
