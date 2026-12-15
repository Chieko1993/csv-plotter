"""3ページ目: グラフ描画（設定・見積もり・保存）。"""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QSplitter,
                               QVBoxLayout, QWidget)

from csv_plotter import plots
from csv_plotter.data import datetime_columns, numeric_columns
from csv_plotter.estimate import estimate, update_speed_factor
from csv_plotter.render import render, save_figure
from csv_plotter.settings import settings
from csv_plotter.ui.options_tree import OptionsTree
from csv_plotter.plots.base import COLUMN_KINDS, preferred_numeric
from csv_plotter.ui.state import AppState, NodeCombo, busy


class FitCanvas(FigureCanvasQTAgg):
    """ウィンドウの大きさが変わるたびに余白を詰め直し、軸名や凡例が見切れないようにする。"""

    def resizeEvent(self, e):
        super().resizeEvent(e)
        fig = self.figure
        if fig.axes:
            try:
                grid = getattr(fig, "_grid", None)   # pairplot は凡例を外に残したまま詰める
                grid.tight_layout() if grid is not None else fig.tight_layout()
            except Exception:  # noqa: BLE001  (小さすぎて詰められない時など)
                pass
            self.draw_idle()


class GraphPage(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.df: pd.DataFrame | None = None
        self.figure = Figure(figsize=(7, 5))
        self.main_figure = self.figure     # 散布図などはこの Figure を使い回す
        self.canvas = self.nav = self.scroll = None
        self._last_est = None
        # ノードごとのグラフ設定（作業中だけ覚える。ファイルには保存しない）
        self._memory: dict[str, tuple[str, dict]] = {}
        self._cur_nid = None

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
        self.kind.currentIndexChanged.connect(lambda *_: self.rebuild_options(keep=True))
        lv.addWidget(self.kind)
        self.options = OptionsTree()
        # よく使うグループだけ最初に開く（ほかはクリックで開く。開け閉めは覚えておく）
        self.options.open_groups = {"基本", "重ね描き (条件)", "2つの列で集計", "密度 (等高線)"}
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

    def remember(self):
        """今のノードのグラフ設定（種類とオプション）を覚えておく。"""
        if self._cur_nid is None or not self.options.topLevelItemCount():
            return
        try:
            self._memory[self._cur_nid] = (self.kind.currentData(), dict(self.options.values()))
        except Exception:  # noqa: BLE001
            pass

    def _load_source(self):
        nid = self.combo.current_id()
        if nid != self._cur_nid:
            self.remember()
        w = self.window()
        if hasattr(w, "autosave"):
            w.autosave()          # 描画中に落ちても、ここまでのノードの流れは残る
            self._cur_nid = nid
            saved = self._memory.get(nid)
            if saved is not None:
                df, err = self.state.evaluate(nid)
                self.df = df
                if err:
                    self.est.setText(f"⚠ {err}")
                self._restore(*saved)
                return
        df, err = self.state.evaluate(nid)
        changed_cols = (df is None) != (self.df is None) or (
            df is not None and self.df is not None and list(df.columns) != list(self.df.columns))
        self.df = df
        if err:
            self.est.setText(f"⚠ {err}")
        if changed_cols:
            self.rebuild_options(keep=True)
        else:
            self.update_estimate()

    def rebuild_options(self, *_, keep: bool = False, override: dict | None = None):
        """オプション欄を作り直す。keep=True なら、今の値（タイトル・軸名・列など）を引き継ぐ。"""
        df = self.df
        cols = [str(c) for c in df.columns] if df is not None else []
        nums = numeric_columns(df) if df is not None else []
        dts = [str(c) for c in datetime_columns(df)] if df is not None else []
        options = settings.apply_option_defaults(self.plot_type().all_options())
        values = {}
        if keep and self.options.topLevelItemCount():
            try:
                old = self.options.values()
            except Exception:  # noqa: BLE001
                old = {}
            kinds = {o.key: o.kind for o in options}
            numeric = {o.key: o.numeric_only for o in options}
            prev_numeric = getattr(self, "_numeric_meta", {})
            for k, v in old.items():
                if k not in kinds or k == "max_points":   # 最大点数はグラフごとの初期値を使う
                    continue
                # 同じ名前でも意味の違う列 (散布図の X 軸と、箱ひげ・棒の「グループ」) は引き継がない
                if kinds[k] in COLUMN_KINDS and k in prev_numeric and prev_numeric[k] != numeric[k]:
                    continue
                if kinds[k] in COLUMN_KINDS:   # 列はその列がまだあるときだけ
                    if isinstance(v, list):
                        v = [c for c in v if c in cols]
                        if not v:
                            continue
                    elif v is not None and v not in cols:
                        continue
                values[k] = v
        values.update(override or {})
        pref = preferred_numeric(df) if df is not None else []
        if df is not None and dts and "x" in {o.key for o in options} and "x" not in values:
            if self.plot_type().key == "line":
                values["x"] = dts[0]          # 日時の列があればトレンドの X は時刻に
        self.options.build(options, cols, nums, values=values or None,
                           datetime_columns=dts, preferred_columns=pref)
        self._numeric_meta = {o.key: o.numeric_only for o in options}
        self._last_opts = None
        self.update_estimate()

    def _restore(self, kind: str, values: dict):
        """覚えておいた設定に戻す。今のデータにない列は外す。"""
        i = self.kind.findData(kind)
        if i >= 0:
            self.kind.blockSignals(True)
            self.kind.setCurrentIndex(i)
            self.kind.blockSignals(False)
        cols = [str(c) for c in self.df.columns] if self.df is not None else []
        kinds = {o.key: o.kind for o in self.plot_type().all_options()}
        vals = {}
        for k, v in values.items():
            if kinds.get(k) in COLUMN_KINDS:
                if isinstance(v, list):
                    v = [c for c in v if c in cols]
                    if not v:
                        continue
                elif v is not None and v not in cols:
                    continue
            vals[k] = v
        self.options.clear()
        self.rebuild_options(override=vals)

    def apply_settings(self):
        """設定ページで保存した初期値（配色・最大点数・dpi）を、開いているグラフにも反映する。"""
        o = {"palette": settings["palette"], "dpi": int(settings["dpi"])}
        if self.plot_type().downsample and self.plot_type().default_max_points == 100_000:
            o["max_points"] = int(settings["max_points"])
        self.rebuild_options(keep=True, override=o)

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
        # すぐ描けるときは何も出さない（1秒を超えそうなときだけ表示）
        self.est.setText(e.text() + warn if e.seconds >= 1 else "")
        self.est.setStyleSheet("color: #b45f06;" if e.heavy else "")

    # ---------- 描画・保存 ----------
    def _set_canvas(self, fig: Figure):
        for w in (self.nav, self.scroll, self.canvas):
            if w is not None:
                self.plot_layout.removeWidget(w)
                w.deleteLater()
        self.scroll = None
        self.figure = fig
        self.canvas = FitCanvas(fig)
        self.nav = NavigationToolbar2QT(self.canvas, self.plot_area)
        self.plot_layout.addWidget(self.nav)
        self.plot_layout.addWidget(self.canvas, 1)

    def draw(self):
        if self.df is None:
            QMessageBox.information(self, "CSV Plotter", "描くデータを選んでください")
            return
        self.remember()
        cls = self.plot_type()
        opts = self.options.values()
        est = estimate(cls, self.df, opts, 1.0)
        from csv_plotter import crash
        kinds = ", ".join(f"{k}={self.df[c].dtype}" for k in ("x", "y", "hue")
                          if (c := opts.get(k)) and c in self.df.columns)
        crash.breadcrumb(f"グラフ描画 開始: {cls.key}, {len(self.df):,} 行, 見積もり "
                         f"{est.seconds:.1f} 秒, {kinds}")
        t0 = time.perf_counter()
        try:
            with busy():
                if not cls.figure_level and self.figure is not self.main_figure:
                    self._set_canvas(self.main_figure)
                fig = render(cls, self.df, opts, None if cls.figure_level else self.main_figure)
                if fig is not self.figure:
                    self._set_canvas(fig)
                self.canvas.draw()
                try:   # 画面の大きさと文字の大きさが決まってから詰め直す（見切れ防止）
                    grid = getattr(fig, "_grid", None)
                    grid.tight_layout() if grid is not None else fig.tight_layout()
                except Exception:  # noqa: BLE001
                    pass
                self.canvas.draw()
        except Exception as e:  # noqa: BLE001
            crash.breadcrumb(f"グラフ描画 エラー: {type(e).__name__}")
            if not isinstance(e, ValueError):
                import sys
                crash.log_exception(*sys.exc_info(), where="グラフ描画")
            msg = str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"
            QMessageBox.critical(self, "描画エラー", msg)
            return
        notes = getattr(fig, "_notes", [])
        actual = time.perf_counter() - t0
        crash.breadcrumb(f"グラフ描画 終了: {actual:.1f} 秒")
        settings["speed_factor"] = update_speed_factor(float(settings["speed_factor"]),
                                                       est.seconds, actual)
        settings.save()
        self.update_estimate()
        extra = (f"前回の実測: {actual:.1f} 秒" if actual >= 1 else "") + \
            "".join(f"\n⚠ {n}" for n in notes)
        self.est.setText("\n".join(t for t in (self.est.text(), extra.strip("\n")) if t))
        if notes:
            self.est.setStyleSheet("color: #b45f06;")
        alerts = getattr(fig, "_alerts", [])
        if alerts:     # 自動で描き方を変えたときは、理由が分かるようにポップアップでも知らせる
            QMessageBox.information(self, "描き方を自動で変えました", "\n\n".join(alerts))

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
            self.window().statusBar().showMessage("保存できませんでした")
            QMessageBox.critical(self, "保存エラー", str(e))
            return
        self.window().statusBar().showMessage(f"保存しました: {path}")
