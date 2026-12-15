"""アプリの設定（4ページ目）。ユーザーフォルダの JSON に保存するので管理者権限は不要。

Windows: %APPDATA%\\csv-plotter\\settings.json
"""
from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path
from typing import Any, Sequence

from csv_plotter.options import Option

DEFAULTS: dict[str, Any] = {
    "font_family": "",          # 空 = 自動（Meiryo / Yu Gothic など）
    "font_size": 10.0,
    "theme": "whitegrid",       # seaborn.set_theme(style=...)
    "palette": "deep",
    "max_points": 100_000,
    "dpi": 200,
    "encoding": "auto",         # auto / utf-8-sig / cp932 / utf-8
    "parse_dates": True,        # 日時に見える文字の列を自動で日時型にする
    "preview_rows": 200,
    # 自由記述の式のお気に入り [{"key": "expression" | "eval" | "query", "expr": "..."}]
    "bookmarks": [],
    # 描画時間の見積もりを実測で補正する係数（自動で更新）
    "speed_factor": 1.0,
    # 自由記述 (expression) のノードを動かすか。オフにすると式は動かない（人から受け取った流れを安全に見る）
    "allow_expression": True,
    # CSV 書き出しで = + - @ で始まる文字に ' を付け、Excel で数式として動かないようにする
    "csv_formula_guard": True,
}


def config_path() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    return Path(base) / "csv-plotter" / "settings.json"


class Settings:
    def __init__(self, path: Path | None = None):
        self.path = path or config_path()
        self.values: dict[str, Any] = json.loads(json.dumps(DEFAULTS))  # 中のリストも別物に
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.values.update({k: v for k, v in data.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.values, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
        except OSError:
            pass

    def __getitem__(self, key: str) -> Any:
        return self.values.get(key, DEFAULTS.get(key))

    def __setitem__(self, key: str, value: Any) -> None:
        self.values[key] = value

    def apply_option_defaults(self, options: Sequence[Option]) -> list[Option]:
        """グラフのオプションの初期値を設定値で置き換える。"""
        mapping = {"palette": self["palette"], "dpi": int(self["dpi"])}
        out = []
        for o in options:
            if o.key in mapping:
                o = replace(o, default=mapping[o.key])
            elif o.key == "max_points" and o.default == 100_000:
                o = replace(o, default=int(self["max_points"]))
            out.append(o)
        return out


settings = Settings()
