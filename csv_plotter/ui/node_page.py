"""2ページ目: ノードでデータ処理を組み立てる。

左: 操作パレット（pandas の名前）  中央: ノードエディタ  右: 選んだノードの設定と結果
"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QHBoxLayout, QLabel,
                               QPushButton, QSplitter, QTableView, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from csv_plotter import ops
from csv_plotter.graph.model import READ_CSV
from csv_plotter.ui.options_tree import OptionsTree
from csv_plotter.ui.pandas_model import PandasModel
from csv_plotter.ui.query_builder import QueryBuilder
from csv_plotter.ui.state import AppState
from csv_plotter.ui.node_editor import NodeScene, NodeView
from csv_plotter.data import datetime_columns, numeric_columns

MIME = "application/x-csvplotter-node"


class Palette(QTreeWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderLabels(["操作 (pandas の名前)"])
        self.setDragEnabled(True)
        self.setToolTip("ダブルクリックかドラッグでノードを追加")
        cats: dict[str, QTreeWidgetItem] = {}
        src = QTreeWidgetItem(self, ["入力"])
        it = QTreeWidgetItem(src, [READ_CSV])
        it.setData(0, Qt.UserRole, READ_CSV)
        it.setToolTip(0, "read_csv: CSV を読み込む")
        src.setExpanded(True)
        for cls in ops.all_operations():
            parent = cats.get(cls.category)
            if parent is None:
                parent = cats[cls.category] = QTreeWidgetItem(self, [cls.category])
                parent.setExpanded(True)
            it = QTreeWidgetItem(parent, [cls.key])
            it.setData(0, Qt.UserRole, cls.key)
            it.setToolTip(0, f"{cls.key}: {cls.summary}")

    def mimeData(self, items):
        md = QMimeData()
        key = items[0].data(0, Qt.UserRole) if items else None
        if key:
            md.setData(MIME, key.encode())
        return md

    def mimeTypes(self):
        return [MIME]


class NodePage(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.current: int | None = None
        lay = QHBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        lay.addWidget(split)

        self.palette = Palette()
        self.palette.itemDoubleClicked.connect(self._palette_double)
        split.addWidget(self.palette)

        center = QWidget()
        cv = QVBoxLayout(center)
        cv.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        for text, slot in (("全体を表示", lambda: self.view.fit()),
                           ("選択を削除 (Delete)", lambda: self.scene.delete_selected()),
                           ("pandas コードをコピー", self.copy_code)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addStretch(1)
        self.msg = QLabel("")
        bar.addWidget(self.msg)
        cv.addLayout(bar)
        self.scene = NodeScene(state.graph)
        self.scene.node_selected.connect(self._node_selected)
        self.scene.graph_changed.connect(self._graph_changed)
        self.scene.message.connect(self.msg.setText)
        self.view = NodeView(self.scene)
        cv.addWidget(self.view, 1)
        split.addWidget(center)

        right = QSplitter(Qt.Vertical)
        settings = QWidget()
        sv = QVBoxLayout(settings)
        head = QHBoxLayout()
        self.title = QLabel("ノードを選んでください")
        self.title.setStyleSheet("font-weight: bold; font-size: 14px;")
        head.addWidget(self.title, 1)
        self.help_btn = QPushButton("pandas ヘルプ")
        self.help_btn.clicked.connect(self._open_help)
        head.addWidget(self.help_btn)
        sv.addLayout(head)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        sv.addWidget(self.summary)
        self.options = OptionsTree()
        self.query = QueryBuilder()
        sv.addWidget(self.options, 1)
        sv.addWidget(self.query, 1)
        row = QHBoxLayout()
        self.enabled = QCheckBox("有効")
        self.enabled.setToolTip("オフにすると、この操作を飛ばして入力をそのまま通します")
        self.enabled.toggled.connect(self._toggle_enabled)
        apply_btn = QPushButton("適用して計算")
        apply_btn.setDefault(True)
        apply_btn.clicked.connect(self.apply)
        row.addWidget(self.enabled)
        row.addStretch(1)
        row.addWidget(apply_btn)
        sv.addLayout(row)
        right.addWidget(settings)

        prev = QWidget()
        pv = QVBoxLayout(prev)
        pv.setContentsMargins(0, 0, 0, 0)
        self.result = QLabel("")
        self.result.setWordWrap(True)
        pv.addWidget(self.result)
        self.preview = QTableView()
        self.preview_model = PandasModel()
        self.preview.setModel(self.preview_model)
        pv.addWidget(self.preview, 1)
        right.addWidget(prev)
        right.setStretchFactor(0, 3)
        right.setStretchFactor(1, 2)
        split.addWidget(right)
        split.setSizes([190, 760, 520])
        self._show_settings(None)

    # ---------- グラフ全体 ----------
    def reload_graph(self):
        self.scene.set_graph(self.state.graph)
        self.refresh_status()
        self.view.fit()

    def refresh_status(self):
        g = self.state.graph
        for nid, item in self.scene.items_by_id.items():
            df, err = g.cached(nid), g.error(nid)
            if err:
                item.set_status("⚠ " + err.split(":")[0][:30], True)
            elif df is not None:
                item.set_status(f"{len(df):,} 行 × {len(df.columns)} 列")
            else:
                item.set_status("")

    def add_node(self, key: str, opts=None, select=True) -> int:
        nid = self.scene.add_node(key, opts=opts)
        if select:
            self.scene.select(nid)
        return nid

    def _palette_double(self, item, _c):
        key = item.data(0, Qt.UserRole)
        if key:
            self.add_node(key)

    def _graph_changed(self):
        self.state.graph_changed.emit()
        self.refresh_status()
        if self.current is not None and self.current not in self.state.graph.nodes:
            self._node_selected(None)
        elif self.current is not None:
            self._refresh_settings_if_inputs_changed(self.current)
            self._show_result(self.current)

    def _refresh_settings_if_inputs_changed(self, nid):
        """線をつないだ/外した後、入力の列が変わっていれば設定欄を作り直す（入力中の値は残す）。"""
        n = self.state.graph.nodes[nid]
        if n.is_source:
            return
        src = self._input_df(nid)
        cols = tuple(str(c) for c in src.columns) if src is not None else ()
        if getattr(self, "_shown_cols", None) == (nid, cols):
            return
        if n.key == "query":
            shown = {**n.opts, **self.query.to_opts()}
        else:
            vals = {k: v for k, v in self.options.values().items() if v not in (None, "", [])}
            shown = {**n.opts, **vals}
        self._show_settings(nid, shown)

    # ---------- 選択中のノード ----------
    def _node_selected(self, nid):
        self.current = nid
        self._show_settings(nid)
        self._show_result(nid)
        self.state.select(nid)

    def _input_df(self, nid) -> pd.DataFrame | None:
        n = self.state.graph.nodes[nid]
        if not n.inputs or n.inputs[0] is None:
            return None
        df, _ = self.state.evaluate(n.inputs[0])
        return df

    def _show_settings(self, nid, values: dict | None = None):
        has = nid is not None
        for w in (self.help_btn, self.enabled):
            w.setEnabled(has)
        if not has:
            self.title.setText("ノードを選んでください")
            self.summary.setText("左の一覧からダブルクリック（またはドラッグ）でノードを追加し、"
                                 "出力 ● から入力 ● へドラッグしてつなぎます。")
            self.options.clear()
            self.query.hide()
            self.options.show()
            return
        n = self.state.graph.nodes[nid]
        self.title.setText(f"{n.key}  #{nid}")
        self.summary.setText("CSV を読み込みます" if n.is_source else ops.get(n.key).summary)
        self.enabled.blockSignals(True)
        self.enabled.setChecked(n.enabled)
        self.enabled.setEnabled(not n.is_source)
        self.enabled.blockSignals(False)
        src = self._input_df(nid) if not n.is_source else None
        cols = [str(c) for c in src.columns] if src is not None else []
        self._shown_cols = (nid, tuple(cols))
        nums = numeric_columns(src) if src is not None else []
        if n.key == "query":
            self.options.hide()
            self.query.show()
            self.query.load(values if values is not None else n.opts, cols, src)
        else:
            self.query.hide()
            self.options.show()
            self.options.build(n.options(), cols, nums,
                               values=values if values is not None else n.opts,
                               datetime_columns=[str(c) for c in datetime_columns(src)]
                               if src is not None else [])

    def _show_result(self, nid):
        if nid is None:
            self.result.setText("")
            self.preview_model.set_dataframe(pd.DataFrame())
            return
        df, err = self.state.evaluate(nid)
        self.refresh_status()
        if err:
            self.result.setText(f"⚠ エラー: {err}")
            self.result.setStyleSheet("color: #b00;")
            self.preview_model.set_dataframe(pd.DataFrame())
            return
        self.result.setStyleSheet("")
        from csv_plotter.settings import settings
        k = int(settings["preview_rows"])
        self.result.setText(f"結果: {len(df):,} 行 × {len(df.columns)} 列"
                            f"（先頭 {min(k, len(df)):,} 行を表示）")
        self.preview_model.set_dataframe(df.head(k))

    def apply(self):
        nid = self.current
        if nid is None:
            return
        n = self.state.graph.nodes[nid]
        if n.key == "query" and (msg := self.query.validate()):
            self.result.setText(f"⚠ 条件が未完成なので適用していません: {msg}")
            self.result.setStyleSheet("color: #b00;")
            return
        opts = self.query.to_opts() if n.key == "query" else self.options.values()
        self.state.graph.set_opts(nid, opts)
        self.scene.items_by_id[nid].update()
        self.state.graph_changed.emit()
        self._show_result(nid)
        if n.is_source:
            self._show_settings(nid)

    def _toggle_enabled(self, on: bool):
        if self.current is not None:
            self.state.graph.set_enabled(self.current, on)
            self.scene.items_by_id[self.current].update()
            self.state.graph_changed.emit()
            self._show_result(self.current)

    def _open_help(self):
        if self.current is None:
            return
        n = self.state.graph.nodes[self.current]
        url = ("https://pandas.pydata.org/docs/reference/api/pandas.read_csv.html"
               if n.is_source else ops.get(n.key).doc_url())
        QDesktopServices.openUrl(QUrl(url))

    def copy_code(self):
        QApplication.clipboard().setText(self.state.graph.script(self.current))
        self.msg.setText("pandas のコードをクリップボードにコピーしました")
