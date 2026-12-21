"""2ページ目: ノードでデータ処理を組み立てる。

左: 操作パレット（pandas の名前）  中央: ノードエディタ  右: 選んだノードの設定と結果
"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QSplitter, QTableView, QTabWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from csv_plotter import ops
from csv_plotter.graph.model import NOT_CONNECTED, READ_CSV
from csv_plotter.ui.bookmarks import BookmarkBar
from csv_plotter.ui.options_tree import OptionsTree
from csv_plotter.ui.pandas_model import PandasModel
from csv_plotter.ui.query_builder import QueryBuilder
from csv_plotter.ui.state import AppState, busy
from csv_plotter.ui.node_editor import NodeScene, NodeView
from csv_plotter.data import datetime_columns, numeric_columns

MIME = "application/x-csvplotter-node"
FAVORITES_LABEL = "よく使う"
FAVORITES = ["query", "loc", "sort_values", "dropna", "fillna", "to_datetime", "assign",
             "rename", "drop", "groupby", "resample", "rolling", "merge", "concat", "str"]



def _without_pos(snap: dict) -> list:
    """位置の移動だけの違いは「1手」に数えない。"""
    return [{k: v for k, v in d.items() if k != "pos"} for d in snap.get("nodes", [])]  # extra は見ない


def _same(a, b) -> bool:
    if a == b:
        return True
    if isinstance(a, list) and b == "first":
        return len(a) == 1 or not a
    if isinstance(a, float) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-12
    return str(a) == str(b) and not isinstance(a, (list, dict))


def short_error(err: str, n: int = 24) -> str:
    """箱に出す短いエラー: 「[concat] ValueError: 〇〇」→「〇〇」（長いときは途中まで）。"""
    msg = err.split("] ", 1)[-1]
    head, _, rest = msg.partition(": ")
    msg = rest or head
    return msg if len(msg) <= n else msg[: n - 1] + "…"


class Palette(QTreeWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderLabels(["操作 (pandas の名前)"])
        self.setDragEnabled(True)
        self.setToolTip("ダブルクリックかドラッグでノードを追加")
        self._was_searching = False
        cats: dict[str, QTreeWidgetItem] = {}
        src = QTreeWidgetItem(self, ["入力"])
        it = QTreeWidgetItem(src, [READ_CSV])
        it.setData(0, Qt.UserRole, READ_CSV)
        it.setToolTip(0, "read_csv: CSV を読み込む")
        src.setExpanded(True)
        from csv_plotter.ops.examples import EXAMPLES

        def add(parent, cls):
            it = QTreeWidgetItem(parent, [cls.key])
            it.setData(0, Qt.UserRole, cls.key)
            ex = EXAMPLES.get(cls.key)
            it.setToolTip(0, f"{cls.key}: {cls.summary}" +
                          (f"\nこんな時に: {ex.when}" if ex else "") +
                          "\n（ノードを選んで「使用例・ヘルプ」で変換前→変換後の例）")
        # よく使う操作だけ最初から見せる。ほかの分類は閉じておく（クリックで開く・検索でも出る）
        fav = QTreeWidgetItem(self, [FAVORITES_LABEL])
        fav.setExpanded(True)
        for key in FAVORITES:
            try:
                add(fav, ops.get(key))
            except KeyError:
                pass
        for cls in ops.all_operations():
            parent = cats.get(cls.category)
            if parent is None:
                parent = cats[cls.category] = QTreeWidgetItem(self, [cls.category])
                parent.setExpanded(False)
            add(parent, cls)

    def filter(self, text: str) -> None:
        """名前か説明に text を含む操作だけ表示する。"""
        t = text.strip().lower()
        for i in range(self.topLevelItemCount()):
            cat = self.topLevelItem(i)
            shown = 0
            for j in range(cat.childCount()):
                ch = cat.child(j)
                ok = not t or t in ch.text(0).lower() or t in ch.toolTip(0).lower()
                ch.setHidden(not ok)
                shown += ok
            # 検索中は「よく使う」を隠す（同じ操作が2回出ないように）
            cat.setHidden(shown == 0 or (bool(t) and cat.text(0) == FAVORITES_LABEL))
            if t:
                cat.setExpanded(True)
            elif self._was_searching:
                cat.setExpanded(cat.text(0) in ("入力", FAVORITES_LABEL))
        self._was_searching = bool(t)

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

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("操作を検索（例: sort, 欠測, 平均）")
        self.search.setClearButtonEnabled(True)
        lv.addWidget(self.search)
        self.palette = Palette()
        self.palette.itemDoubleClicked.connect(self._palette_double)
        self.search.textChanged.connect(self.palette.filter)
        lv.addWidget(self.palette, 1)
        split.addWidget(left)

        center = QWidget()
        cv = QVBoxLayout(center)
        cv.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        # 元に戻す・コピーなどは右クリックメニューと「編集」メニューへ（ボタンは2つだけ）
        for text, slot in (("全体を表示", lambda: self.view.fit()),
                           ("pandas コードをコピー", self.copy_code)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            bar.addWidget(b)
        hint = QLabel("右クリックで 元に戻す・コピー・削除・CSV 書き出し")
        hint.setStyleSheet("color: #777;")
        bar.addWidget(hint)
        bar.addStretch(1)
        self.msg = QLabel("")
        bar.addWidget(self.msg)
        cv.addLayout(bar)
        self.scene = NodeScene(state.graph)
        self.scene.node_selected.connect(self._node_selected)
        self.scene.graph_changed.connect(self._graph_changed)
        self.scene.message.connect(self.msg.setText)
        self.view = NodeView(self.scene)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._context_menu)
        cv.addWidget(self.view, 1)
        split.addWidget(center)

        right = QSplitter(Qt.Vertical)
        settings = QWidget()
        sv = QVBoxLayout(settings)
        head = QHBoxLayout()
        self.title = QLabel("ノードを選んでください")
        self.title.setStyleSheet("font-weight: bold; font-size: 14px;")
        head.addWidget(self.title, 1)
        self.example_btn = QPushButton("使用例・ヘルプ")
        self.example_btn.setToolTip("どんな時に使うか・設定例・変換前→変換後の例と、pandas の公式ヘルプへのリンク")
        self.example_btn.clicked.connect(self.show_example)
        head.addWidget(self.example_btn)
        sv.addLayout(head)
        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("名前"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("このノードに名前を付ける（例: 2026年12月だけ）。F2 でここへ")
        self.name_edit.setMaxLength(60)
        self.name_edit.setClearButtonEnabled(True)
        self.name_edit.editingFinished.connect(self._name_edited)
        name_row.addWidget(self.name_edit, 1)
        sv.addLayout(name_row)
        self.summary = QLabel("")
        self.summary.setWordWrap(False)
        self.summary.setStyleSheet("color: #555;")
        sv.addWidget(self.summary)
        self.options = OptionsTree()
        self.query = QueryBuilder()
        sv.addWidget(self.options, 1)
        sv.addWidget(self.query, 1)
        self.bookmarks = BookmarkBar(self._current_expr)
        self.bookmarks.use.connect(self._use_bookmark)
        self.bookmarks.hide()
        sv.addWidget(self.bookmarks)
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
        # 表示する行の範囲（iloc の位置。0 が先頭の行、終わりの行も含む）
        rng = QHBoxLayout()
        rng.addWidget(QLabel("表示する行 (iloc):"))
        self.row_start = QSpinBox()
        self.row_end = QSpinBox()
        for sb, tip in ((self.row_start, "表示を始める行の位置（0 が先頭の行）"),
                        (self.row_end, "表示を終える行の位置（この行も表示します）")):
            sb.setRange(0, 0)
            sb.setKeyboardTracking(False)          # 打ち終わって Enter / 移動したときに反映
            sb.setGroupSeparatorShown(True)
            sb.setMinimumWidth(90)
            sb.setToolTip(tip)
        self._want_start = 0
        self._want_end: int | None = None          # None: 設定の「プレビュー行数」ぶん
        self.row_start.valueChanged.connect(lambda _v: self._row_range_changed(self.row_start))
        self.row_end.valueChanged.connect(lambda _v: self._row_range_changed(self.row_end))
        rng.addWidget(self.row_start)
        rng.addWidget(QLabel("～"))
        rng.addWidget(self.row_end)
        head_btn = QPushButton("head")
        head_btn.setToolTip("先頭から表示します（df.head）")
        head_btn.clicked.connect(lambda: self._jump_rows(tail=False))
        tail_btn = QPushButton("tail")
        tail_btn.setToolTip("終わりの行を表示します（df.tail）")
        tail_btn.clicked.connect(lambda: self._jump_rows(tail=True))
        rng.addWidget(head_btn)
        rng.addWidget(tail_btn)
        rng.addStretch(1)
        pv.addLayout(rng)
        self._setting_rows = False
        # 結果の表: 「行」と「統計量」をタブで切り替える
        self.preview = QTableView()
        self.preview_model = PandasModel()
        self.preview.setModel(self.preview_model)
        self.stats = QTableView()
        self.stats_model = PandasModel()
        self.stats.setModel(self.stats_model)
        self.result_tabs = QTabWidget()
        self.result_tabs.addTab(self.preview, "行")
        self.result_tabs.addTab(self.stats, "統計量")
        self.result_tabs.currentChanged.connect(lambda _i: self._update_stats())
        self._result_df: pd.DataFrame | None = None
        self._stats_for = None
        pv.addWidget(self.result_tabs, 1)
        right.addWidget(prev)
        right.setStretchFactor(0, 3)
        right.setStretchFactor(1, 2)
        split.addWidget(right)
        split.setSizes([190, 760, 520])
        self._show_settings(None)
        # 元に戻す用の履歴（ノードの流れ全体のスナップショット）
        self._undo: list[dict] = []
        self._last = self.state.graph.to_dict()
        self._restoring = False
        self.state.graph_changed.connect(self._record)
        self._redo: list[dict] = []
        self._clipboard: dict | None = None
        # ノード図にフォーカスがあるときだけ効かせる（設定欄の文字入力の Ctrl+Z / Ctrl+C は
        # その欄の取り消し・コピーとして動く）
        for key, slot in ((QKeySequence.Undo, self.undo), (QKeySequence.Redo, self.redo),
                          ("Ctrl+Shift+Z", self.redo), (QKeySequence.Copy, self.copy_nodes),
                          (QKeySequence.Paste, self.paste_nodes), ("Ctrl+D", self.duplicate),
                          ("F2", self.rename_current)):
            sc = QShortcut(QKeySequence(key), self.view)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(slot)

    # ---------- 元に戻す / 複製 ----------
    def _record(self):
        if self._restoring:
            return
        snap = self.state.graph.to_dict()
        if _without_pos(snap) != _without_pos(self._last):
            self._undo.append(self._last)
            del self._undo[:-100]
            self._redo.clear()
        self._last = snap

    def _restore(self, snap: dict):
        """スナップショットに戻す。選んでいたノードが残っていれば、選んだまま設定欄も戻す。"""
        from csv_plotter.graph.model import Graph
        keep = self.current
        self._restoring = True
        try:
            self.current = None
            g = Graph.from_dict(snap)
            g.extra = self.state.graph.extra      # 「複数グラフ」の設定は元に戻す対象にしない
            self.state.set_graph(g)
            self.scene.set_graph(self.state.graph)
            self.refresh_status()
            if keep in self.state.graph.nodes:
                self.scene.select(keep)
                self.current = keep
                self._show_settings(keep)
                self._show_result(keep)
            else:
                self._show_settings(None)
                self._show_result(None)
        finally:
            self._restoring = False
        self._last = snap

    def undo(self):
        """直前の1手（設定の変更・ノードの追加/削除/接続）だけを取り消す。"""
        self.commit_pending()   # 適用前の入力も「1手」として残してから戻す
        if not self._undo:
            self.msg.setText("これ以上は戻せません")
            return
        self._redo.append(self._last)
        self._restore(self._undo.pop())
        self.msg.setText("1つ前の状態に戻しました（Ctrl+Y でやり直し）")

    def redo(self):
        if not self._redo:
            self.msg.setText("やり直せる操作はありません")
            return
        self._undo.append(self._last)
        self._restore(self._redo.pop())
        self.msg.setText("やり直しました")

    # ---------- コピー / 貼り付け ----------
    def copy_nodes(self):
        """選んだノードを、設定値と（選んだノード同士の）線ごとコピーする。"""
        self.commit_pending()
        ids = [i.nid for i in self.scene.selectedItems() if hasattr(i, "nid")]
        if not ids:
            return
        g = self.state.graph
        import copy
        self._clipboard = {"nodes": [
            {"id": i, "key": g.nodes[i].key, "opts": copy.deepcopy(g.nodes[i].opts),
             "inputs": list(g.nodes[i].inputs), "pos": tuple(g.nodes[i].pos),
             "enabled": g.nodes[i].enabled, "name": g.nodes[i].name} for i in ids]}
        self.msg.setText(f"{len(ids)} 個のノードをコピーしました")

    def paste_nodes(self):
        if not self._clipboard:
            return
        import copy
        from PySide6.QtCore import QPointF
        g = self.state.graph
        mapping = {}
        items = self._clipboard["nodes"]
        for d in items:
            new = self.scene.add_node(d["key"], QPointF(d["pos"][0] + 40, d["pos"][1] + 100),
                                      opts=copy.deepcopy(d["opts"]), auto_connect=False)
            g.nodes[new].enabled = d["enabled"]
            g.nodes[new].name = d.get("name", "")
            self.scene.items_by_id[new].refresh()
            mapping[d["id"]] = new
        for d in items:   # コピーしたノード同士の線はそのまま、外からの入力も元の入力につなぐ
            for port, s in enumerate(d["inputs"]):
                src = mapping.get(s, s)
                if src is not None and src in g.nodes and port < g.nodes[mapping[d["id"]]].n_inputs:
                    try:
                        g.connect(src, mapping[d["id"]], port)
                    except Exception:  # noqa: BLE001
                        pass
        # 次の貼り付けはさらにずらす
        for d in items:
            d["pos"] = (d["pos"][0] + 40, d["pos"][1] + 100)
        self.scene._rebuild_edges()
        self.scene.clearSelection()
        for new in mapping.values():
            self.scene.items_by_id[new].setSelected(True)
        self.scene.graph_changed.emit()
        self.refresh_status()
        self.msg.setText(f"{len(mapping)} 個のノードを貼り付けました（設定値もそのまま）")

    def duplicate(self):
        """選んだノードを設定値ごと複製する（入力の線も同じところにつなぐ）。"""
        saved = self._clipboard
        self.copy_nodes()
        if self._clipboard is not saved:
            self.paste_nodes()
        self._clipboard = saved

    # ---------- グラフ全体 ----------
    def reload_graph(self):
        self.scene.set_graph(self.state.graph)
        self.refresh_status()
        self.view.fit()

    def refresh_status(self):
        g = self.state.graph
        for nid, item in self.scene.items_by_id.items():
            df, err = g.cached(nid), g.error(nid)
            if err == NOT_CONNECTED:
                item.set_status("未接続（入力 ● に線をつなぐ）")
                item.setToolTip("")
            elif err:
                item.set_status("⚠ " + short_error(err), True)
                item.setToolTip(err)
            elif df is not None:
                item.set_status(f"{len(df):,} 行 × {len(df.columns)} 列")
                item.setToolTip("")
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
    def pending_opts(self) -> dict | None:
        """設定欄で変えたけれど、まだ「適用して計算」していない値（なければ None）。"""
        nid = self.current
        if nid is None or nid not in self.state.graph.nodes:
            return None
        n = self.state.graph.nodes[nid]
        if n.key == "query":
            if self.query.validate():
                return None
            new = self.query.to_opts()
            same = (new.get("expr", "") == n.opts.get("expr", "")
                    and new.get("builder") == n.opts.get("builder"))
            if not n.opts.get("builder") and not new.get("expr"):
                same = True
        else:
            new = self.options.values()
            same = all(_same(v, n.opts.get(k)) for k, v in new.items())
        return None if same else new

    def commit_pending(self) -> bool:
        """未適用の変更があれば適用する（別のノードを選んだときやページを移るとき）。"""
        nid = self.current
        new = self.pending_opts()
        if new is None:
            return False
        n = self.state.graph.nodes[nid]
        self.state.graph.set_opts(nid, {**n.opts, **new} if n.key == "query" else new)
        self.scene.items_by_id[nid].update()
        self.state.graph_changed.emit()
        self.refresh_status()
        w = self.window()
        if hasattr(w, "statusBar"):
            w.statusBar().showMessage(f"{n.key} #{nid} の変更を自動で適用しました", 5000)
        return True

    def _node_selected(self, nid):
        if nid != self.current:
            self.commit_pending()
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
        for w in (self.example_btn, self.enabled):
            w.setEnabled(has)
        if not has:
            self.title.setText("ノードを選んでください")
            self.name_edit.blockSignals(True)
            self.name_edit.clear()
            self.name_edit.blockSignals(False)
            self.name_edit.setEnabled(False)
            self._set_summary("左の一覧からダブルクリック（またはドラッグ）でノードを追加し、"
                              "出力 ● から入力 ● へドラッグしてつなぎます。")
            self.options.clear()
            self.query.hide()
            self.options.show()
            self.bookmarks.set_key("")
            return
        n = self.state.graph.nodes[nid]
        self.bookmarks.set_key(n.key)
        self.title.setText(f"{n.key}  #{nid}")
        self.name_edit.setEnabled(True)
        if self.name_edit.text() != n.name:
            self.name_edit.blockSignals(True)
            self.name_edit.setText(n.name)
            self.name_edit.blockSignals(False)
        self._set_summary("CSV を読み込みます" if n.is_source else ops.get(n.key).summary)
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
            self._set_result(None)
            return
        df, err = self.state.evaluate(nid)
        self.refresh_status()
        if err == NOT_CONNECTED:
            self.result.setText("入力がまだつながっていません。左のノードの出力 ● から、"
                                "このノードの入力 ● へドラッグしてつないでください")
            self.result.setStyleSheet("color: #666;")
            self.preview_model.set_dataframe(pd.DataFrame())
            self._set_result(None)
            return
        if err:
            self.result.setText(f"⚠ エラー: {err}")
            self.result.setStyleSheet("color: #b00;")
            self.preview_model.set_dataframe(pd.DataFrame())
            self._set_result(None)
            return
        self.result.setStyleSheet("")
        self._set_result(df)
        self._show_rows()

    # ---------- 表示する行の範囲 ----------
    def _wanted_rows(self) -> tuple[int, int]:
        """ユーザーが指定した範囲（短い結果で切り詰める前の値）。終わり未指定なら設定の行数ぶん。"""
        s = self._want_start
        if self._want_end is None:
            from csv_plotter.settings import settings
            return s, s + int(settings["preview_rows"]) - 1
        return s, self._want_end

    def _show_rows(self):
        """結果の表に、指定した範囲の行（df.iloc[開始:終わり+1]）を出す。"""
        df = self._result_df
        if df is None:
            return
        n = len(df)
        last = max(n - 1, 0)
        ws, we = self._wanted_rows()
        s, e = min(ws, last), min(we, last)
        self._setting_rows = True
        try:
            for sb, v in ((self.row_start, s), (self.row_end, e)):
                sb.setMaximum(last)
                sb.setValue(v)
        finally:
            self._setting_rows = False
        if n == 0:
            self.result.setText(f"結果: 0 行 × {len(df.columns)} 列")
            self.preview_model.set_dataframe(df)
            return
        self.result.setText(f"結果: {n:,} 行 × {len(df.columns)} 列"
                            f"（{s:,} ～ {e:,} 行目の {e - s + 1:,} 行を表示）")
        self.preview_model.set_dataframe(df.iloc[s:e + 1])
        self.preview.scrollToTop()

    def _row_range_changed(self, changed):
        if self._setting_rows:
            return
        s, e = self.row_start.value(), self.row_end.value()
        if changed is self.row_start:              # 開始を動かしたら、表示行数はそのままずらす
            ws, we = self._wanted_rows()
            self._want_start = s
            if self._want_end is not None:
                self._want_end = s + (we - ws)
        else:
            self._want_start, self._want_end = min(s, e), e   # 開始より前なら開始も合わせる
        self._show_rows()

    def set_row_range(self, start: int, end: int | None) -> None:
        """表示する行の範囲を指定する（end=None は設定の行数ぶん）。"""
        self._want_start, self._want_end = max(int(start), 0), end
        self._show_rows()

    def _jump_rows(self, tail: bool):
        """今の表示行数のまま、先頭（head）か終わり（tail）へ移動する。"""
        df = self._result_df
        if df is None:
            return
        ws, we = self._wanted_rows()
        width = we - ws + 1
        last = max(len(df) - 1, 0)
        if tail:
            self.set_row_range(max(last - width + 1, 0), last)
        else:
            self.set_row_range(0, width - 1)

    def _set_result(self, df):
        self._result_df = df
        self._update_stats()

    def _update_stats(self):
        """統計量タブを開いているときだけ計算する（100万行でも先頭の行の表示は速いまま）。"""
        df = self._result_df
        if self.result_tabs.currentWidget() is not self.stats:
            return
        if df is None:
            self.stats_model.set_dataframe(pd.DataFrame())
            self._stats_for = None
            return
        if self._stats_for is df:
            return
        from csv_plotter.ui.data_page import overview
        with busy():
            self.stats_model.set_dataframe(overview(df).round(4).reset_index())
        self._stats_for = df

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
        from csv_plotter import crash
        crash.breadcrumb(f"適用: {n.key} #{nid}（ノード {len(self.state.graph.nodes)} 個）")
        self.state.graph.set_opts(nid, opts)
        self.scene.items_by_id[nid].update()
        self.state.graph_changed.emit()
        self._show_result(nid)
        if n.is_source:
            self._show_settings(nid)

    # ---------- ノードの名前 ----------
    def _name_edited(self):
        nid = self.current
        if nid is None or nid not in self.state.graph.nodes:
            return
        n = self.state.graph.nodes[nid]
        new = " ".join(self.name_edit.text().split())
        if new == n.name:
            return
        self.state.graph.set_name(nid, new)
        self.scene.items_by_id[nid].refresh()
        self.state.graph_changed.emit()     # グラフページの選択欄の表示と「元に戻す」のため

    def rename_current(self):
        if self.current is not None:
            self.name_edit.setFocus()
            self.name_edit.selectAll()

    # ---------- 式のお気に入り ----------
    def _current_expr(self) -> str:
        nid = self.current
        if nid is None or nid not in self.state.graph.nodes:
            return ""
        if self.state.graph.nodes[nid].key == "query":
            return self.query.to_opts().get("expr", "")
        return str(self.options.values().get("expr") or "")

    def _use_bookmark(self, expr: str):
        nid = self.current
        if nid is None:
            return
        n = self.state.graph.nodes[nid]
        if n.key == "query":
            vals = {"expr": expr, "builder": {"manual": True, "groups": []}}
        else:
            vals = {**n.opts, **self.options.values(), "expr": expr}
        self._show_settings(nid, vals)
        self.apply()

    def _toggle_enabled(self, on: bool):
        if self.current is not None:
            self.state.graph.set_enabled(self.current, on)
            self.scene.items_by_id[self.current].update()
            self.state.graph_changed.emit()
            self._show_result(self.current)

    def _set_summary(self, text: str, n: int = 46):
        """説明は1行だけ。全文はマウスを乗せると出る。"""
        line = text.splitlines()[0] if text else ""
        short = line if len(line) <= n and line == text else line[: n - 1] + "…"
        self.summary.setText(short)
        self.summary.setToolTip(text if short != text else "")

    def _context_menu(self, pos):
        """ノード図の右クリックメニュー。"""
        from PySide6.QtWidgets import QMenu
        from csv_plotter.ui.node_editor import NodeItem
        it = self.view.itemAt(pos)
        while it is not None and not isinstance(it, NodeItem):
            it = it.parentItem()
        if it is not None and not it.isSelected():
            self.scene.select(it.nid)
        sel = bool(self.scene.selectedItems())
        m = QMenu(self)
        for text, slot, ok in (
                ("元に戻す\tCtrl+Z", self.undo, bool(self._undo)),
                ("やり直す\tCtrl+Y", self.redo, bool(self._redo)),
                (None, None, None),
                ("コピー\tCtrl+C", self.copy_nodes, sel),
                ("貼り付け\tCtrl+V", self.paste_nodes, self._clipboard is not None),
                ("複製\tCtrl+D", self.duplicate, sel),
                ("削除\tDelete", lambda: self.scene.delete_selected(), sel),
                (None, None, None),
                ("このノードの結果を CSV に書き出す...",
                 lambda: self.window().export_csv(self.current), self.current is not None),
                ("使用例・ヘルプ", self.show_example, self.current is not None),
                ("全体を表示", lambda: self.view.fit(), True)):
            if text is None:
                m.addSeparator()
                continue
            a = m.addAction(text)
            a.triggered.connect(slot)
            a.setEnabled(ok)
        m.popup(self.view.viewport().mapToGlobal(pos))
        self._menu = m
        return m

    def show_example(self, key: str | None = None):
        """使用例のウィンドウ（閉じなくても他の操作ができる）。"""
        from PySide6.QtWidgets import QDialog, QTextBrowser
        from csv_plotter.ops.examples import example_html
        if not key:
            if self.current is None:
                return
            n = self.state.graph.nodes[self.current]
            if n.is_source:
                self._open_help()
                return
            key = n.key
        dlg = getattr(self, "_example_dlg", None)
        if dlg is None:
            dlg = self._example_dlg = QDialog(self)
            dlg.setWindowTitle("使用例")
            dlg.resize(560, 640)
            lay = QVBoxLayout(dlg)
            dlg.browser = QTextBrowser()
            dlg.browser.setOpenExternalLinks(True)
            lay.addWidget(dlg.browser)
        dlg.browser.setHtml(example_html(key))
        dlg.setWindowTitle(f"使用例 - {key}")
        dlg.show()
        dlg.raise_()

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
