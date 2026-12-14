"""4ページ目: 設定。"""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFontComboBox,
                               QFormLayout, QHBoxLayout, QLabel, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

from csv_plotter.plots.base import PALETTES
from csv_plotter.settings import DEFAULTS, settings


class SettingsPage(QWidget):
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
        form.addRow("文字の大きさ", self.font_size)
        form.addRow("見た目 (seaborn の style)", self.theme)
        form.addRow("配色の初期値 (palette)", self.palette)
        form.addRow("描画する最大点数の初期値", self.max_points)
        form.addRow("PNG の解像度の初期値 (dpi)", self.dpi)
        form.addRow("CSV の文字コード (encoding)", self.encoding)
        form.addRow("ノード結果のプレビュー行数", self.preview_rows)
        form.addRow("この PC の速さの補正値", self.speed)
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
        self.speed.setText(f"{float(s['speed_factor']):.2f}（描画するたびに自動で調整）")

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
        s.save()
        self.apply_style()
        self.window().statusBar().showMessage("設定を保存しました（グラフは次の描画から反映）")

    def reset(self):
        speed = settings["speed_factor"]
        settings.values = dict(DEFAULTS)
        settings["speed_factor"] = speed
        self.load()
        self.save()
