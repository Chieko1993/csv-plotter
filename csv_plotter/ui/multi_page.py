"""「複数グラフ」ページ: 別々のノードのデータをレイヤーとして同じ軸に重ねる。"""
from __future__ import annotations

import time

import pandas as pd
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox,
                               QDoubleSpinBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSplitter, QTableWidget,
                               QVBoxLayout, QWidget)

from csv_plotter import multi
from csv_plotter.multi import KINDS, LINESTYLES, MARKERS, USES_X, Layer
from csv_plotter.render import save_figure
from csv_plotter.ui.graph_page import FitCanvas
from csv_plotter.ui.options_tree import OptionsTree
from csv_plotter.ui.state import AppState, busy

COLS = ["✔", "名前", "ノード（データ）", "X の列", "Y の列", "色", "色の列（連続）", "マーカー",
        "線", "太さ", "右軸"]
C_VIS, C_NAME, C_NODE, C_X, C_Y, C_COLOR, C_CMAP, C_MARK, C_LS, C_W, C_RIGHT = range(len(COLS))


class MultiGraphPage(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.layers: list[Layer] = []
        self._graph_id = None
        self._loading = False
        self.figure = Figure(figsize=(7, 5))

        lay = QHBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        lay.addWidget(split)

        left = QWidget()
        lv = QVBoxLayout(left)
        row = QHBoxLayout()
        row.addWidget(QLabel("グラフの種類"))
        self.kind = QComboBox()
        for k, label in KINDS.items():
            self.kind.addItem(label, k)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        row.addWidget(self.kind, 1)
        lv.addLayout(row)
        lv.addWidget(QLabel("レイヤー（上から順に描きます。それぞれ別のノードのデータを選べます）"))
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        for c, w in ((C_NAME, 140), (C_NODE, 200), (C_X, 110), (C_Y, 110)):
            h.setSectionResizeMode(c, QHeaderView.Interactive)
            self.table.setColumnWidth(c, w)
        lv.addWidget(self.table, 2)
        # 色・マーカー・線・太さは普段は隠しておく（チェックか、行のダブルクリックで出す）
        self.details = QCheckBox("色・マーカー・線の列も表示（行のダブルクリックでも開きます）")
        self.details.toggled.connect(self._show_details)
        lv.addWidget(self.details)
        self.table.cellDoubleClicked.connect(lambda *_: self.details.setChecked(True))
        self._show_details(False)
        btns = QHBoxLayout()
        for text, slot, tip in (("+ レイヤー", self.add_layer, "レイヤーを追加"),
                                ("複製", self.duplicate_layer, "選んだレイヤーを複製"),
                                ("削除", self.remove_layer, "選んだレイヤーを削除"),
                                ("↑", lambda: self.move_layer(-1), "前に描く"),
                                ("↓", lambda: self.move_layer(1), "後に描く（上に重なる）")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            btns.addWidget(b)
        lv.addLayout(btns)
        lv.addWidget(QLabel("全体の設定（軸・タイトル・凡例・保存）"))
        self.options = OptionsTree()
        self.options.itemChanged.connect(lambda *_: self.store())
        lv.addWidget(self.options, 2)
        self.est = QLabel("")
        self.est.setWordWrap(True)
        lv.addWidget(self.est)
        row = QHBoxLayout()
        draw = QPushButton("描画")
        draw.setDefault(True)
        draw.clicked.connect(self.draw)
        save = QPushButton("保存 (PNG/PDF)...")
        save.clicked.connect(self.save)
        row.addWidget(draw)
        row.addWidget(save)
        lv.addLayout(row)
        split.addWidget(left)

        self.plot_area = QWidget()
        self.plot_layout = QVBoxLayout(self.plot_area)
        self.canvas = FitCanvas(self.figure)
        self.nav = NavigationToolbar2QT(self.canvas, self.plot_area)
        self.plot_layout.addWidget(self.nav)
        self.plot_layout.addWidget(self.canvas, 1)
        split.addWidget(self.plot_area)
        split.setSizes([720, 760])

        state.graph_changed.connect(self._graph_changed)
        self._build_options()

    DETAIL_COLS = (C_COLOR, C_CMAP, C_MARK, C_LS, C_W)

    def _show_details(self, on: bool) -> None:
        for c in self.DETAIL_COLS:
            self.table.setColumnHidden(c, not on)

    # ---------- 保存（ノードの流れの json に一緒に入れる） ----------
    def kind_key(self) -> str:
        return self.kind.currentData()

    def store(self) -> None:
        if self._loading:
            return
        try:
            opts = self.options.values()
        except Exception:  # noqa: BLE001
            opts = {}
        new = {"kind": self.kind_key(), "layers": [lay.to_dict() for lay in self.layers],
               "options": opts}
        if self.state.graph.extra.get("multi") != new:
            self.state.graph.extra["multi"] = new
            w = self.window()
            if hasattr(w, "dirty") and self.layers:
                w.dirty = True          # 終了するときに「保存しますか」と聞くように

    def _graph_changed(self):
        g = self.state.graph
        if id(g) != self._graph_id:      # 流れを開いた / 新しくなった → 保存されていた設定を読む
            self._graph_id = id(g)
            data = g.extra.get("multi") or {}
            self._loading = True
            try:
                i = self.kind.findData(data.get("kind", "scatter"))
                self.kind.blockSignals(True)
                self.kind.setCurrentIndex(max(0, i))
                self.kind.blockSignals(False)
                self.layers = [Layer.from_dict(d) for d in data.get("layers", [])]
                self._build_options(data.get("options"))
            finally:
                self._loading = False
        self._fill_table()

    # ---------- レイヤーの表 ----------
    def _node_columns(self, nid) -> list[str]:
        if nid is None or nid not in self.state.graph.nodes:
            return []
        df = self.state.graph.cached(nid)
        if df is None:
            df, _ = self.state.evaluate(nid)
        return [str(c) for c in df.columns] if df is not None else []

    def _fill_table(self):
        uses_x = self.kind_key() in USES_X
        self.table.setColumnHidden(C_X, not uses_x)
        self.table.setColumnHidden(C_RIGHT, not uses_x)
        self.table.setColumnHidden(C_MARK, self.kind_key() not in USES_X)
        self.table.setColumnHidden(C_LS, self.kind_key() != "line")
        self.table.setColumnHidden(C_CMAP, self.kind_key() != "scatter")
        self.table.horizontalHeaderItem(C_Y).setText("Y の列" if uses_x else "値の列")
        self.table.horizontalHeaderItem(C_W).setText(
            "点の大きさ" if self.kind_key() == "scatter" else "太さ")
        sel = self.table.currentRow()
        self.table.setRowCount(len(self.layers))
        nodes = self.state.graph.topological()
        for r, layer in enumerate(self.layers):
            vis = QCheckBox()
            vis.setChecked(layer.visible)
            vis.toggled.connect(lambda on, r=r: self._set(r, "visible", on))
            self.table.setCellWidget(r, C_VIS, _centered(vis))
            name = QLineEdit(layer.label)
            name.setPlaceholderText(self._default_label(layer))
            name.editingFinished.connect(lambda r=r, w=name: self._set(r, "label", w.text()))
            self.table.setCellWidget(r, C_NAME, name)
            node = QComboBox()
            node.addItem("(選ぶ)", None)
            for nid in nodes:
                node.addItem(self.state.label(nid), nid)
            node.setCurrentIndex(max(0, node.findData(layer.node)))
            node.currentIndexChanged.connect(
                lambda _i, r=r, w=node: self._set(r, "node", w.currentData(), refill=True))
            self.table.setCellWidget(r, C_NODE, node)
            cols = self._node_columns(layer.node)
            for c, key in ((C_X, "x"), (C_Y, "y")):
                cb = QComboBox()
                cb.addItem("(選ぶ)", None)
                for col in cols:
                    cb.addItem(col, col)
                cb.setCurrentIndex(max(0, cb.findData(getattr(layer, key))))
                cb.currentIndexChanged.connect(
                    lambda _i, r=r, k=key, w=cb: self._set(r, k, w.currentData(), refill=True))
                self.table.setCellWidget(r, c, cb)
            color = QPushButton(" " if layer.color else "自動")
            if layer.color:
                color.setStyleSheet(f"background-color: {layer.color};")
            color.setToolTip("クリックで色を選ぶ（右クリックで自動に戻す）")
            color.clicked.connect(lambda _c=False, r=r: self._pick_color(r))
            color.setContextMenuPolicy(Qt.CustomContextMenu)
            color.customContextMenuRequested.connect(
                lambda _p, r=r: self._set(r, "color", "", refill=True))
            self.table.setCellWidget(r, C_COLOR, color)
            cm = QComboBox()
            cm.setToolTip("時刻や数値の列を選ぶと、その値で点の色を連続的に変えます"
                          "（色の範囲は全レイヤー共通。カラーマップは下の設定で）")
            cm.addItem("(使わない)", None)
            df = self.state.graph.cached(layer.node) if layer.node in self.state.graph.nodes \
                else None
            for col in cols:
                if df is None or col not in df.columns or (
                        pd.api.types.is_numeric_dtype(df[col])
                        or pd.api.types.is_datetime64_any_dtype(df[col])):
                    cm.addItem(col, col)
            cm.setCurrentIndex(max(0, cm.findData(layer.cmap_col)))
            cm.currentIndexChanged.connect(
                lambda _i, r=r, w=cm: self._set(r, "cmap_col", w.currentData()))
            self.table.setCellWidget(r, C_CMAP, cm)
            mk = QComboBox()
            mk.addItems(list(MARKERS))
            mk.setCurrentText(layer.marker if layer.marker in MARKERS else "●")
            mk.currentTextChanged.connect(lambda t, r=r: self._set(r, "marker", t))
            self.table.setCellWidget(r, C_MARK, mk)
            ls = QComboBox()
            ls.addItems(list(LINESTYLES))
            ls.setCurrentText(layer.linestyle if layer.linestyle in LINESTYLES else "実線")
            ls.currentTextChanged.connect(lambda t, r=r: self._set(r, "linestyle", t))
            self.table.setCellWidget(r, C_LS, ls)
            w = QDoubleSpinBox()
            w.setRange(0.1, 50)
            w.setSingleStep(0.5)
            w.setValue(layer.width)
            w.valueChanged.connect(lambda v, r=r: self._set(r, "width", float(v)))
            self.table.setCellWidget(r, C_W, w)
            right = QCheckBox()
            right.setChecked(layer.right_axis)
            right.toggled.connect(lambda on, r=r: self._set(r, "right_axis", on))
            self.table.setCellWidget(r, C_RIGHT, _centered(right))
        if 0 <= sel < len(self.layers):
            self.table.selectRow(sel)
        self.update_estimate()

    def _default_label(self, layer: Layer) -> str:
        g = self.state.graph
        if layer.node in g.nodes:
            n = g.nodes[layer.node]
            base = n.name or f"{n.key} #{n.id}"
            return f"{base}: {layer.y}" if layer.y else base
        return "（自動）"

    def label_of(self, layer: Layer) -> str:
        return layer.label.strip() or self._default_label(layer)

    def _set(self, r: int, key: str, value, refill: bool = False):
        if not 0 <= r < len(self.layers):
            return
        setattr(self.layers[r], key, value)
        if key == "node":   # ノードを変えたら、同じ名前の列がなければ選び直してもらう
            cols = self._node_columns(value)
            for k in ("x", "y", "cmap_col"):
                if getattr(self.layers[r], k) not in cols:
                    setattr(self.layers[r], k, None)
        self.store()
        if refill:
            self._fill_table()
            self.table.selectRow(r)
        else:
            self.update_estimate()

    def _pick_color(self, r: int):
        cur = QColor(self.layers[r].color) if self.layers[r].color else QColor("#1f77b4")
        c = QColorDialog.getColor(cur, self, "レイヤーの色")
        if c.isValid():
            self._set(r, "color", c.name(), refill=True)

    def add_layer(self):
        """新しいレイヤー: 前のレイヤーの列を引き継ぎ、ノードは選んでいるノード（なければ前と同じ）。"""
        prev = self.layers[-1] if self.layers else None
        nid = self.state.current if self.state.current in self.state.graph.nodes else (
            prev.node if prev else None)
        layer = Layer(node=nid, marker="なし" if self.kind_key() == "line" else "●")
        cols = self._node_columns(nid)
        if prev:
            layer.x = prev.x if prev.x in cols else None
            layer.y = prev.y if prev.y in cols else None
        elif cols:
            df = self.state.graph.cached(nid)
            nums = [c for c in cols if df is not None and pd.api.types.is_numeric_dtype(df[c])]
            if self.kind_key() in USES_X:
                layer.x = cols[0]
                layer.y = next((c for c in nums if c != cols[0]), None)
            else:
                layer.y = nums[0] if nums else None
        self.layers.append(layer)
        self.store()
        self._fill_table()
        self.table.selectRow(len(self.layers) - 1)

    def duplicate_layer(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.layers):
            self.layers.insert(r + 1, Layer.from_dict(self.layers[r].to_dict()))
            self.layers[r + 1].color = ""
            self.store()
            self._fill_table()
            self.table.selectRow(r + 1)

    def remove_layer(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.layers):
            del self.layers[r]
            self.store()
            self._fill_table()

    def move_layer(self, d: int):
        r = self.table.currentRow()
        t = r + d
        if 0 <= r < len(self.layers) and 0 <= t < len(self.layers):
            self.layers[r], self.layers[t] = self.layers[t], self.layers[r]
            self.store()
            self._fill_table()
            self.table.selectRow(t)

    # ---------- 全体の設定 ----------
    def _kind_changed(self, *_):
        self._build_options(self._current_options())
        self.store()
        self._fill_table()

    def _current_options(self) -> dict:
        try:
            return self.options.values()
        except Exception:  # noqa: BLE001
            return {}

    def _build_options(self, values: dict | None = None):
        opts = multi.common_options(self.kind_key())
        keys = {o.key for o in opts}
        vals = {k: v for k, v in (values or {}).items() if k in keys}
        self.options.build(opts, [], [], values=vals or None)

    # ---------- 描画 ----------
    def items(self):
        out = []
        for layer in self.layers:
            df = None
            if layer.visible and layer.node in self.state.graph.nodes:
                df, err = self.state.evaluate(layer.node)
                if err:
                    raise ValueError(f"レイヤー「{self.label_of(layer)}」のノードでエラー: {err}")
            out.append((layer, self.label_of(layer), df))
        return out

    def update_estimate(self):
        try:
            n = multi.estimate_points(self.kind_key(), [
                (lay, "", self.state.graph.cached(lay.node)) for lay in self.layers],
                self._current_options())
        except Exception:  # noqa: BLE001
            return
        shown = sum(1 for lay in self.layers if lay.visible)
        self.est.setText(f"レイヤー {shown} 個、描く点は合計 約 {n:,} 点"
                         if self.layers else "「+ レイヤー」でレイヤーを追加してください")

    def draw(self):
        self.store()
        opts = self._current_options()
        from csv_plotter import crash
        crash.breadcrumb(f"複数グラフ 描画 開始: {self.kind_key()}, レイヤー {len(self.layers)} 個")
        t0 = time.perf_counter()
        try:
            with busy():
                fig = multi.render_layers(self.kind_key(), self.items(), opts, self.figure)
                self.canvas.draw()
                try:
                    fig.tight_layout()
                except Exception:  # noqa: BLE001
                    pass
                self.canvas.draw()
        except Exception as e:  # noqa: BLE001
            msg = str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"
            crash.breadcrumb(f"複数グラフ 描画 エラー: {type(e).__name__}")
            QMessageBox.critical(self, "描画エラー", msg)
            return
        dt = time.perf_counter() - t0
        crash.breadcrumb(f"複数グラフ 描画 終了: {dt:.1f} 秒")
        notes = getattr(fig, "_notes", [])
        self.update_estimate()
        self.est.setText(self.est.text() + f"\n前回の描画: {dt:.1f} 秒"
                         + "".join(f"\n⚠ {n}" for n in notes))

    def save(self):
        if not self.figure.axes:
            QMessageBox.information(self, "保存", "先に「描画」してください")
            return
        path, flt = QFileDialog.getSaveFileName(self, "グラフを保存", "multi_graph.png",
                                                "PNG (*.png);;PDF (*.pdf)")
        if not path:
            return
        from pathlib import Path
        if Path(path).suffix.lower() not in (".png", ".pdf"):
            path += ".pdf" if "PDF" in flt else ".png"
        o = self._current_options()
        size = (float(o.get("save_width") or 0), float(o.get("save_height") or 0))
        try:
            save_figure(self.figure, path, dpi=int(o.get("dpi", 200)),
                        size=size if any(size) else None)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "保存エラー", str(e))
            return
        w = self.window()
        if hasattr(w, "statusBar"):
            w.statusBar().showMessage(f"保存しました: {path}", 8000)


def _centered(w: QWidget) -> QWidget:
    box = QWidget()
    h = QHBoxLayout(box)
    h.setContentsMargins(0, 0, 0, 0)
    h.addWidget(w)
    h.setAlignment(Qt.AlignCenter)
    return box
