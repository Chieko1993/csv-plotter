"""DataFrame 操作の基底クラス。

操作名 (key) は pandas のメソッド名・関数名と同じにしてあるので、
pandas の公式ヘルプ (例: DataFrame.dropna) がそのまま説明書になる。
オプション名 (Option.key) も pandas の引数名と同じにしている。
"""
from __future__ import annotations

from typing import Any, ClassVar, Sequence

import pandas as pd

from csv_plotter.options import Option

DOC_URL = "https://pandas.pydata.org/docs/reference/api/{}.html"


def flat_table(df: pd.DataFrame) -> pd.DataFrame:
    """集計表をグラフで使える形にする: 2段の列名は「値_列」に、行の見出しは普通の列に戻す。"""
    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = ["_".join(str(x) for x in t if str(x) != "") for t in out.columns]
    else:
        out.columns = [str(c) for c in out.columns]
    out.columns.name = None
    if set(out.index.names) & set(out.columns):  # 同じ名前の列があるときは見出しのまま
        return out
    return out.reset_index()


FLAT_CODE = ("df.columns = ['_'.join(map(str, c)) if isinstance(c, tuple) else str(c) "
             "for c in df.columns]\ndf.columns.name = None\n"
             "if not set(df.index.names) & set(df.columns):\n    df = df.reset_index()")


def py(v: Any) -> str:
    """値を pandas コードの表記にする。"""
    if isinstance(v, str):
        return repr(v)
    if isinstance(v, (list, tuple)):
        inner = ", ".join(py(x) for x in v)
        return f"[{inner}]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{py(k)}: {py(x)}" for k, x in v.items()) + "}"
    return repr(v)


def split_list(text: str) -> list[Any]:
    """「1, 2, abc」→ [1, 2, 'abc']。数値に見えるものは数値にする。"""
    out: list[Any] = []
    for t in str(text).split(","):
        t = t.strip()
        if not t:
            continue
        try:
            f = float(t)
            out.append(int(f) if f.is_integer() and "." not in t else f)
        except ValueError:
            out.append(t)
    return out


class Operation:
    key: ClassVar[str] = ""            # pandas のメソッド名 (例: "dropna")
    category: ClassVar[str] = "その他"
    summary: ClassVar[str] = ""        # 日本語の一言説明
    doc: ClassVar[str] = ""            # ヘルプページ名 (例: "pandas.DataFrame.dropna")
    options: ClassVar[Sequence[Option]] = ()
    order: ClassVar[int] = 100
    #: 入力の数。merge / concat は 2（左と右）
    n_inputs: ClassVar[int] = 1
    input_names: ClassVar[tuple[str, ...]] = ("df",)

    # 多くの操作は「df.<key>(**kwargs)」だけで書けるので、kwargs を返せばよい
    def kwargs(self, df: pd.DataFrame, opts: dict[str, Any]) -> dict[str, Any]:
        return {}

    def apply(self, df: pd.DataFrame, opts: dict[str, Any], *others: pd.DataFrame) -> pd.DataFrame:
        out = getattr(df, self.key)(**self.kwargs(df, opts))
        return out.to_frame() if isinstance(out, pd.Series) else out

    def code(self, opts: dict[str, Any], df: pd.DataFrame | None = None,
             others: Sequence[str] = ()) -> str:
        """この操作を表す pandas のコード。others は2番目以降の入力の変数名。"""
        kw = self.kwargs(df if df is not None else pd.DataFrame(), opts)
        args = ", ".join(f"{k}={py(v)}" for k, v in kw.items())
        return f"df = df.{self.key}({args})"

    @classmethod
    def doc_url(cls) -> str:
        return DOC_URL.format(cls.doc or f"pandas.DataFrame.{cls.key}")

    @staticmethod
    def require(opts: dict[str, Any], *keys: str) -> None:
        missing = [k for k in keys if opts.get(k) in (None, "", [])]
        if missing:
            raise ValueError("必要なオプションが未入力です: " + ", ".join(missing))
