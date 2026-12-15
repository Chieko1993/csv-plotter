"""4ページ目: 設定。"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFontComboBox,
                               QFormLayout, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from csv_plotter.plots.base import PALETTES
from csv_plotter.settings import DEFAULTS, settings


class SettingsPage(QWidget):
    saved = Signal()   # 保存したら、開いているグラフの初期値にも反映する

    def __init__(self, apply_style, parent=None):
        super().__init__(parent)
        self.apply_style = apply_style
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.font = QFontComboBox()
        self.font_auto = QComboBox()
        self.font_auto.addItems(["自動 (Meiryo / Yu Gothic)", "下で選んだフォント"])
        self.font_size = QDoubleSpinBox()
        self.font_size.setRange(5, 40)
        self.theme = QComboBox()
        self.theme.addItems(["whitegrid", "darkgrid", "white", "dark", "ticks"])
        self.palette = QComboBox()
        self.palette.addItems(PALETTES)
        self.max_points = QSpinBox()
        self.max_points.setRange(0, 100_000_000)
        self.max_points.setSingleStep(10_000)
        self.max_points.setSpecialValueText("0 (全点)")
        self.dpi = QSpinBox()
        self.dpi.setRange(50, 1200)
        self.dpi.setSingleStep(50)
        self.encoding = QComboBox()
        self.encoding.addItems(["auto", "utf-8-sig", "cp932", "utf-8"])
        self.preview_rows = QSpinBox()
        self.preview_rows.setRange(10, 100_000)
        self.speed = QLabel()
        form.addRow("グラフの文字", self.font_auto)
        form.addRow("フォント", self.font)
        self.font_note = QLabel("")
        self.font_note.setWordWrap(True)
        form.addRow("", self.font_note)
        self.font.currentFontChanged.connect(lambda *_: self._font_check())
        self.font_auto.currentIndexChanged.connect(lambda *_: self._font_check())
        form.addRow("文字の大きさ", self.font_size)
        form.addRow("見た目 (seaborn の style)", self.theme)
        form.addRow("配色の初期値 (palette)", self.palette)
        form.addRow("描画する最大点数の初期値", self.max_points)
        form.addRow("PNG の解像度の初期値 (dpi)", self.dpi)
        form.addRow("CSV の文字コード (encoding)", self.encoding)
        form.addRow("ノード結果のプレビュー行数", self.preview_rows)
        form.addRow("この PC の速さの補正値", self.speed)
        self.allow_expr = QCheckBox("自由記述 (expression) の式を動かす")
        self.allow_expr.setToolTip("オフにすると式のノードはエラーになり、式は動きません。"
                                   "人から受け取った流れの中身を安全に見たいときに")
        form.addRow("安全", self.allow_expr)
        self.formula_guard = QCheckBox("CSV 書き出しで = + - @ で始まる文字に ' を付ける")
        self.formula_guard.setToolTip("Excel で開いたときに、値が数式として動かないようにします")
        form.addRow("", self.formula_guard)
        v.addLayout(form)
        row = QHBoxLayout()
        save = QPushButton("保存して反映")
        save.clicked.connect(self.save)
        reset = QPushButton("初期値に戻す")
        reset.clicked.connect(self.reset)
        row.addWidget(save)
        row.addWidget(reset)
        row.addStretch(1)
        v.addLayout(row)
        self.path = QLabel(f"保存先: {settings.path}")
        self.path.setWordWrap(True)
        v.addWidget(self.path)
        v.addStretch(1)
        self.load()

    def load(self):
        s = settings
        self.font_auto.setCurrentIndex(1 if s["font_family"] else 0)
        if s["font_family"]:
            self.font.setCurrentText(s["font_family"])
        self.font_size.setValue(float(s["font_size"]))
        self.theme.setCurrentText(s["theme"])
        self.palette.setCurrentText(s["palette"])
        self.max_points.setValue(int(s["max_points"]))
        self.dpi.setValue(int(s["dpi"]))
        self.encoding.setCurrentText(s["encoding"])
        self.preview_rows.setValue(int(s["preview_rows"]))
        self.allow_expr.setChecked(bool(s["allow_expression"]))
        self.formula_guard.setChecked(bool(s["csv_formula_guard"]))
        self.speed.setText(f"{float(s['speed_factor']):.2f}（描画するたびに自動で調整）")
        self._font_check()

    def save(self):
        s = settings
        s["font_family"] = self.font.currentText() if self.font_auto.currentIndex() else ""
        s["font_size"] = self.font_size.value()
        s["theme"] = self.theme.currentText()
        s["palette"] = self.palette.currentText()
        s["max_points"] = self.max_points.value()
        s["dpi"] = self.dpi.value()
        s["encoding"] = self.encoding.currentText()
        s["preview_rows"] = self.preview_rows.value()
        s["allow_expression"] = self.allow_expr.isChecked()
        s["csv_formula_guard"] = self.formula_guard.isChecked()
        s.save()
        self.apply_style()
        self._font_check()
        self.saved.emit()
        self.window().statusBar().showMessage("設定を保存しました（グラフは次の描画から反映）")

    def _font_check(self):
        from csv_plotter.app import font_has_japanese, used_font
        if self.font_auto.currentIndex() == 0:
            self.font.setEnabled(False)
            self.font_note.setText(f"いま使っているフォント: {used_font()}")
            self.font_note.setStyleSheet("color: #555;")
            return
        self.font.setEnabled(True)
        name = self.font.currentFont().family()
        if font_has_japanese(name):
            self.font_note.setText("日本語も表示できます")
            self.font_note.setStyleSheet("color: #555;")
        else:
            self.font_note.setText(f"⚠ 「{name}」には日本語の文字がないので、日本語の列名が □ になります。"
                                   "Meiryo / Yu Gothic などを選んでください")
            self.font_note.setStyleSheet("color: #b00;")

    def reset(self, confirm: bool = True):
        if confirm and QMessageBox.question(
                self, "初期値に戻す", "設定をすべて初期値に戻して保存します。よろしいですか？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        speed = settings["speed_factor"]
        settings.values = dict(DEFAULTS)
        settings["speed_factor"] = speed
        self.load()
        self.save()
