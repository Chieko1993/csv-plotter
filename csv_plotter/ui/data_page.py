"""1ページ目: データの表示、概要・統計値、値の検索。"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QPlainTextEdit,
                               QPushButton, QSplitter, QTableView, QTabWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from dataclasses import replace

from csv_plotter.dataops import column_summary
from csv_plotter.graph.model import READ_CSV, READ_CSV_OPTIONS
from csv_plotter.ui.options_tree import OptionsTree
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
        export_btn = QPushButton("CSV に書き出す...")
        export_btn.setToolTip("表示しているデータを CSV ファイルに保存します (to_csv)")
        export_btn.clicked.connect(lambda: self.window().export_csv(self.combo.current_id()))
        top.addWidget(export_btn)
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
        right.addTab(self._build_read_tab(), "読み取り形式 (read_csv)")
        self.right = right
        split.addWidget(right)
        split.setSizes([260, 700, 520])
        v.addWidget(split, 1)

        state.node_selected.connect(self.combo.set_id)

    # ---------- 読み取り形式 ----------
    def _build_read_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.read_label = QLabel("")
        self.read_label.setWordWrap(True)
        v.addWidget(self.read_label)
        self.read_opts = OptionsTree()
        v.addWidget(self.read_opts, 3)
        row = QHBoxLayout()
        row.addStretch(1)
        self.reread_btn = QPushButton("この形式で読み直す")
        self.reread_btn.clicked.connect(self.reread)
        row.addWidget(self.reread_btn)
        v.addLayout(row)
        v.addWidget(QLabel("ファイルの先頭（そのままの文字）:"))
        self.raw = QPlainTextEdit()
        self.raw.setReadOnly(True)
        self.raw.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.raw.setFont(QFont("Consolas", 9))
        v.addWidget(self.raw, 2)
        return w

    def source_id(self, nid: int | None = None) -> int | None:
        """表示中のデータのもとになっている read_csv ノード（自分か、さかのぼって最初のもの）。"""
        g = self.state.graph
        nid = self.combo.current_id() if nid is None else nid
        if nid is None or nid not in g.nodes:
            return None
        if g.nodes[nid].key == READ_CSV:
            return nid
        srcs = sorted(i for i in g.upstream(nid) if g.nodes[i].key == READ_CSV)
        return srcs[0] if srcs else None

    def _show_read_options(self):
        sid = self.source_id()
        has = sid is not None
        self.reread_btn.setEnabled(has)
        if not has:
            self.read_label.setText("CSV を開くと、ここで読み取り形式（区切り文字・文字コード・"
                                    "列名の行など）を変えられます")
            self.read_opts.clear()
            self.raw.setPlainText("")
            return
        n = self.state.graph.nodes[sid]
        path = n.opts.get("filepath_or_buffer") or ""
        import os
        self.read_label.setText(f"read_csv #{sid}: {os.path.basename(path)}\n"
                                "形式を変えて「この形式で読み直す」を押すと、"
                                "そのあとのノードもすべて計算し直します")
        opts = [replace(o, group="基本") for o in READ_CSV_OPTIONS
                if o.key != "filepath_or_buffer"]
        self.read_opts.build(opts, [], [], values=n.opts)
        self.raw.setPlainText(_head_text(path))

    def reread(self):
        sid = self.source_id()
        if sid is None:
            return
        n = self.state.graph.nodes[sid]
        new = {**n.opts, **self.read_opts.values()}
        from csv_plotter import crash
        crash.breadcrumb(f"読み取り形式を変えて読み直し: read_csv #{sid}")
        self.state.graph.set_opts(sid, new)
        # ノードページの設定欄が同じノードを表示していたら、古い値で上書きされないよう更新
        np_ = getattr(self.window(), "node_page", None)
        if np_ is not None and np_.current == sid:
            np_._show_settings(sid)
        self.state.graph_changed.emit()
        self.show_current()

    def show_current(self, *_):
        self._show_read_options()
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


def _head_text(path: str, n_lines: int = 15) -> str:
    """CSV の先頭を、文字コードを推測してそのまま見せる（区切り文字などの確認用）。"""
    try:
        with open(path, "rb") as f:
            raw = f.read(8192)
    except OSError:
        return "(ファイルを開けません)"
    text = raw.decode("latin-1")
    for enc in ("utf-8-sig", "cp932", "euc-jp"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError as e:
            if e.start >= len(raw) - 3:      # 8192 バイト目で文字が切れただけ
                text = raw[:e.start].decode(enc, errors="replace")
                break
    lines = text.splitlines()[:n_lines]
    return "\n".join(line.replace("\t", "→TAB→") for line in lines)
