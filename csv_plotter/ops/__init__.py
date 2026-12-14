"""DataFrame 操作のレジストリ（グラフと同じく 1ファイルに何個でも @register で追加）。"""
from __future__ import annotations

import importlib
import pkgutil

from csv_plotter.ops.base import Operation

_REGISTRY: dict[str, type[Operation]] = {}
_discovered = False

CATEGORY_ORDER = ["行の抽出・並べ替え", "列の操作", "列・行の演算", "文字列", "欠損値・重複", "集計",
                  "変形", "計算・窓関数", "結合", "自由記述"]


def register(cls: type[Operation]) -> type[Operation]:
    if not cls.key:
        raise ValueError(f"{cls.__name__} has no key")
    if cls.key in _REGISTRY and _REGISTRY[cls.key] is not cls:
        raise ValueError(f"duplicate operation key: {cls.key}")
    _REGISTRY[cls.key] = cls
    return cls


def discover() -> None:
    global _discovered
    if _discovered:
        return
    for mod in pkgutil.iter_modules(__path__):
        if mod.name.startswith("_") or mod.name in ("base", "pipeline"):
            continue
        importlib.import_module(f"{__name__}.{mod.name}")
    _discovered = True


def all_operations() -> list[type[Operation]]:
    discover()

    def cat_rank(c: type[Operation]) -> int:
        return CATEGORY_ORDER.index(c.category) if c.category in CATEGORY_ORDER else 99

    return sorted(_REGISTRY.values(), key=lambda c: (cat_rank(c), c.order, c.key))


def get(key: str) -> type[Operation]:
    discover()
    return _REGISTRY[key]


__all__ = ["Operation", "register", "discover", "all_operations", "get", "CATEGORY_ORDER"]
