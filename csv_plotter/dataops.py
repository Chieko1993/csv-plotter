"""pandas のデータ操作（GUI 非依存）。

- 条件リストから DataFrame.query 用の式を組み立てる
- query の適用
- 値の検索（どの行・どの列にあるか）
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd

# 抽出 (query) で使う演算子: 表示名 -> 内部キー（pandas の名前）
QUERY_OPERATORS: dict[str, str] = {
    "== (等しい)": "==",
    "!= (等しくない)": "!=",
    "> (より大きい)": ">",
    ">= (以上)": ">=",
    "< (より小さい)": "<",
    "<= (以下)": "<=",
    "between (範囲: 下限, 上限)": "between",
    "isin (どれかに一致: a, b, c)": "isin",
    "str.contains (文字を含む)": "str.contains",
    "str.startswith (で始まる)": "str.startswith",
    "str.endswith (で終わる)": "str.endswith",
    "isna (空欄)": "isna",
    "notna (空欄でない)": "notna",
}
NO_VALUE_OPS = {"isna", "notna", "isnull", "notnull"}

# 値の検索で使う演算子
SEARCH_OPERATORS: dict[str, str] = {
    "== (等しい)": "==",
    "!= (等しくない)": "!=",
    "> (より大きい)": ">",
    ">= (以上)": ">=",
    "< (より小さい)": "<",
    "<= (以下)": "<=",
    "str.contains (文字を含む)": "contains",
    "isna (空欄)": "isnull",
    "notna (空欄でない)": "notnull",
}
OPERATORS = SEARCH_OPERATORS  # 互換用


@dataclass(frozen=True)
class Condition:
    column: str
    op: str
    value: str = ""
    negate: bool = False


@dataclass
class Group:
    conditions: list[Condition]
    combine: str = "and"


_ZEN = str.maketrans("０１２３４５６７８９．，、－＋＜＞＝！　（）", "0123456789.,,-+<>=! ()")


def zen2han(text: str) -> str:
    """全角の数字・記号を半角に（日本語入力のまま打っても動くように）。"""
    return str(text).translate(_ZEN)


def zen2han_expr(expr: str) -> str:
    """query 式の全角数字・記号を半角に。`列名` の中はそのまま。"""
    parts = str(expr).split("`")
    return "`".join(p if i % 2 else zen2han(p) for i, p in enumerate(parts))


def quote_column(name: str) -> str:
    return "`" + str(name).replace("`", "") + "`"


def literal(text: str) -> str:
    """入力文字列を query 式のリテラルにする。数値に見えれば数値のまま。"""
    t = zen2han(text).strip()
    try:
        float(t)
        return t
    except ValueError:
        return repr(t)


def _list_literal(text: str) -> list[str]:
    return [literal(t) for t in zen2han(text).split(",") if t.strip()]


def condition_expr(c: Condition) -> str:
    col = quote_column(c.column)
    op, v = c.op, str(c.value).strip()
    if op in ("isna", "isnull"):
        e = f"{col}.isna()"
    elif op in ("notna", "notnull"):
        e = f"{col}.notna()"
    elif op in ("str.contains", "contains"):
        e = f"{col}.astype('str').str.contains({v!r}, regex=False)"
    elif op == "str.startswith":
        e = f"{col}.astype('str').str.startswith({v!r})"
    elif op == "str.endswith":
        e = f"{col}.astype('str').str.endswith({v!r})"
    elif op == "isin":
        e = f"{col}.isin([{', '.join(_list_literal(v))}])"
    elif op == "between":
        parts = _list_literal(v)
        if len(parts) != 2:
            raise ValueError("between の値は「下限, 上限」と入力してください")
        e = f"{col}.between({parts[0]}, {parts[1]})"
    elif op in {"==", "!=", ">", ">=", "<", "<="}:
        e = f"{col} {op} {literal(v)}"
    else:
        raise ValueError(f"unknown operator: {op}")
    return f"~({e})" if c.negate else e


NO_VALUE = ("isna", "isnull", "notna", "notnull")


def is_complete(c: Condition) -> bool:
    """列が選ばれていて、値が必要な演算子なら値も入っている条件か。"""
    if not c.column or str(c.column) == "None":
        return False
    return c.op in NO_VALUE or bool(str(c.value).strip())


def build_query(conditions: Sequence[Condition], combine: str = "and") -> str:
    """条件をつないで query 式にする。未入力の条件は飛ばす。"""
    if combine not in ("and", "or"):
        raise ValueError(combine)
    conditions = [c for c in conditions if is_complete(c)]
    parts = [f"({condition_expr(c)})" for c in conditions]
    return f" {combine} ".join(parts)


def build_grouped_query(groups: Sequence[Group], combine: str = "and") -> str:
    """(A and B) or (C and D) のような、グループ付きの式を作る。"""
    if combine not in ("and", "or"):
        raise ValueError(combine)
    parts = []
    for g in groups:
        inner = build_query(g.conditions, g.combine)
        if inner:
            done = sum(is_complete(c) for c in g.conditions)
            parts.append(inner if done == 1 else f"({inner})")
    return f" {combine} ".join(parts)


def apply_query(df: pd.DataFrame, expr: str) -> pd.DataFrame:
    expr = zen2han_expr(expr).strip()
    if not expr:
        return df
    return df.query(expr, engine="python")


@dataclass(frozen=True)
class Hit:
    row_label: Any   # df.index の値（元の CSV の行番号。0始まり）
    row_pos: int     # 今の表示での行位置
    column: str
    col_pos: int
    value: Any


def find_value(df: pd.DataFrame, text: str, columns: Iterable[str] | None = None,
               op: str = "==", tolerance: float = 0.0, limit: int = 10000) -> list[Hit]:
    """値を探して、見つかったセルの (行, 列) を返す。"""
    cols = list(columns) if columns else list(df.columns)
    hits: list[Hit] = []
    t = text.strip()
    try:
        num = float(t)
    except ValueError:
        num = None
    for col in cols:
        s = df[col]
        if op == "contains":
            mask = s.astype("str").str.contains(t, regex=False, na=False)
        elif op in ("isnull", "notnull"):
            mask = s.isnull() if op == "isnull" else s.notnull()
        elif pd.api.types.is_numeric_dtype(s):
            if num is None or math.isnan(num):
                continue
            if op == "==":
                mask = pd.Series(np.isclose(s.to_numpy(dtype=float), num,
                                            rtol=0, atol=tolerance), index=s.index)
            elif op == "!=":
                mask = ~pd.Series(np.isclose(s.to_numpy(dtype=float), num,
                                             rtol=0, atol=tolerance), index=s.index)
                mask &= s.notnull()
            else:
                mask = _compare(s, op, num)
        else:
            if op in ("==", "!="):
                eq = s.astype("str") == t
                mask = eq if op == "==" else (~eq & s.notnull())
            else:
                continue
        col_pos = df.columns.get_loc(col)
        for pos in np.flatnonzero(mask.to_numpy(dtype=bool)):
            hits.append(Hit(df.index[pos], int(pos), col, int(col_pos), s.iat[pos]))
            if len(hits) >= limit:
                return hits
    return hits


def _compare(s: pd.Series, op: str, num: float) -> pd.Series:
    return {">": s > num, ">=": s >= num, "<": s < num, "<=": s <= num}[op].fillna(False)


def summarize_hits(hits: Sequence[Hit]) -> tuple[list[Any], list[str]]:
    """見つかった行インデックスと列名を、重複なし・出現順で返す。"""
    rows = list(dict.fromkeys(h.row_label for h in hits))
    cols = list(dict.fromkeys(h.column for h in hits))
    return rows, cols


def column_summary(df: pd.DataFrame, col: str) -> dict[str, str]:
    s = df[col]
    info = {"型": str(s.dtype), "件数": str(int(s.notnull().sum())),
            "空欄": str(int(s.isnull().sum()))}
    if pd.api.types.is_numeric_dtype(s) and s.notnull().any():
        info.update({"最小": f"{s.min():.6g}", "最大": f"{s.max():.6g}",
                     "平均": f"{s.mean():.6g}"})
    else:
        info["種類数"] = str(int(s.nunique()))
    return info
