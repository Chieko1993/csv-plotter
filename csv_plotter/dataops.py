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

# GUI に並べる演算子: 表示名 -> 内部キー
OPERATORS: dict[str, str] = {
    "= (等しい)": "==",
    "≠ (等しくない)": "!=",
    "> (より大きい)": ">",
    "≥ (以上)": ">=",
    "< (より小さい)": "<",
    "≤ (以下)": "<=",
    "を含む (文字)": "contains",
    "空欄": "isnull",
    "空欄でない": "notnull",
}
NO_VALUE_OPS = {"isnull", "notnull"}


@dataclass(frozen=True)
class Condition:
    column: str
    op: str
    value: str = ""


def quote_column(name: str) -> str:
    return "`" + name.replace("`", "") + "`"


def literal(text: str) -> str:
    """入力文字列を query 式のリテラルにする。数値に見えれば数値のまま。"""
    t = text.strip()
    try:
        float(t)
        return t
    except ValueError:
        return repr(t)


def condition_expr(c: Condition) -> str:
    col = quote_column(c.column)
    if c.op == "isnull":
        return f"{col}.isnull()"
    if c.op == "notnull":
        return f"{col}.notnull()"
    if c.op == "contains":
        return f"{col}.astype('str').str.contains({c.value.strip()!r}, regex=False)"
    if c.op not in {"==", "!=", ">", ">=", "<", "<="}:
        raise ValueError(f"unknown operator: {c.op}")
    return f"{col} {c.op} {literal(c.value)}"


def build_query(conditions: Sequence[Condition], combine: str = "and") -> str:
    if combine not in ("and", "or"):
        raise ValueError(combine)
    parts = [f"({condition_expr(c)})" for c in conditions]
    return f" {combine} ".join(parts)


def apply_query(df: pd.DataFrame, expr: str) -> pd.DataFrame:
    expr = expr.strip()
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
