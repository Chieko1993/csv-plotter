from __future__ import annotations

import os
import sys

import matplotlib

matplotlib.use("QtAgg")
import matplotlib.pyplot as plt  # noqa: E402
import seaborn as sns  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


def setup_style() -> None:
    sns.set_theme(style="whitegrid")
    # 日本語の列名が豆腐(□)にならないよう Windows 標準フォントを優先
    from matplotlib import font_manager

    installed = {f.name for f in font_manager.fontManager.ttflist}
    jp = [f for f in ("Meiryo", "Yu Gothic", "MS Gothic", "Noto Sans CJK JP")
          if f in installed]
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = jp + ["DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    setup_style()
    app = QApplication(argv)
    from csv_plotter.ui.main_window import MainWindow

    win = MainWindow()
    win.show()
    if os.environ.get("CSV_PLOTTER_SMOKE"):
        return smoke_test(win)
    if len(argv) > 1:  # CSV をアイコンにドラッグ&ドロップして起動した場合
        win.load(argv[1])
    return app.exec()


def smoke_test(win) -> int:
    """exe ビルド後の起動確認用。全グラフを描いて終了する。"""
    import numpy as np
    import pandas as pd

    from csv_plotter import plots
    from csv_plotter.options import defaults
    from csv_plotter.render import render

    rng = np.random.default_rng(0)
    df = pd.DataFrame({"a": rng.normal(size=50), "b": rng.normal(size=50),
                       "g": rng.integers(0, 3, size=50)})
    for cls in plots.all_plot_types():
        opts = defaults(cls.all_options())
        opts.update({"x": "a", "y": "b"})
        render(cls, df, opts)
    win.close()
    return 0
