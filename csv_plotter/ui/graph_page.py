"""3ページ目: グラフ描画（設定・見積もり・保存）。"""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QSplitter, QVBoxLayout,
                               QWidget)

from csv_plotter import plots
from csv_plotter.data import datetime_columns, numeric_columns
from csv_plotter.estimate import estimate, update_speed_factor
from csv_plotter.render import render, save_figure
from csv_plotter.settings import settings
from csv_plotter.ui.options_tree import OptionsTree
from csv_plotter.ui.state import AppState, NodeCombo, busy


class GraphPage(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.df: pd.DataFrame | None = None
        self.figure = Figure(figsize=(7, 5))
        self.canvas = self.nav = None
        self._last_est = None

        lay = QHBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        lay.addWidget(split)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.addWidget(QLabel("描くデータ（ノード）"))
        self.combo = NodeCombo(state)
        self.combo.currentIndexChanged.connect(self._source_changed)
        lv.addWidget(self.combo)
        lv.addWidget(QLabel("グラフの種類"))
        self.kind = QComboBox()
        for cls in plots.all_plot_types():
            self.kind.addItem(cls.label, cls.key)
        self.kind.currentIndexChanged.connect(self.rebuild_options)
        lv.addWidget(self.kind)
        self.options = OptionsTree()
        self.options.itemChanged.connect(lambda *_: self._schedule_estimate())
        lv.addWidget(self.options, 1)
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
        self._set_canvas(self.figure)
        split.addWidget(self.plot_area)
        split.setSizes([400, 1000])

        self._timer = QTimer(self, singleShot=True, interval=400)
        self._timer.timeout.connect(self.update_estimate)
        self._poll = QTimer(self, interval=700)   # ウィジェット操作でも見積もりを更新
        self._poll.timeout.connect(self._poll_options)
        self._poll.start()
        self._last_opts = None
        state.node_selected.connect(self.combo.set_id)
        self.rebuild_options()

    # ---------- 入力 ----------
    def plot_type(self):
        return plots.get(self.kind.currentData())

    def _source_changed(self, *_):
        if not self.isVisible():
            self._dirty = True
            return
        self._load_source()

    def showEvent(self, e):
        super().showEvent(e)
        self._load_source()

    def _load_source(self):
        df, err = self.state.evaluate(self.combo.current_id())
        changed_cols = (df is None) != (self.df is None) or (
            df is not None and self.df is not None and list(df.columns) != list(self.df.columns))
        self.df = df
        if err:
            self.est.setText(f"⚠ {err}")
        if changed_cols:
            self.rebuild_options()
        else:
            self.update_estimate()

    def rebuild_options(self, *_):
        df = self.df
        cols = [str(c) for c in df.columns] if df is not None else []
        nums = numeric_columns(df) if df is not None else []
        dts = [str(c) for c in datetime_columns(df)] if df is not None else []
        self.options.build(settings.apply_option_defaults(self.plot_type().all_options()),
                           cols, nums, datetime_columns=dts)
        self._last_opts = None
        self.update_estimate()

    # ---------- 見積もり ----------
    def _schedule_estimate(self):
        self._timer.start()

    def _poll_options(self):
        if not self.isVisible():
            return
        try:
            o = self.options.values()
        except Exception:  # noqa: BLE001
            return
        if o != self._last_opts:
            self._last_opts = o
            self.update_estimate()

    def update_estimate(self):
        if self.df is None:
            self.est.setText("描くデータを選んでください（ノードページで作った結果を選べます）")
            return
        try:
            e = estimate(self.plot_type(), self.df, self.options.values(),
                         float(settings["speed_factor"]))
        except Exception as ex:  # noqa: BLE001
            self.est.setText(f"見積もりできません: {ex}")
            return
        self._last_est = e
        warn = "\n⚠ 重い見込みです。「描画する最大点数」を減らすか、ノードで絞り込むと速くなります。" \
            if e.heavy else ""
        self.est.setText(e.text() + warn)
        self.est.setStyleSheet("color: #b45f06;" if e.heavy else "")

    # ---------- 描画・保存 ----------
    def _set_canvas(self, fig: Figure):
        for w in (self.nav, self.canvas):
            if w is not None:
                self.plot_layout.removeWidget(w)
                w.deleteLater()
        self.figure = fig
        self.canvas = FigureCanvasQTAgg(fig)
        self.nav = NavigationToolbar2QT(self.canvas, self.plot_area)
        self.plot_layout.addWidget(self.nav)
        self.plot_layout.addWidget(self.canvas, 1)

    def draw(self):
        if self.df is None:
            QMessageBox.information(self, "CSV Plotter", "描くデータを選んでください")
            return
        cls = self.plot_type()
        opts = self.options.values()
        est = estimate(cls, self.df, opts, 1.0)
        t0 = time.perf_counter()
        try:
            with busy():
                fig = render(cls, self.df, opts, None if cls.figure_level else self.figure)
                if fig is not self.figure:
                    self._set_canvas(fig)
                self.canvas.draw()
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "描画エラー", f"{type(e).__name__}: {e}")
            return
        actual = time.perf_counter() - t0
        settings["speed_factor"] = update_speed_factor(float(settings["speed_factor"]),
                                                       est.seconds, actual)
        settings.save()
        self.update_estimate()
        self.est.setText(self.est.text() + f"\n前回の実測: {actual:.1f} 秒")

    def save(self):
        nid = self.combo.current_id()
        stem = f"graph_{nid}" if nid else "graph"
        path, flt = QFileDialog.getSaveFileName(self, "グラフを保存", f"{stem}.png",
                                                "PNG (*.png);;PDF (*.pdf)")
        if not path:
            return
        if Path(path).suffix.lower() not in (".png", ".pdf"):
            path += ".pdf" if "PDF" in flt else ".png"
        o = self.options.values()
        size = (o.get("save_width", 0) or 0, o.get("save_height", 0) or 0)
        try:
            with busy():
                save_figure(self.figure, path, dpi=int(o.get("dpi", 200) or 200), size=size)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "保存エラー", str(e))
            return
        self.window().statusBar().showMessage(f"保存しました: {path}")
