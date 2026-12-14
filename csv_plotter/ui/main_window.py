from __future__ import annotations

from pathlib import Path

import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDockWidget,
                               QFileDialog, QLabel, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QSplitter, QTableView,
                               QTabWidget, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from csv_plotter import __version__, plots
from csv_plotter.data import load_csv, numeric_columns
from csv_plotter.dataops import column_summary
from csv_plotter.render import render, save_figure
from csv_plotter.ui.data_panel import DataPanel
from csv_plotter.ui.options_tree import OptionsTree
from csv_plotter.ui.pandas_model import PandasModel


class busy:
    """重い処理の間だけマウスカーソルを砂時計にする。"""

    def __enter__(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()

    def __exit__(self, *exc):
        QApplication.restoreOverrideCursor()
        return False


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"CSV Plotter {__version__}")
        self.resize(1280, 800)
        self.df: pd.DataFrame | None = None       # 読み込んだ元データ
        self.view_df: pd.DataFrame | None = None  # 絞り込み後（グラフに使う）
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
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.data_panel = DataPanel()
        self.data_panel.filtered.connect(self._on_filtered)
        self.data_panel.cell_selected.connect(self._select_cell)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.table)
        split.addWidget(self.data_panel)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        self.data_tab = split
        self.tabs.addTab(split, "データ")

        self.plot_area = QWidget()
        self.plot_layout = QVBoxLayout(self.plot_area)
        self.canvas = None
        self.nav = None
        self._set_canvas(self.figure)
        self.tabs.addTab(self.plot_area, "グラフ")
        self.setCentralWidget(self.tabs)

    def _build_columns_dock(self):
        self.columns_tree = QTreeWidget()
        self.columns_tree.setHeaderLabels(["列", "情報"])
        self.columns_tree.setToolTip("ダブルクリック: 表のその列へ移動 / 右クリック: メニュー")
        self.columns_tree.itemDoubleClicked.connect(self._column_double_clicked)
        self.columns_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.columns_tree.customContextMenuRequested.connect(self._column_menu)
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
        df = self.view_df if self.view_df is not None else self.df
        cols = list(df.columns) if df is not None else []
        nums = numeric_columns(df) if df is not None else []
        self.options_tree.build(self.current_plot_type().all_options(), cols, nums)

    def open_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "CSVを開く", "", "CSV (*.csv);;すべて (*.*)")
        if path:
            self.load(path)

    def load(self, path: str | Path):
        try:
            with busy():
                df = load_csv(path)
        except Exception as e:  # noqa: BLE001 - GUI にそのまま出す
            QMessageBox.critical(self, "読み込みエラー", str(e))
            return
        self.df, self.csv_path = df, Path(path)
        self.data_panel.set_dataframe(df)  # -> _on_filtered が呼ばれる
        self._rebuild_options()
        self.tabs.setCurrentIndex(0)

    def _on_filtered(self, view: pd.DataFrame):
        self.view_df = view
        self.model.set_dataframe(view)
        self._fill_columns_tree(view)
        name = self.csv_path.name if self.csv_path else ""
        extra = "" if view is self.df else f"（絞り込み中: 全 {len(self.df)} 行中）"
        self.statusBar().showMessage(
            f"{name}: {len(view)} 行 × {len(view.columns)} 列 {extra}")

    def _fill_columns_tree(self, df: pd.DataFrame):
        self.columns_tree.clear()
        label = self.csv_path.name if self.csv_path else "データ"
        root = QTreeWidgetItem(self.columns_tree, [label, f"{len(df)} 行 × {len(df.columns)} 列"])
        for i, c in enumerate(df.columns):
            info = column_summary(df, c)
            it = QTreeWidgetItem(root, [str(c), f"{info['型']} / 列番号 {i}"])
            it.setData(0, Qt.UserRole, i)
            for k, v in info.items():
                QTreeWidgetItem(it, [k, v])
        root.setExpanded(True)

    def _column_double_clicked(self, item: QTreeWidgetItem, _c: int):
        pos = item.data(0, Qt.UserRole)
        if pos is not None:
            self.tabs.setCurrentWidget(self.data_tab)
            self.table.selectColumn(pos)
            self.table.scrollTo(self.model.index(0, pos))

    def _column_menu(self, point):
        item = self.columns_tree.itemAt(point)
        if item is None or item.data(0, Qt.UserRole) is None:
            return
        col = item.text(0)
        menu = QMenu(self)
        menu.addAction("この列で絞り込み条件を追加",
                       lambda: (self.tabs.setCurrentWidget(self.data_tab),
                                self.data_panel.add_condition(col)))
        menu.addAction("この列の中を検索",
                       lambda: (self.tabs.setCurrentWidget(self.data_tab),
                                self.data_panel.search_col.setCurrentText(col),
                                self.data_panel.search_val.setFocus()))
        menu.exec(self.columns_tree.viewport().mapToGlobal(point))

    def _select_cell(self, row: int, col: int):
        idx = self.model.index(row, col)
        self.table.setCurrentIndex(idx)
        self.table.scrollTo(idx, QAbstractItemView.PositionAtCenter)

    def draw_plot(self):
        if self.df is None:
            QMessageBox.information(self, "CSV Plotter", "先に CSV を開いてください")
            return
        cls = self.current_plot_type()
        try:
            with busy():
                fig = render(cls, self.view_df, self.options_tree.values(),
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
        o = self.options_tree.values()
        size = (o.get("save_width", 0) or 0, o.get("save_height", 0) or 0)
        try:
            save_figure(self.figure, path, dpi=int(o.get("dpi", 200) or 200), size=size)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "保存エラー", str(e))
            return
        self.statusBar().showMessage(f"保存しました: {path}")
