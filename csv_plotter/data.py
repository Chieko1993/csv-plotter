"""CSV 読み込みなど、GUI に依存しないデータ処理。"""
from __future__ import annotations

from pathlib import Path

import re
import warnings

import pandas as pd

# 会社PCの CSV は Shift_JIS (cp932) のことも多いので順に試す
ENCODINGS = ("utf-8-sig", "cp932", "utf-8", "latin-1")


def load_csv(path: str | Path, encoding: str = "auto", **read_kw) -> pd.DataFrame:
    if encoding == "auto":
        from csv_plotter.settings import settings
        encoding = settings["encoding"]
    encs = ENCODINGS if encoding in ("auto", "", None) else (encoding,)
    last_err: Exception | None = None
    for enc in encs:
        try:
            df = pd.read_csv(path, encoding=enc, **read_kw)
        except UnicodeDecodeError as e:
            last_err = e
            continue
        df.columns = [str(c).strip() for c in df.columns]
        from csv_plotter.settings import settings
        if settings["parse_dates"]:
            df = parse_datetime_columns(df)
        return df
    raise ValueError(f"文字コードを判定できませんでした: {last_err}")


def numeric_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]


def datetime_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]


# 2026/12/01 09:00:00, 2026-12-01, 2026-12-01T09:00, 09:00:00 など
# （日付と時刻が空白なしでくっついた 2026/12/0109:00:00 も読む）
_DATE_LIKE = re.compile(r"^\s*(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}([ T]?\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?)?"
                        r"|\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?)\s*$")


def looks_like_datetime(s: pd.Series, sample: int = 50) -> bool:
    if not (pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s)):
        return False
    vals = s.dropna().astype(str).head(sample)
    return len(vals) > 0 and all(_DATE_LIKE.match(v) for v in vals)


_GLUED = re.compile(r"^(\s*\d{4}[-/.]\d{1,2}[-/.]\d{2})(\d{1,2}:\d{2})")


def to_datetime(s: pd.Series) -> pd.Series:
    """文字の列を日時にする（読めない値は空欄 NaT）。"""
    if pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s):
        head = s.dropna().astype(str).head(50)
        if len(head) and head.str.match(_GLUED).all():
            s = s.astype("string").str.replace(_GLUED, r"\1 \2", regex=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(s, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(s, errors="coerce")


def parse_datetime_columns(df: pd.DataFrame) -> pd.DataFrame:
    """日時に見える文字の列を datetime64 に変換する（時刻だけの列は今日の日付が付く）。"""
    for c in df.columns:
        if looks_like_datetime(df[c]):
            conv = to_datetime(df[c])
            if conv.notna().sum() >= df[c].notna().sum() * 0.95:
                df[c] = conv
    return df
