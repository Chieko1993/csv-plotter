"""データ画面の右側パネル: 絞り込み (query) と値の検索。"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QApplication, QComboBox, QDoubleSpinBox,
                               QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from csv_plotter.dataops import (NO_VALUE_OPS, OPERATORS, Condition,
                                 apply_query, build_query, find_value,
                                 summarize_hits)

ALL_COLUMNS = "(すべての列)"
HIT_ROLE = Qt.UserRole + 1


class DataPanel(QWidget):
    #: 絞り込み後の DataFrame（解除時は元の DataFrame）
    filtered = Signal(object)
    #: 検索結果のセルが選ばれた (row_pos, col_pos)
    cell_selected = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.df: pd.DataFrame | None = None       # 元データ
        self.view: pd.DataFrame | None = None     # 絞り込み後
        lay = QVBoxLayout(self)
        lay.addWidget(self._build_query_box(), 3)
        lay.addWidget(self._build_search_box(), 4)

    # ---------- 絞り込み ----------
    def _build_query_box(self) -> QGroupBox:
        box = QGroupBox("絞り込み (DataFrame.query)")
        v = QVBoxLayout(box)
        self.cond_tree = QTreeWidget()
        self.cond_tree.setHeaderLabels(["列", "条件", "値"])
        self.cond_tree.setRootIsDecorated(False)
        v.addWidget(self.cond_tree, 1)

        row = QHBoxLayout()
        add = QPushButton("条件を追加")
        add.clicked.connect(self.add_condition)
        rm = QPushButton("選択を削除")
        rm.clicked.connect(self._remove_condition)
        self.combine = QComboBox()
        self.combine.addItem("すべて満たす (and)", "and")
        self.combine.addItem("どれか満たす (or)", "or")
        self.combine.currentIndexChanged.connect(self._update_expr)
        row.addWidget(add)
        row.addWidget(rm)
        row.addWidget(self.combine, 1)
        v.addLayout(row)

        v.addWidget(QLabel("式（直接編集もできます）"))
        self.expr = QLineEdit()
        self.expr.setPlaceholderText("例: `温度` > 20 and `条件` == 1")
        v.addWidget(self.expr)

        row2 = QHBoxLayout()
        apply = QPushButton("適用")
        apply.clicked.connect(self.apply)
        clear = QPushButton("解除")
        clear.clicked.connect(self.clear_filter)
        self.query_status = QLabel("")
        row2.addWidget(apply)
        row2.addWidget(clear)
        row2.addWidget(self.query_status, 1)
        v.addLayout(row2)
        return box

    def add_condition(self, column: str | None = None, op: str | None = None,
                      value: str = "") -> QTreeWidgetItem:
        cols = list(self.df.columns) if self.df is not None else []
        item = QTreeWidgetItem(self.cond_tree)
        col_cb = QComboBox()
        col_cb.addItems([str(c) for c in cols])
        if column in cols:
            col_cb.setCurrentText(column)
        op_cb = QComboBox()
        for label, key in OPERATORS.items():
            op_cb.addItem(label, key)
        if op is not None:
            op_cb.setCurrentIndex(max(0, op_cb.findData(op)))
        val = QLineEdit(value)
        for w in (col_cb, op_cb):
            w.currentIndexChanged.connect(self._update_expr)
        val.textChanged.connect(self._update_expr)
        op_cb.currentIndexChanged.connect(
            lambda: val.setEnabled(op_cb.currentData() not in NO_VALUE_OPS))
        self.cond_tree.setItemWidget(item, 0, col_cb)
        self.cond_tree.setItemWidget(item, 1, op_cb)
        self.cond_tree.setItemWidget(item, 2, val)
        self._update_expr()
        return item

    def _remove_condition(self):
        for item in self.cond_tree.selectedItems() or [
                self.cond_tree.topLevelItem(self.cond_tree.topLevelItemCount() - 1)]:
            if item is not None:
                self.cond_tree.takeTopLevelItem(self.cond_tree.indexOfTopLevelItem(item))
        self._update_expr()

    def conditions(self) -> list[Condition]:
        out = []
        for i in range(self.cond_tree.topLevelItemCount()):
            it = self.cond_tree.topLevelItem(i)
            col = self.cond_tree.itemWidget(it, 0).currentText()
            op = self.cond_tree.itemWidget(it, 1).currentData()
            val = self.cond_tree.itemWidget(it, 2).text()
            if col and (op in NO_VALUE_OPS or val.strip()):
                out.append(Condition(col, op, val))
        return out

    def _update_expr(self):
        self.expr.setText(build_query(self.conditions(), self.combine.currentData()))

    def apply(self):
        if self.df is None:
            return
        try:
            view = apply_query(self.df, self.expr.text())
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "式のエラー", f"{type(e).__name__}: {e}")
            return
        self._set_view(view)

    def clear_filter(self):
        if self.df is None:
            return
        self.expr.clear()
        self.cond_tree.clear()
        self._set_view(self.df)

    def _set_view(self, view: pd.DataFrame):
        self.view = view
        if view is self.df:
            self.query_status.setText(f"全 {len(view)} 行")
        else:
            self.query_status.setText(f"{len(view)} / {len(self.df)} 行")
        self.filtered.emit(view)

    # ---------- 検索 ----------
    def _build_search_box(self) -> QGroupBox:
        box = QGroupBox("値の検索（行・列インデックスを取得）")
        v = QVBoxLayout(box)
        form = QFormLayout()
        self.search_col = QComboBox()
        self.search_op = QComboBox()
        for label, key in OPERATORS.items():
            self.search_op.addItem(label, key)
        self.search_val = QLineEdit()
        self.search_val.returnPressed.connect(self.search)
        self.search_tol = QDoubleSpinBox()
        self.search_tol.setDecimals(6)
        self.search_tol.setRange(0, 1e12)
        self.search_tol.setToolTip("数値の「等しい」で許す誤差（0 なら完全一致）")
        form.addRow("列", self.search_col)
        form.addRow("条件", self.search_op)
        form.addRow("値", self.search_val)
        form.addRow("許容誤差", self.search_tol)
        v.addLayout(form)
        row = QHBoxLayout()
        btn = QPushButton("検索")
        btn.clicked.connect(self.search)
        copy = QPushButton("行インデックスをコピー")
        copy.clicked.connect(self._copy_rows)
        row.addWidget(btn)
        row.addWidget(copy)
        v.addLayout(row)
        self.results = QTreeWidget()
        self.results.setHeaderLabels(["結果", "値"])
        self.results.itemClicked.connect(self._result_clicked)
        v.addWidget(self.results, 1)
        self._last_rows: list = []
        return box

    def search(self):
        if self.view is None:
            return
        col = self.search_col.currentText()
        cols = None if col == ALL_COLUMNS else [col]
        hits = find_value(self.view, self.search_val.text(), cols,
                          self.search_op.currentData(), self.search_tol.value())
        rows, hcols = summarize_hits(hits)
        self._last_rows = rows
        self.results.clear()
        top = QTreeWidgetItem(self.results, [f"{len(hits)} 件見つかりました", ""])
        r = QTreeWidgetItem(self.results, [f"行インデックス ({len(rows)})",
                                           ", ".join(map(str, rows[:200]))])
        r.setToolTip(1, ", ".join(map(str, rows)))
        c = QTreeWidgetItem(self.results, [f"列 ({len(hcols)})", ", ".join(hcols)])
        cells = QTreeWidgetItem(self.results, ["セル一覧 (クリックで表に移動)", ""])
        for h in hits[:2000]:
            it = QTreeWidgetItem(cells, [f"行 {h.row_label} / 列 {h.column}", str(h.value)])
            it.setData(0, HIT_ROLE, (h.row_pos, h.col_pos))
        for it in (top, r, c, cells):
            it.setExpanded(True)

    def _result_clicked(self, item: QTreeWidgetItem, _col: int):
        pos = item.data(0, HIT_ROLE)
        if pos:
            self.cell_selected.emit(*pos)

    def _copy_rows(self):
        QApplication.clipboard().setText(", ".join(map(str, self._last_rows)))

    # ---------- データ差し替え ----------
    def set_dataframe(self, df: pd.DataFrame):
        self.df = df
        self.cond_tree.clear()
        self.expr.clear()
        self.results.clear()
        self.search_col.clear()
        self.search_col.addItems([ALL_COLUMNS] + [str(c) for c in df.columns])
        self._set_view(df)
