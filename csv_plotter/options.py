"""グラフのオプション定義。

各グラフ種類は Option のリストを宣言するだけで、GUI のオプションツリーが
自動で組み立てられる（GUI 側のコードを書き足す必要はない）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

# kind の種類
COLUMN = "column"          # 列を1つ選ぶ（数値列のみ等の絞り込みは numeric_only）
COLUMNS = "columns"        # 列を複数選ぶ（チェックボックス）
CHOICE = "choice"          # 決まった選択肢から1つ
BOOL = "bool"
INT = "int"
FLOAT = "float"
TEXT = "text"
FILE = "file"              # CSV ファイルを選ぶ（merge / concat 用）
MULTICHOICE = "multichoice"  # 決まった選択肢から複数（チェックボックス）

KINDS = {COLUMN, COLUMNS, CHOICE, BOOL, INT, FLOAT, TEXT, FILE, MULTICHOICE}


@dataclass(frozen=True)
class Option:
    key: str                      # draw() に渡る辞書のキー
    label: str                    # ツリーに表示する名前
    kind: str
    default: Any = None
    choices: Sequence[Any] = ()   # CHOICE 用
    optional: bool = False        # COLUMN で「(なし)」を選べるか
    numeric_only: bool = False    # COLUMN/COLUMNS を数値列に限定
    minimum: float | None = None  # INT/FLOAT 用
    maximum: float | None = None
    step: float | None = None
    group: str = "基本"           # ツリー上のフォルダ名
    help: str = ""
    datetime_ok: bool = False     # numeric_only でも日時の列を候補に入れる（X軸など）
    #: (別のオプションのキー, 値の一覧)。その値のときだけツリーに表示する（例: 文字列ノード）
    show_if: tuple = ()

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown option kind: {self.kind}")


@dataclass
class OptionValues:
    """GUI から集めたオプション値。足りないものは default で補う。"""

    values: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, default: Any = None) -> Any:
        return self.values.get(key, default)


def defaults(options: Sequence[Option]) -> dict[str, Any]:
    return {o.key: o.default for o in options}


def candidate_columns(df, opt: Option) -> list[str]:
    """その Option で選べる列（数値のみ / 日時も可 を反映）。"""
    import pandas as pd
    out = []
    for c in df.columns:
        s = df[c]
        ok = (not opt.numeric_only or pd.api.types.is_numeric_dtype(s)
              or (opt.datetime_ok and pd.api.types.is_datetime64_any_dtype(s)))
        if ok:
            out.append(str(c))
    return out


def resolve(options: Sequence[Option], opts: dict[str, Any], df) -> dict[str, Any]:
    """保存値の "first"（先頭の列）などを、実際の入力データの列名に置き換える。"""
    out = dict(opts)
    for o in options:
        if o.kind != COLUMNS:
            continue
        v = out.get(o.key, o.default)
        if v == "first":
            cols = candidate_columns(df, o) if df is not None else []
            out[o.key] = cols[:1]
        elif isinstance(v, str):
            out[o.key] = [v] if v else []
    return out


def autofill(options: Sequence[Option], columns: Sequence[str],
             numeric_columns: Sequence[str]) -> dict[str, Any]:
    """既定値に、必須の列オプションを先頭の列から埋めたものを返す（動作確認用）。"""
    vals = defaults(options)
    used = 0
    for o in options:
        cols = list(numeric_columns if o.numeric_only else columns)
        if o.kind == COLUMN and not o.optional and cols:
            vals[o.key] = cols[min(used, len(cols) - 1)]
            used += 1
        elif o.kind == COLUMNS and not o.optional:
            vals[o.key] = cols[:2]
    return vals
