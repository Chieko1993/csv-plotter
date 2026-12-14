"""CSV 読み込みなど、GUI に依存しないデータ処理。"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

# 会社PCの CSV は Shift_JIS (cp932) のことも多いので順に試す
ENCODINGS = ("utf-8-sig", "cp932", "utf-8", "latin-1")


def load_csv(path: str | Path, encoding: str = "auto") -> pd.DataFrame:
    if encoding == "auto":
        from csv_plotter.settings import settings
        encoding = settings["encoding"]
    encs = ENCODINGS if encoding in ("auto", "", None) else (encoding,)
    last_err: Exception | None = None
    for enc in encs:
        try:
            df = pd.read_csv(path, encoding=enc)
        except UnicodeDecodeError as e:
            last_err = e
            continue
        df.columns = [str(c).strip() for c in df.columns]
        return df
    raise ValueError(f"文字コードを判定できませんでした: {last_err}")


def numeric_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
