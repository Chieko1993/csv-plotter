"""メイン画面: 1 データ / 2 ノード / 3 グラフ / 4 設定 の4ページ構成。"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

from PySide6.QtCore import QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QTabWidget

from csv_plotter import __version__
from csv_plotter.graph.model import READ_CSV, Graph
from csv_plotter.ui.data_page import DataPage
from csv_plotter.ui.graph_page import GraphPage
from csv_plotter.ui.multi_page import MultiGraphPage
from csv_plotter.ui.node_page import NodePage
from csv_plotter.ui.settings_page import SettingsPage
from csv_plotter.ui.state import AppState


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"CSV Plotter {__version__}")
        self.resize(1400, 860)
        self.state = AppState()
        self.flow_path: Path | None = None
        self.dirty = False             # ノードの流れに保存していない変更があるか
        self.ask_before_close = True   # 終了・別の流れを開く前に保存を確認する

        self.tabs = QTabWidget()
        self.data_page = DataPage(self.state)
        self.node_page = NodePage(self.state)
        self.graph_page = GraphPage(self.state)
        self.multi_page = MultiGraphPage(self.state)
        from csv_plotter.app import setup_style
        self.settings_page = SettingsPage(setup_style)
        self.settings_page.saved.connect(lambda: self.graph_page.apply_settings())
        self.tabs.addTab(self.data_page, "1  データ")
        self.tabs.addTab(self.node_page, "2  ノード (データ処理)")
        self.tabs.addTab(self.graph_page, "3  グラフ")
        self.tabs.addTab(self.multi_page, "4  複数グラフ")
        self.tabs.addTab(self.settings_page, "5  設定")
        self.setCentralWidget(self.tabs)
        # ノードページで設定を変えたまま別のページへ移ったら、自動で適用する
        self.tabs.currentChanged.connect(lambda _i: self.node_page.commit_pending())
        self._build_menu()
        self.state.graph_changed.connect(self._mark_dirty)
        self._loading = False
        # 落ちたときのために、ノードの流れを数秒ごとに一時ファイルへ残す（直近の1つだけ）
        from PySide6.QtCore import QTimer
        self._autosaved = ""
        self._autosave_timer = QTimer(self, interval=3000)
        self._autosave_timer.timeout.connect(self.autosave)
        self._autosave_timer.start()
        self.statusBar().showMessage("ファイル → CSV を開く から始めてください")

    def _build_menu(self):
        m = self.menuBar().addMenu("ファイル(&F)")

        def act(text, slot, key=None):
            a = QAction(text, self)
            if key is not None:
                a.setShortcut(key)
            a.triggered.connect(slot)
            m.addAction(a)
            return a

        act("CSV を開く...", self.open_csv, QKeySequence.Open)
        m.addSeparator()
        act("ノードの流れを開く (.json)...", self.open_flow)
        act("ノードの流れを保存", self.save_flow, QKeySequence.Save)
        act("ノードの流れを名前を付けて保存...", lambda: self.save_flow(ask=True))
        act("pandas コードとして書き出す (.py)...", self.export_script)
        act("選んだノードの結果を CSV に書き出す...", lambda: self.export_csv())
        m.addSeparator()
        act("グラフを保存 (PNG/PDF)...", self.graph_page.save)
        m.addSeparator()
        act("終了", self.close, QKeySequence.Quit)

        # 編集（ノード図のキー操作と同じ。キーはノード図にフォーカスがあるときに効く）
        m = self.menuBar().addMenu("編集(&E)")
        np_ = self.node_page
        act("元に戻す\tCtrl+Z", np_.undo)
        act("やり直す\tCtrl+Y", np_.redo)
        m.addSeparator()
        act("ノードをコピー\tCtrl+C", np_.copy_nodes)
        act("ノードを貼り付け\tCtrl+V", np_.paste_nodes)
        act("ノードを複製\tCtrl+D", np_.duplicate)
        act("選んだノードを削除\tDelete", lambda: np_.scene.delete_selected())

        m = self.menuBar().addMenu("ヘルプ(&H)")
        act("エラーレポートを作成...", self.make_report)
        act("エラーレポートのフォルダを開く", self.open_report_dir)

    # ---------- エラーレポート ----------
    def _state_summary(self) -> str:
        """レポートに入れる今の状態（パス・列名・値は入れない）。"""
        g = self.state.graph
        from collections import Counter
        kinds = Counter(n.key for n in g.nodes.values())
        lines = [f"ノード数: {len(g.nodes)}  内訳: " +
                 ", ".join(f"{k}×{v}" for k, v in kinds.most_common())]
        for nid in list(g.nodes)[:200]:
            df = g.cached(nid)
            if df is not None:
                lines.append(f"  #{nid} {g.nodes[nid].key}: {len(df):,} 行 × {len(df.columns)} 列")
        lines.append(f"表示中のページ: {self.tabs.tabText(self.tabs.currentIndex())}")
        gp = self.graph_page
        try:
            lines.append(f"グラフの種類: {gp.plot_type().key}")
            if gp.df is not None:
                opts = gp.options.values()
                for k in ("x", "y", "hue"):
                    c = opts.get(k)
                    if c and c in gp.df.columns:
                        s = gp.df[c]
                        lines.append(f"  {k}: 型 {s.dtype}, 種類 {s.nunique():,}")
        except Exception:  # noqa: BLE001
            pass
        return "\n".join(lines)

    def make_report(self):
        from csv_plotter import crash
        try:
            path = crash.make_report(self._state_summary())
        except OSError as e:
            QMessageBox.critical(self, "エラーレポート", f"作成できませんでした: {e}")
            return
        QMessageBox.information(
            self, "エラーレポート",
            f"作成しました:\n{path}\n\nこのファイルを送ってください（CSV の中身・パス・列名は入っていません）。"
            "\nフォルダを開きます。")
        self.open_report_dir()

    def open_report_dir(self):
        from csv_plotter import crash
        d = crash.report_dir()
        d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    # ---------- CSV ----------
    def open_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "CSV を開く", "",
                                              "CSV (*.csv);;すべて (*.*)")
        if path:
            self.load(path)

    def load(self, path: str | Path) -> int | None:
        """CSV を read_csv ノードとして追加し、データページに表示する。"""
        self.node_page.scene.clearSelection()
        nid = self.node_page.add_node(READ_CSV, {"filepath_or_buffer": str(path)})
        df, err = self.state.evaluate(nid)
        from csv_plotter import crash
        crash.breadcrumb(f"CSV 読み込み: " + (f"{len(df):,} 行 × {len(df.columns)} 列"
                                            if df is not None else "失敗"))
        self.node_page.refresh_status()
        self.state.graph_changed.emit()
        self.state.select(nid)
        self.data_page.combo.set_id(nid)
        self.tabs.setCurrentWidget(self.data_page)
        if df is not None:
            self.statusBar().showMessage(
                f"{Path(path).name}: {len(df):,} 行 × {len(df.columns)} 列を読み込みました")
        if err or (df is not None and len(df.columns) == 1):
            # 読めない・1列にまとまってしまった → 読み取り形式のタブを開いて案内する
            dp = self.data_page
            dp.right.setCurrentIndex(dp.right.count() - 1)
            self.statusBar().showMessage(
                "うまく読めなかったようです。右の「読み取り形式」で区切り文字・文字コード・"
                "列名の行などを変えて「この形式で読み直す」を押してください", 30000)
        return nid

    # ---------- 自動の一時保存（落ちたとき用） ----------
    @staticmethod
    def autosave_path() -> Path:
        from csv_plotter.settings import config_path
        return config_path().with_name("autosave.json")

    def autosave(self) -> bool:
        """ノードの流れを一時ファイルに書く（変わっていなければ何もしない）。"""
        if self._loading or not self.state.graph.nodes:
            return False
        try:
            self.multi_page.store()
            data = self.state.graph.to_dict()
            import datetime
            text = json.dumps(data, ensure_ascii=False, default=str)
            if text == self._autosaved:
                return False
            p = self.autosave_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            body = json.dumps({"saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                               "flow": data}, ensure_ascii=False, default=str)
            tmp.write_text(body, encoding="utf-8")
            os.replace(tmp, p)       # 書いている途中で落ちても、前の一時ファイルは壊れない
            self._autosaved = text
            return True
        except Exception:  # noqa: BLE001  一時保存の失敗で作業を止めない
            return False

    def offer_restore(self) -> bool:
        """起動時: 前回の作業（一時ファイル）があれば、続きから読み込むか最初からにするか聞く。"""
        p = self.autosave_path()
        try:
            saved = json.loads(p.read_text(encoding="utf-8"))
            g = Graph.from_dict(saved["flow"])
        except Exception:  # noqa: BLE001  無い・壊れている → 最初から
            return False
        if not g.nodes:
            return False
        from csv_plotter import crash
        when = str(saved.get("saved_at", "")).replace("T", " ")
        head = ("前回は正常に終了しませんでした。\n" if crash.previous_run_was_unclean() else "")
        box = QMessageBox(self)
        box.setWindowTitle("前回の作業")
        box.setText(f"{head}前回のノードの流れ（ノード {len(g.nodes)} 個、{when} の時点）が残っています。\n"
                    "続きから読み込みますか？")
        cont = box.addButton("続きから読み込む", QMessageBox.AcceptRole)
        box.addButton("最初から", QMessageBox.RejectRole)
        box.setDefaultButton(cont)
        box.exec()
        if box.clickedButton() is not cont:
            return False
        self.restore_graph(g)
        self.statusBar().showMessage("前回の作業を読み込みました（CSV は読み直しています）", 15000)
        return True

    def restore_graph(self, g: Graph) -> None:
        self._loading = True
        try:
            self.state.set_graph(g)
            self.node_page.reload_graph()
        finally:
            self._loading = False
        self.dirty = True          # まだファイルには保存していない
        self.tabs.setCurrentWidget(self.node_page)

    def _mark_dirty(self):
        if not self._loading and self.state.graph.nodes:
            self.dirty = True

    def confirm_discard(self) -> bool:
        """未保存の変更があれば「保存する / 保存しない / キャンセル」を聞く。続けてよければ True。"""
        if not (self.dirty and self.ask_before_close and self.state.graph.nodes):
            return True
        r = QMessageBox.question(
            self, "保存していない変更", "ノードの流れに保存していない変更があります。保存しますか？",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Cancel:
            return False
        if r == QMessageBox.Save:
            return self.save_flow()
        return True

    def closeEvent(self, e):
        self.node_page.commit_pending()
        if self.confirm_discard():
            e.accept()
        else:
            e.ignore()

    # ---------- ノードの流れ ----------
    def open_flow(self):
        if not self.confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "ノードの流れを開く", "",
                                              "ノードの流れ (*.json)")
        if not path:
            return
        try:
            g = Graph.load(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "読み込みエラー", str(e))
            return
        exprs = [n for n in g.nodes.values() if n.key == "expression"]
        if exprs:
            ans = QMessageBox.question(
                self, "自由記述の式が入っています",
                f"このファイルには自由記述 (expression) のノードが {len(exprs)} 個あります。\n"
                "式はこのパソコン上で Python として動きます。\n"
                "自分で作ったファイルか、信頼できる人から受け取ったファイルだけ開いてください。\n\n"
                "開きますか？")
            if ans != QMessageBox.Yes:
                return
        self.flow_path = Path(path)
        self._loading = True
        try:
            self.state.set_graph(g)
            self.node_page.reload_graph()
        finally:
            self._loading = False
        self.dirty = False
        self.tabs.setCurrentWidget(self.node_page)

    def save_flow(self, ask: bool = False):
        path = self.flow_path
        if ask or path is None:
            p, _ = QFileDialog.getSaveFileName(self, "ノードの流れを保存", "flow.json",
                                               "ノードの流れ (*.json)")
            if not p:
                return False
            path = Path(p)
        self.node_page.commit_pending()
        self.multi_page.store()
        self.state.graph.save(str(path))
        self.flow_path = path
        self.dirty = False
        self.statusBar().showMessage(f"保存しました: {path}")
        return True

    def export_script(self):
        p, _ = QFileDialog.getSaveFileName(self, "pandas コードとして書き出す", "flow.py",
                                           "Python (*.py)")
        if p:
            Path(p).write_text(self.state.graph.script(), encoding="utf-8")
            self.statusBar().showMessage(f"書き出しました: {p}")

    # ---------- CSV 書き出し (to_csv) ----------
    def export_csv(self, nid: int | None = None, path: str | None = None,
                   encoding: str = "utf-8-sig") -> str | None:
        """ノードの結果を CSV に保存する。utf-8-sig は Excel でそのまま開ける文字コード。"""
        if nid is None:
            nid = self.node_page.current if self.node_page.current is not None \
                else self.data_page.combo.current_id()
        if nid is None or nid not in self.state.graph.nodes:
            QMessageBox.information(self, "CSV に書き出す", "書き出すノードを選んでください")
            return None
        self.node_page.commit_pending()
        df, err = self.state.evaluate(nid)
        if df is None:
            QMessageBox.critical(self, "CSV に書き出す", err or "結果がありません")
            return None
        if path is None:
            n = self.state.graph.nodes[nid]
            stem = (n.name or f"{n.key}_{nid}").replace("/", "_").replace("\\", "_")
            path, _ = QFileDialog.getSaveFileName(self, "CSV に書き出す (to_csv)", f"{stem}.csv",
                                                  "CSV (*.csv)")
            if not path:
                return None
        if Path(path).suffix.lower() != ".csv":
            path += ".csv"
        # 行番号（インデックス）が 0,1,2… のときは書かない。集計結果など見出しがあるときは書く
        idx = df.index
        plain = isinstance(idx, pd.RangeIndex) and idx.start == 0 and idx.step == 1 \
            and idx.name is None
        from csv_plotter.settings import settings
        if settings["csv_formula_guard"]:
            df = guard_formulas(df)
        try:
            df.to_csv(path, index=not plain, encoding=encoding)
        except OSError as e:
            QMessageBox.critical(self, "CSV に書き出す", f"保存できませんでした: {e}\n"
                                 "（Excel などで開いたままだと保存できません）")
            return None
        from csv_plotter import crash
        crash.breadcrumb(f"CSV 書き出し: {len(df):,} 行 × {len(df.columns)} 列")
        self.statusBar().showMessage(f"CSV に書き出しました: {path}（{len(df):,} 行）", 10000)
        return path


FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def guard_formulas(df: pd.DataFrame) -> pd.DataFrame:
    """文字の列で = + - @ で始まる値の前に ' を付ける（Excel で開いたとき数式として動かないように）。
    数値の列や、-1.5 のような数に読める文字はそのまま。"""
    out = None
    for c in df.columns:
        s = df[c]
        if not (pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s)):
            continue
        txt = s.astype("string")
        hit = txt.str.startswith(FORMULA_START, na=False) & pd.to_numeric(txt, errors="coerce").isna()
        if hit.any():
            out = df.copy() if out is None else out
            out[c] = s.where(~hit, "'" + txt)
    return df if out is None else out
