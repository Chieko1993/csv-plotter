"""自由記述の式（expression / eval / query）のお気に入り。

設定ファイル（settings.json の "bookmarks"）に保存するので、アプリを閉じても残る。
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

#: お気に入りを使えるノード
KEYS = ("expression", "eval", "query")
MAX_ITEMS = 200


def load(key: str) -> list[str]:
    from csv_plotter.settings import settings
    return [b["expr"] for b in settings["bookmarks"] or [] if b.get("key") == key]


def add(key: str, expr: str) -> bool:
    """追加（同じ式がすでにあれば先頭に移す）。追加したら True。"""
    from csv_plotter.settings import settings
    expr = expr.strip()
    if not expr:
        return False
    items = [b for b in list(settings["bookmarks"] or [])
             if not (b.get("key") == key and b.get("expr") == expr)]
    items.insert(0, {"key": key, "expr": expr})
    settings["bookmarks"] = items[:MAX_ITEMS]
    settings.save()
    return True


def remove(key: str, expr: str) -> None:
    from csv_plotter.settings import settings
    settings["bookmarks"] = [b for b in settings["bookmarks"] or []
                             if not (b.get("key") == key and b.get("expr") == expr)]
    settings.save()


class BookmarkBar(QWidget):
    """「★ お気に入り [式の一覧 ▼] [使う] [★ 登録] [削除]」の1行。"""

    use = Signal(str)

    def __init__(self, current_expr: Callable[[], str], parent=None):
        super().__init__(parent)
        self._current = current_expr
        self.key = ""
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(QLabel("★ お気に入り"))
        self.combo = QComboBox()
        self.combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.combo.setMinimumContentsLength(12)
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        h.addWidget(self.combo, 1)
        self.use_btn = QPushButton("使う")
        self.use_btn.setToolTip("選んだ式を入れて計算します")
        self.use_btn.clicked.connect(self._use)
        self.add_btn = QPushButton("★ 登録")
        self.add_btn.setToolTip("いま入っている式をお気に入りに登録します")
        self.add_btn.clicked.connect(self.add_current)
        self.del_btn = QPushButton("削除")
        self.del_btn.setToolTip("選んだ式をお気に入りから外します")
        self.del_btn.clicked.connect(self._remove)
        for b in (self.use_btn, self.add_btn, self.del_btn):
            h.addWidget(b)

    def set_key(self, key: str) -> None:
        self.key = key
        self.setVisible(key in KEYS)
        self.refresh()

    def refresh(self, select: str | None = None) -> None:
        self.combo.clear()
        items = load(self.key) if self.key in KEYS else []
        for e in items:
            self.combo.addItem(e.replace("\n", " "), e)
            self.combo.setItemData(self.combo.count() - 1, e, 3)  # ToolTipRole
        if not items:
            self.combo.addItem("(まだありません。式を入れて「★ 登録」)", None)
        elif select is not None and (i := self.combo.findData(select)) >= 0:
            self.combo.setCurrentIndex(i)
        has = bool(items)
        self.use_btn.setEnabled(has)
        self.del_btn.setEnabled(has)

    def add_current(self) -> bool:
        expr = (self._current() or "").strip()
        if not add(self.key, expr):
            return False
        self.refresh(select=expr)
        return True

    def _use(self) -> None:
        e = self.combo.currentData()
        if e:
            self.use.emit(e)

    def _remove(self) -> None:
        e = self.combo.currentData()
        if e:
            remove(self.key, e)
            self.refresh()
