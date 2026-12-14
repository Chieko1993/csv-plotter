"""AND / OR 抽出の専用エディタ（query ノードの設定画面）。

  グループ同士: [どれか満たす (or) ▼]
  ├ グループ1  [すべて満たす (and) ▼]
  │   ├ [温度 ▼] [>= ▼] [20]      [ ] not
  │   └ [条件 ▼] [isin ▼] [1, 2]  [ ] not
  └ グループ2  [すべて満たす (and) ▼]
      └ ...
  式:  ((`温度` >= 20) and (`条件`.isin([1, 2]))) or (...)
  一致: 12,345 / 1,000,000 行
"""
from __future__ import annotations

from typing import Any

import pandas as pd
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from csv_plotter.dataops import (NO_VALUE_OPS, QUERY_OPERATORS, Condition, Group,
                                 apply_query, build_grouped_query)

COMBINE = [("すべて満たす (and)", "and"), ("どれか満たす (or)", "or")]
KIND = Qt.UserRole + 10


def _combine_box(value: str) -> QComboBox:
    cb = QComboBox()
    for label, key in COMBINE:
        cb.addItem(label, key)
    cb.setCurrentIndex(max(0, cb.findData(value)))
    return cb


class QueryBuilder(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.columns: list[str] = []
        self.input_df: pd.DataFrame | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)

        top = QHBoxLayout()
        top.addWidget(QLabel("グループ同士:"))
        self.top_combine = _combine_box("or")
        self.top_combine.currentIndexChanged.connect(self._changed)
        top.addWidget(self.top_combine, 1)
        v.addLayout(top)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["列 / グループ", "演算子", "値", "not"])
        self.tree.setColumnWidth(0, 190)
        self.tree.setColumnWidth(1, 150)
        self.tree.setColumnWidth(2, 110)
        self.tree.setColumnWidth(3, 36)
        v.addWidget(self.tree, 1)

        btns = QHBoxLayout()
        b1 = QPushButton("+ 条件")
        b1.setToolTip("選んでいるグループに条件を追加（AND/OR はグループの設定に従う）")
        b1.clicked.connect(lambda: self.add_condition())
        b2 = QPushButton("+ グループ")
        b2.setToolTip("新しいグループを追加（グループ同士の結合に従う）")
        b2.clicked.connect(lambda: self.add_group())
        b3 = QPushButton("削除")
        b3.clicked.connect(self.remove_selected)
        for b in (b1, b2, b3):
            btns.addWidget(b)
        v.addLayout(btns)

        self.manual = QCheckBox("式を直接編集する")
        self.manual.toggled.connect(self._manual_toggled)
        v.addWidget(self.manual)
        self.expr = QLineEdit()
        self.expr.setReadOnly(True)
        self.expr.setFont(QFont("Consolas", 9))
        self.expr.textEdited.connect(lambda _t: self._schedule_count())
        v.addWidget(self.expr)
        self.count = QLabel("")
        v.addWidget(self.count)

        self._timer = QTimer(self, singleShot=True, interval=300)
        self._timer.timeout.connect(self._update_count)

    # ---------- 組み立て ----------
    def add_group(self, combine: str = "and", with_condition: bool = True) -> QTreeWidgetItem:
        n = self.tree.topLevelItemCount() + 1
        g = QTreeWidgetItem(self.tree, [f"グループ {n}"])
        g.setData(0, KIND, "group")
        cb = _combine_box(combine)
        cb.currentIndexChanged.connect(self._changed)
        self.tree.setItemWidget(g, 1, cb)
        g.setExpanded(True)
        self.tree.setCurrentItem(g)
        if with_condition:
            self.add_condition(group=g)
        self._changed()
        return g

    def add_condition(self, column: str | None = None, op: str = "==", value: str = "",
                      negate: bool = False, group: QTreeWidgetItem | None = None):
        if group is None:
            cur = self.tree.currentItem()
            if cur is not None and cur.data(0, KIND) == "cond":
                cur = cur.parent()
            group = cur or (self.tree.topLevelItem(self.tree.topLevelItemCount() - 1)
                            if self.tree.topLevelItemCount() else None)
            if group is None:
                return self.add_group().child(0)
        it = QTreeWidgetItem(group)
        it.setData(0, KIND, "cond")
        col = QComboBox()
        col.addItems(self.columns)
        # 長い列名（「フロート高さ_mm」など）が切れないように
        col.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        col.setMinimumContentsLength(min(24, max([len(c) for c in self.columns] + [8])))
        col.view().setMinimumWidth(col.minimumSizeHint().width())
        col.currentTextChanged.connect(col.setToolTip)
        if column in self.columns:
            col.setCurrentText(column)
        opb = QComboBox()
        for label, key in QUERY_OPERATORS.items():
            opb.addItem(label, key)
        opb.setCurrentIndex(max(0, opb.findData(op)))
        val = QLineEdit(value)
        neg = QCheckBox()
        neg.setChecked(negate)
        neg.setToolTip("条件を反転 (~)")
        for w in (col, opb):
            w.currentIndexChanged.connect(self._changed)
        val.textChanged.connect(self._changed)
        neg.toggled.connect(self._changed)
        opb.currentIndexChanged.connect(
            lambda: val.setEnabled(opb.currentData() not in NO_VALUE_OPS))
        val.setEnabled(op not in NO_VALUE_OPS)
        self.tree.setItemWidget(it, 0, col)
        self.tree.setItemWidget(it, 1, opb)
        self.tree.setItemWidget(it, 2, val)
        self.tree.setItemWidget(it, 3, neg)
        group.setExpanded(True)
        self._changed()
        return it

    def remove_selected(self):
        it = self.tree.currentItem()
        if it is None:
            return
        parent = it.parent()
        if parent is None:
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(it))
            for i in range(self.tree.topLevelItemCount()):
                self.tree.topLevelItem(i).setText(0, f"グループ {i + 1}")
        else:
            parent.removeChild(it)
        self._changed()

    # ---------- 値の取り出し ----------
    def groups(self) -> list[Group]:
        out = []
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            conds = []
            for j in range(g.childCount()):
                c = g.child(j)
                w = [self.tree.itemWidget(c, k) for k in range(4)]
                col, op, val, neg = (w[0].currentText(), w[1].currentData(), w[2].text(),
                                     w[3].isChecked())
                if col and (op in NO_VALUE_OPS or val.strip()):
                    conds.append(Condition(col, op, val, neg))
            if conds:
                out.append(Group(conds, self.tree.itemWidget(g, 1).currentData()))
        return out

    def expression(self) -> str:
        if self.manual.isChecked():
            return self.expr.text()
        return build_grouped_query(self.groups(), self.top_combine.currentData())

    def incomplete_count(self) -> int:
        """入力しかけ（列はあるが値が空）で、式から外している条件の数。"""
        from csv_plotter.dataops import is_complete
        return sum(1 for g in self.groups() for c in g.conditions if not is_complete(c))

    def validate(self) -> str | None:
        """適用できない（式が作れない）ときはその理由を返す。"""
        if self.manual.isChecked():
            return None
        try:
            self.expression()
        except ValueError as e:
            return str(e)
        return None

    def to_opts(self) -> dict[str, Any]:
        state = {"combine": self.top_combine.currentData(), "manual": self.manual.isChecked(),
                 "groups": [{"combine": g.combine,
                             "conditions": [c.__dict__ for c in g.conditions]}
                            for g in self.groups()]}
        try:
            expr = self.expression()
        except ValueError:
            expr = self.expr.text() if self.manual.isChecked() else ""
        return {"expr": expr, "builder": state}

    def load(self, opts: dict[str, Any], columns: list[str], input_df: pd.DataFrame | None):
        self.columns = [str(c) for c in columns]
        self.input_df = input_df
        self.tree.clear()
        st = opts.get("builder") or {}
        self.top_combine.blockSignals(True)
        self.top_combine.setCurrentIndex(max(0, self.top_combine.findData(
            st.get("combine", "or"))))
        self.top_combine.blockSignals(False)
        for g in st.get("groups", []):
            item = self.add_group(g.get("combine", "and"), with_condition=False)
            for c in g.get("conditions", []):
                self.add_condition(c.get("column"), c.get("op", "=="), c.get("value", ""),
                                   c.get("negate", False), group=item)
        if not st.get("groups") and not opts.get("expr"):
            self.add_group()
        self.manual.setChecked(bool(st.get("manual")) or
                               (bool(opts.get("expr")) and not st.get("groups")))
        if self.manual.isChecked():
            self.expr.setText(opts.get("expr", ""))
        self._changed()

    # ---------- 表示更新 ----------
    def _manual_toggled(self, on: bool):
        self.expr.setReadOnly(not on)
        self.tree.setEnabled(not on)
        self._changed()

    def _changed(self, *_):
        if not self.manual.isChecked():
            self.expr.setPlaceholderText("条件が未入力です（このままだと全行をそのまま通します）")
            try:
                self.expr.setText(self.expression())
                self.expr.setStyleSheet("")
            except ValueError as e:
                self.expr.setText(str(e))
                self.expr.setStyleSheet("color: #b00;")
        self._schedule_count()
        self.changed.emit()

    def _schedule_count(self):
        self._timer.start()

    def _update_count(self):
        df = self.input_df
        if df is None:
            self.count.setText("（入力がつながると一致件数を表示します）")
            return
        try:
            expr = self.expression() if not self.manual.isChecked() else self.expr.text()
        except ValueError as e:  # between に値を1つだけ入れた途中など
            self.count.setText(f"入力途中: {e}")
            self.count.setStyleSheet("color: #a60;")
            return
        skipped = self.incomplete_count()
        note = f"（未入力の条件 {skipped} 個は無視）" if skipped and not self.manual.isChecked() else ""
        if not expr.strip():
            self.count.setText(f"条件なし: 全 {len(df):,} 行{note}")
            self.count.setStyleSheet("color: #a60;" if note else "")
            return
        try:
            n = len(apply_query(df, expr))
            self.count.setText(f"一致: {n:,} / {len(df):,} 行{note}")
            self.count.setStyleSheet("color: #a60;" if note else "")
        except Exception as e:  # noqa: BLE001
            self.count.setText(f"式のエラー: {type(e).__name__}: {e}")
            self.count.setStyleSheet("color: #b00;")
