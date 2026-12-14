"""グラフ種類のレジストリ。

このパッケージ内のモジュールを自動で読み込み、@register された
PlotType を一覧にする。新しいグラフ = 新しいファイルを置くだけ。
"""
from __future__ import annotations

import importlib
import pkgutil

from csv_plotter.plots.base import PlotType

_REGISTRY: dict[str, type[PlotType]] = {}
_discovered = False


def register(cls: type[PlotType]) -> type[PlotType]:
    if not cls.key:
        raise ValueError(f"{cls.__name__} has no key")
    if cls.key in _REGISTRY and _REGISTRY[cls.key] is not cls:
        raise ValueError(f"duplicate plot key: {cls.key}")
    _REGISTRY[cls.key] = cls
    return cls


def discover() -> None:
    global _discovered
    if _discovered:
        return
    for mod in pkgutil.iter_modules(__path__):
        if mod.name.startswith("_") or mod.name == "base":
            continue
        importlib.import_module(f"{__name__}.{mod.name}")
    _discovered = True


def all_plot_types() -> list[type[PlotType]]:
    discover()
    return sorted(_REGISTRY.values(), key=lambda c: (c.order, c.label))


def get(key: str) -> type[PlotType]:
    discover()
    return _REGISTRY[key]


__all__ = ["PlotType", "register", "discover", "all_plot_types", "get"]
