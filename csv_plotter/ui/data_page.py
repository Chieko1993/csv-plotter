"""1ページ目: データの表示、概要・統計値、値の検索。"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel,
                               QPushButton, QSplitter, QTableView, QTabWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from csv_plotter.dataops import column_summary
from csv_plotter.ui.pandas_model import PandasModel
from csv_plotter.ui.search_panel import SearchPanel
from csv_plotter.ui.state import AppState, NodeCombo


def overview(df: pd.DataFrame) -> pd.DataFrame:
    """列ごとの概要（describe に型・欠損数・種類数を足したもの）。"""
    info = pd.DataFrame({
        "dtype": df.dtypes.astype(str),
        "count": df.notna().sum(),
        "isna": df.isna().sum(),
        "nunique": df.nunique(),
    })
    num = df.select_dtypes("number")
    if not num.empty:
        desc = num.describe().T.drop(columns=["count"])
        info = info.join(desc)
    info.index.name = "列"
    return info


class DataPage(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.df: pd.DataFrame | None = None
        v = QVBoxLayout(self)

        top = QHBoxLayout()
        top.addWidget(QLabel("表示するデータ:"))
        self.combo = NodeCombo(state)
        self.combo.currentIndexChanged.connect(self.show_current)
        top.addWidget(self.combo)
        self.shape = QLabel("")
        top.addWidget(self.shape, 1)
        open_btn = QPushButton("CSV を開く...")
        open_btn.clicked.connect(lambda: self.window().open_csv())
        top.addWidget(open_btn)
        v.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        self.columns = QTreeWidget()
        self.columns.setHeaderLabels(["列", "情報"])
        self.columns.itemDoubleClicked.connect(self._column_clicked)
        self.columns.setToolTip("ダブルクリックで表のその列へ")
        split.addWidget(self.columns)

        self.table = QTableView()
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.model = PandasModel()
        self.table.setModel(self.model)
        split.addWidget(self.table)

        right = QTabWidget()
        self.summary_label = QLabel()
        self.summary_label.setWordWrap(True)
        self.summary_table = QTableView()
        self.summary_model = PandasModel()
        self.summary_table.setModel(self.summary_model)
        sw = QWidget()
        sl = QVBoxLayout(sw)
        sl.addWidget(self.summary_label)
        sl.addWidget(self.summary_table, 1)
        right.addTab(sw, "概要・統計値 (describe)")
        self.search = SearchPanel()
        self.search.cell_selected.connect(self._select_cell)
        right.addTab(self.search, "値の検索")
        split.addWidget(right)
        split.setSizes([260, 700, 520])
        v.addWidget(split, 1)

        state.node_selected.connect(self.combo.set_id)

    def show_current(self, *_):
        nid = self.combo.current_id()
        df, err = self.state.evaluate(nid)
        self.df = df
        if df is None:
            self.model.set_dataframe(pd.DataFrame())
            self.summary_model.set_dataframe(pd.DataFrame())
            self.columns.clear()
            self.shape.setText(err or "")
            self.shape.setStyleSheet("color: #b00;" if err else "")
            self.search.set_dataframe(None)
            return
        self.shape.setStyleSheet("")
        self.shape.setText(f"{len(df):,} 行 × {len(df.columns)} 列")
        self.model.set_dataframe(df)
        self.search.set_dataframe(df)
        self._fill_columns(df)
        mem = df.memory_usage(deep=False).sum() / 2**20
        kinds = df.dtypes.astype(str).value_counts()
        self.summary_label.setText(
            f"行数: {len(df):,}　列数: {len(df.columns)}　メモリ: 約 {mem:,.1f} MB\n"
            f"型: " + "、".join(f"{k} × {v}" for k, v in kinds.items()) +
            f"\n空欄のある列: {int((df.isna().sum() > 0).sum())}")
        self.summary_model.set_dataframe(overview(df).round(6))

    def _fill_columns(self, df: pd.DataFrame):
        self.columns.clear()
        for i, c in enumerate(df.columns):
            info = column_summary(df, c)
            it = QTreeWidgetItem(self.columns, [str(c), f"{info['型']} / 列番号 {i}"])
            it.setData(0, Qt.UserRole, i)
            for k, val in info.items():
                QTreeWidgetItem(it, [k, val])

    def _column_clicked(self, item, _c):
        pos = item.data(0, Qt.UserRole)
        if pos is not None:
            self.table.selectColumn(pos)
            self.table.scrollTo(self.model.index(0, pos))

    def _select_cell(self, row: int, col: int):
        idx = self.model.index(row, col)
        self.table.setCurrentIndex(idx)
        self.table.scrollTo(idx, QAbstractItemView.PositionAtCenter)
