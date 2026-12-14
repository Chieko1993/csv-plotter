"""ページ間で共有する状態（ノードグラフ・選択中のノード）。"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication, QComboBox

from csv_plotter.graph.model import Graph, GraphError


class busy:
    """重い処理の間だけマウスカーソルを砂時計にする。"""

    def __enter__(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()

    def __exit__(self, *exc):
        QApplication.restoreOverrideCursor()
        return False


class AppState(QObject):
    graph_changed = Signal()          # ノードの追加・削除・接続・設定変更
    node_selected = Signal(object)    # 選択中のノード id（None あり）
    evaluated = Signal(int)           # ノードを計算した（ステータス表示の更新用）

    def __init__(self):
        super().__init__()
        self.graph = Graph()
        self.current: int | None = None

    def set_graph(self, g: Graph):
        self.graph = g
        self.current = None
        self.graph_changed.emit()

    def select(self, nid: int | None):
        if nid != self.current:
            self.current = nid
            self.node_selected.emit(nid)

    def evaluate(self, nid: int | None) -> tuple[pd.DataFrame | None, str | None]:
        """ノードの結果を計算する。(DataFrame, エラーメッセージ) を返す。"""
        if nid is None or nid not in self.graph.nodes:
            return None, None
        try:
            if self.graph.cached(nid) is None:
                import time

                from csv_plotter import crash
                t0 = time.perf_counter()
                with busy():
                    df = self.graph.evaluate(nid)
                dt = time.perf_counter() - t0
                if dt > 0.5:   # 時間がかかった計算だけ覚えておく
                    crash.breadcrumb(f"計算: {self.graph.nodes[nid].key} #{nid} "
                                     f"{len(df):,} 行, {dt:.1f} 秒")
            else:
                df = self.graph.evaluate(nid)
            return df, None
        except GraphError as e:
            return None, str(e)
        finally:
            self.evaluated.emit(nid)

    def label(self, nid: int) -> str:
        n = self.graph.nodes[nid]
        df = self.graph.cached(nid)
        shape = f"  ({len(df):,} 行 × {len(df.columns)} 列)" if df is not None else ""
        name = f"{n.name} [{n.key}]" if n.name else n.key
        return f"#{nid} {name}{shape}"


class NodeCombo(QComboBox):
    """「どのノードの結果を使うか」を選ぶコンボボックス。"""

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.setMinimumContentsLength(28)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        state.graph_changed.connect(self.refresh)
        state.evaluated.connect(lambda _n: self.refresh())

    def refresh(self):
        cur = self.current_id()
        self.blockSignals(True)
        self.clear()
        for nid in self.state.graph.topological():
            self.addItem(self.state.label(nid), nid)
        if cur is not None:
            self.setCurrentIndex(max(0, self.findData(cur)))
        self.blockSignals(False)

    def current_id(self) -> int | None:
        return self.currentData()

    def set_id(self, nid: int | None):
        if nid is None:
            return
        i = self.findData(nid)
        if i < 0:
            self.refresh()
            i = self.findData(nid)
        if i >= 0:
            if i == self.currentIndex():
                self.currentIndexChanged.emit(i)   # 同じでも表示を更新させる
            else:
                self.setCurrentIndex(i)
