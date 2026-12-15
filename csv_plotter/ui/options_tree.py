"""Option 定義からオプション編集ツリーを自動で組み立てるウィジェット。"""
from __future__ import annotations

from typing import Any, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox,
                               QFileDialog, QHBoxLayout, QLineEdit, QPushButton,
                               QSpinBox, QTreeWidget, QTreeWidgetItem, QWidget)

from csv_plotter.options import (BOOL, CHOICE, COLUMN, COLUMNS, FILE, FLOAT,
                                 INT, MULTICHOICE, TEXT, Option)

NONE_LABEL = "(なし)"


class OptionsTree(QTreeWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setColumnCount(2)
        self.setHeaderLabels(["オプション", "値"])
        self.setColumnWidth(0, 230)
        self._getters: dict[str, Any] = {}
        self._conds: list[tuple[QTreeWidgetItem, str, set]] = []
        # open_groups を決めると、そのグループだけ最初に開く（グラフページ用）。
        # 開け閉めした状態は、作り直しても覚えておく
        self.open_groups: set[str] | None = None
        self._expanded: dict[str, bool] = {}
        self.itemExpanded.connect(lambda it: self._remember_expand(it, True))
        self.itemCollapsed.connect(lambda it: self._remember_expand(it, False))
        self._dts: set[str] = set()
        self.itemChanged.connect(lambda *_: None if getattr(self, "_building", False)
                                 else self._refresh_visible())

    def _remember_expand(self, item, state: bool):
        if item.parent() is None and not getattr(self, "_building", False):
            self._expanded[item.text(0)] = state

    def resizeEvent(self, e):
        """狭いときは名前の列を縮めて、値（プルダウンなど）が切れないようにする。"""
        super().resizeEvent(e)
        w = self.viewport().width()
        self.setColumnWidth(0, max(140, min(230, int(w * 0.5))))

    def build(self, options: Sequence[Option], columns: Sequence[str],
              numeric_columns: Sequence[str], values: dict[str, Any] | None = None,
              datetime_columns: Sequence[str] = (),
              preferred_columns: Sequence[str] = ()) -> None:
        """values を渡すと、その値を初期状態にする（保存済みノードの設定など）。"""
        from dataclasses import replace
        if values:
            options = [replace(o, default=values[o.key]) if o.key in values else o
                       for o in options]
        self._building = True
        self._dts = {str(c) for c in datetime_columns}
        self._col_keys = [o.key for o in options if o.kind in (COLUMN, COLUMNS)]
        self.clear()
        self._getters.clear()
        self._conds = []
        self._auto_col = 0
        self._preferred = [str(c) for c in preferred_columns]
        groups: dict[str, QTreeWidgetItem] = {}
        for opt in options:
            parent = groups.get(opt.group)
            if parent is None:
                parent = QTreeWidgetItem(self, [opt.group])
                parent.setFirstColumnSpanned(True)
                # 「細かい設定」のグループは最初は閉じておく（ツリーを短く）
                if opt.group in self._expanded:
                    parent.setExpanded(self._expanded[opt.group])
                elif self.open_groups is not None:
                    parent.setExpanded(opt.group in self.open_groups)
                else:
                    parent.setExpanded(not opt.group.startswith("細かい"))
                groups[opt.group] = parent
            cols = list(numeric_columns if opt.numeric_only else columns)
            if opt.numeric_only and opt.datetime_ok and datetime_columns:
                ok = set(numeric_columns) | set(datetime_columns)
                cols = [c for c in columns if c in ok]
            if opt.kind == COLUMNS:
                if isinstance(opt.default, (list, tuple)):
                    cols += [c for c in opt.default if c not in cols]
                self._add_columns(parent, opt, cols)
            elif opt.kind == MULTICHOICE:
                self._add_columns(parent, opt, [str(c) for c in opt.choices],
                                  checked=set(map(str, opt.default or [])))
            else:
                item = QTreeWidgetItem(parent, [opt.label])
                item.setData(0, Qt.UserRole, opt.key)
                # 名前が長くて切れても、マウスを乗せれば全部読めるように
                item.setToolTip(0, opt.label + (f"\n{opt.help}" if opt.help else ""))
                widget, getter = self._make_editor(opt, cols)
                self.setItemWidget(item, 1, widget)
                self._getters[opt.key] = getter
                if opt.show_if:
                    self._conds.append((item, opt.show_if[0], set(map(str, opt.show_if[1]))))
                if isinstance(widget, QComboBox) and opt.kind in (CHOICE, COLUMN):
                    widget.currentIndexChanged.connect(self._refresh_visible)
        self._refresh_visible()
        self._building = False

    def _refresh_visible(self, *_):
        """show_if の付いたオプションを、選んだ値に合わせて出したり隠したりする。"""
        for item, key, allowed in self._conds:
            if key == "@datetime":   # 列のどれかに日時の列を選んでいるときだけ
                item.setHidden(not self._uses_datetime())
                continue
            g = self._getters.get(key)
            item.setHidden(g is not None and str(g()) not in allowed)

    def _uses_datetime(self) -> bool:
        for k in getattr(self, "_col_keys", []):
            g = self._getters.get(k)
            v = g() if g else None
            vals = v if isinstance(v, list) else [v]
            if any(x in self._dts for x in vals if x is not None):
                return True
        return False

    def _add_columns(self, parent, opt: Option, cols: list[str],
                     checked: set[str] | None = None) -> None:
        node = QTreeWidgetItem(parent, [opt.label])
        if opt.help:
            node.setToolTip(0, opt.help)
        node.setExpanded(True)
        children = []
        for i, c in enumerate(cols):
            ch = QTreeWidgetItem(node, [c])
            ch.setFlags(ch.flags() | Qt.ItemIsUserCheckable)
            first = (next((p for p in self._preferred if p in cols), cols[0])
                     if cols else None)
            on = ((opt.default == "first" and c == first) or (checked is not None and c in checked)
                  or (isinstance(opt.default, (list, tuple)) and c in opt.default))
            ch.setCheckState(0, Qt.Checked if on else Qt.Unchecked)
            children.append(ch)
        self._getters[opt.key] = lambda: [
            ch.text(0) for ch in children if ch.checkState(0) == Qt.Checked]

    def _make_editor(self, opt: Option, cols: list[str]):
        if opt.kind == COLUMN:
            w = QComboBox()
            items = ([NONE_LABEL] if opt.optional else []) + cols
            if opt.default and opt.default not in items and opt.default != "first":
                items.append(str(opt.default))
            w.addItems(items)
            if opt.default in items:
                w.setCurrentText(opt.default)
            elif not opt.optional and cols:
                # X と Y が同じ列にならないよう、必須の列は順番に別の列を選んでおく。
                # ID・連番や区分(性別など)より、普通の測定値の列を先に選ぶ
                order = [c for c in self._preferred if c in cols] + \
                    [c for c in cols if c not in self._preferred]
                w.setCurrentText(order[min(self._auto_col, len(order) - 1)])
                self._auto_col += 1
            return w, (lambda: None if w.currentText() in ("", NONE_LABEL)
                       else w.currentText())
        if opt.kind == CHOICE:
            w = QComboBox()
            w.addItems([str(c) for c in opt.choices])
            if opt.default is not None:
                w.setCurrentText(str(opt.default))
            choices = list(opt.choices)
            return w, lambda: choices[w.currentIndex()] if choices else None
        if opt.kind == BOOL:
            w = QCheckBox()
            w.setChecked(bool(opt.default))
            return w, w.isChecked
        if opt.kind == INT:
            w = QSpinBox()
            w.setRange(int(opt.minimum if opt.minimum is not None else -10**9),
                       int(opt.maximum if opt.maximum is not None else 10**9))
            w.setSingleStep(int(opt.step or 1))
            w.setValue(int(opt.default or 0))
            return w, w.value
        if opt.kind == FLOAT:
            w = QDoubleSpinBox()
            step = opt.step or 0.1
            whole = float(opt.default or 0).is_integer()
            w.setDecimals(0 if step >= 1 and whole else 1 if step >= 0.1 else
                          2 if step >= 0.01 else 3)
            w.setRange(opt.minimum if opt.minimum is not None else -1e12,
                       opt.maximum if opt.maximum is not None else 1e12)
            w.setSingleStep(opt.step or 0.1)
            w.setValue(float(opt.default or 0.0))
            return w, w.value
        if opt.kind == FILE:
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            edit = QLineEdit(str(opt.default or ""))
            btn = QPushButton("参照...")

            def browse():
                path, _ = QFileDialog.getOpenFileName(self, opt.label, "",
                                                      "CSV (*.csv);;すべて (*.*)")
                if path:
                    edit.setText(path)
            btn.clicked.connect(browse)
            h.addWidget(edit, 1)
            h.addWidget(btn)
            return w, edit.text
        if opt.kind == TEXT:
            w = QLineEdit(str(opt.default or ""))
            return w, w.text
        raise ValueError(opt.kind)

    def values(self) -> dict[str, Any]:
        return {k: g() for k, g in self._getters.items()}

    def is_shown(self, key: str) -> bool:
        """テスト用: そのオプションが今ツリーに見えているか。"""
        return not any(item.isHidden() for item, *_ in self._conds
                       if item.data(0, Qt.UserRole) == key)
