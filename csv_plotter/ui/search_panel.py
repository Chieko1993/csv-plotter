"""値の検索（どの行・どの列にあるか）パネル。"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QApplication, QComboBox, QDoubleSpinBox,
                               QFormLayout, QHBoxLayout, QLineEdit, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from csv_plotter.dataops import SEARCH_OPERATORS, find_value, summarize_hits

ALL_COLUMNS = "(すべての列)"
HIT_ROLE = Qt.UserRole + 1


class SearchPanel(QWidget):
    cell_selected = Signal(int, int)   # (行位置, 列位置)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.df: pd.DataFrame | None = None
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.col = QComboBox()
        self.op = QComboBox()
        for label, key in SEARCH_OPERATORS.items():
            self.op.addItem(label, key)
        self.val = QLineEdit()
        self.val.returnPressed.connect(self.search)
        self.tol = QDoubleSpinBox()
        self.tol.setDecimals(6)
        self.tol.setRange(0, 1e12)
        self.tol.setToolTip("数値の == で許す誤差（0 なら完全一致）")
        form.addRow("列", self.col)
        form.addRow("条件", self.op)
        form.addRow("値", self.val)
        form.addRow("許容誤差", self.tol)
        v.addLayout(form)
        row = QHBoxLayout()
        b = QPushButton("検索")
        b.clicked.connect(self.search)
        c = QPushButton("行インデックスをコピー")
        c.clicked.connect(lambda: QApplication.clipboard().setText(
            ", ".join(map(str, self.last_rows))))
        row.addWidget(b)
        row.addWidget(c)
        v.addLayout(row)
        self.results = QTreeWidget()
        self.results.setHeaderLabels(["結果", "値"])
        self.results.itemClicked.connect(self._clicked)
        v.addWidget(self.results, 1)
        self.last_rows: list = []

    def set_dataframe(self, df: pd.DataFrame | None):
        self.df = df
        cur = self.col.currentText()
        self.col.clear()
        if df is not None:
            self.col.addItems([ALL_COLUMNS] + [str(c) for c in df.columns])
            if cur:
                self.col.setCurrentText(cur)
        self.results.clear()

    def search(self):
        if self.df is None:
            return
        col = self.col.currentText()
        cols = None if col == ALL_COLUMNS else [col]
        hits = find_value(self.df, self.val.text(), cols, self.op.currentData(),
                          self.tol.value())
        rows, hcols = summarize_hits(hits)
        self.last_rows = rows
        self.results.clear()
        top = QTreeWidgetItem(self.results, [f"{len(hits):,} 件見つかりました", ""])
        r = QTreeWidgetItem(self.results, [f"行インデックス ({len(rows):,})",
                                           ", ".join(map(str, rows[:200]))])
        r.setToolTip(1, ", ".join(map(str, rows[:5000])))
        c = QTreeWidgetItem(self.results, [f"列 ({len(hcols)})", ", ".join(hcols)])
        cells = QTreeWidgetItem(self.results, ["セル一覧（クリックで表のその場所へ）", ""])
        for h in hits[:2000]:
            it = QTreeWidgetItem(cells, [f"行 {h.row_label} / 列 {h.column}", str(h.value)])
            it.setData(0, HIT_ROLE, (h.row_pos, h.col_pos))
        for it in (top, r, c, cells):
            it.setExpanded(True)

    def _clicked(self, item, _c):
        pos = item.data(0, HIT_ROLE)
        if pos:
            self.cell_selected.emit(*pos)
