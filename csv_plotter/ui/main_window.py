from __future__ import annotations

from pathlib import Path

import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QComboBox, QDockWidget, QFileDialog, QLabel,
                               QMainWindow, QMessageBox, QPushButton,
                               QTableView, QTabWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from csv_plotter import __version__, plots
from csv_plotter.data import load_csv, numeric_columns
from csv_plotter.render import render, save_figure
from csv_plotter.ui.options_tree import OptionsTree
from csv_plotter.ui.pandas_model import PandasModel


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"CSV Plotter {__version__}")
        self.resize(1280, 800)
        self.df: pd.DataFrame | None = None
        self.csv_path: Path | None = None
        self.figure: Figure = Figure(figsize=(7, 5))

        self._build_menu()
        self._build_center()
        self._build_columns_dock()
        self._build_plot_dock()
        self.statusBar().showMessage("ファイル → CSVを開く から始めてください")

    # ---------- 画面の組み立て ----------
    def _build_menu(self):
        m = self.menuBar().addMenu("ファイル(&F)")
        act_open = QAction("CSVを開く...", self, shortcut=QKeySequence.Open)
        act_open.triggered.connect(self.open_csv)
        act_save = QAction("グラフを保存 (PNG/PDF)...", self, shortcut=QKeySequence.Save)
        act_save.triggered.connect(self.save_plot)
        act_quit = QAction("終了", self, shortcut=QKeySequence.Quit)
        act_quit.triggered.connect(self.close)
        m.addActions([act_open, act_save])
        m.addSeparator()
        m.addAction(act_quit)

    def _build_center(self):
        self.tabs = QTabWidget()
        self.table = QTableView()
        self.model = PandasModel()
        self.table.setModel(self.model)
        self.tabs.addTab(self.table, "データ")

        self.plot_area = QWidget()
        self.plot_layout = QVBoxLayout(self.plot_area)
        self.canvas = None
        self.nav = None
        self._set_canvas(self.figure)
        self.tabs.addTab(self.plot_area, "グラフ")
        self.setCentralWidget(self.tabs)

    def _build_columns_dock(self):
        self.columns_tree = QTreeWidget()
        self.columns_tree.setHeaderLabels(["列", "型"])
        dock = QDockWidget("データ構造", self)
        dock.setWidget(self.columns_tree)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

    def _build_plot_dock(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("グラフの種類"))
        self.plot_combo = QComboBox()
        for cls in plots.all_plot_types():
            self.plot_combo.addItem(cls.label, cls.key)
        self.plot_combo.currentIndexChanged.connect(self._rebuild_options)
        lay.addWidget(self.plot_combo)
        self.options_tree = OptionsTree()
        lay.addWidget(self.options_tree, 1)
        btn = QPushButton("描画")
        btn.clicked.connect(self.draw_plot)
        lay.addWidget(btn)
        dock = QDockWidget("グラフ設定", self)
        dock.setWidget(w)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        self._rebuild_options()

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

    # ---------- 操作 ----------
    def current_plot_type(self):
        return plots.get(self.plot_combo.currentData())

    def _rebuild_options(self):
        cols = list(self.df.columns) if self.df is not None else []
        nums = numeric_columns(self.df) if self.df is not None else []
        self.options_tree.build(self.current_plot_type().all_options(), cols, nums)

    def open_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "CSVを開く", "", "CSV (*.csv);;すべて (*.*)")
        if path:
            self.load(path)

    def load(self, path: str | Path):
        try:
            df = load_csv(path)
        except Exception as e:  # noqa: BLE001 - GUI にそのまま出す
            QMessageBox.critical(self, "読み込みエラー", str(e))
            return
        self.df, self.csv_path = df, Path(path)
        self.model.set_dataframe(df)
        self.columns_tree.clear()
        root = QTreeWidgetItem(self.columns_tree, [self.csv_path.name, f"{len(df)} 行"])
        for c in df.columns:
            QTreeWidgetItem(root, [str(c), str(df[c].dtype)])
        root.setExpanded(True)
        self._rebuild_options()
        self.tabs.setCurrentIndex(0)
        self.statusBar().showMessage(f"{self.csv_path.name}: {len(df)} 行 × {len(df.columns)} 列")

    def draw_plot(self):
        if self.df is None:
            QMessageBox.information(self, "CSV Plotter", "先に CSV を開いてください")
            return
        cls = self.current_plot_type()
        try:
            fig = render(cls, self.df, self.options_tree.values(),
                         None if cls.figure_level else self.figure)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "描画エラー", f"{type(e).__name__}: {e}")
            return
        if fig is not self.figure:
            self._set_canvas(fig)
        self.canvas.draw_idle()
        self.tabs.setCurrentWidget(self.plot_area)

    def save_plot(self):
        stem = self.csv_path.stem if self.csv_path else "graph"
        path, flt = QFileDialog.getSaveFileName(
            self, "グラフを保存", f"{stem}.png", "PNG (*.png);;PDF (*.pdf)")
        if not path:
            return
        if Path(path).suffix.lower() not in (".png", ".pdf"):
            path += ".pdf" if "PDF" in flt else ".png"
        try:
            save_figure(self.figure, path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "保存エラー", str(e))
            return
        self.statusBar().showMessage(f"保存しました: {path}")
