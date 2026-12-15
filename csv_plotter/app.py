from __future__ import annotations

import os
import sys

import matplotlib

matplotlib.use("QtAgg")
import matplotlib.pyplot as plt  # noqa: E402
import seaborn as sns  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


def setup_style() -> None:
    from matplotlib import font_manager

    from csv_plotter.settings import settings

    fs = float(settings["font_size"])
    # seaborn のテーマは軸名・目盛りの大きさを固定で入れるので、まとめて設定する
    sns.set_theme(style=settings["theme"], rc={
        "font.size": fs, "axes.labelsize": fs * 1.1, "axes.titlesize": fs * 1.2,
        "xtick.labelsize": fs, "ytick.labelsize": fs, "legend.fontsize": fs,
        "legend.title_fontsize": fs * 1.05})
    installed = {f.name for f in font_manager.fontManager.ttflist}
    # 日本語の列名が豆腐(□)にならないよう Windows 標準フォントを優先
    jp = [f for f in ("Meiryo", "Yu Gothic", "MS Gothic", "Noto Sans CJK JP")
          if f in installed]
    if settings["font_family"]:
        jp.insert(0, settings["font_family"])
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = jp + ["DejaVu Sans"]
    plt.rcParams["font.size"] = fs
    plt.rcParams["figure.dpi"] = 100      # 画面表示の基準（PC の matplotlibrc に左右されない）
    plt.rcParams["axes.unicode_minus"] = False


def used_font() -> str:
    """実際にグラフで使われるフォント名。"""
    from matplotlib import font_manager
    try:
        path = font_manager.findfont(font_manager.FontProperties(family="sans-serif"))
        return font_manager.FontProperties(fname=path).get_name()
    except Exception:  # noqa: BLE001
        return "?"


def font_has_japanese(name: str) -> bool:
    """そのフォントで日本語（あ・漢字）が表示できるか。"""
    from matplotlib import font_manager
    try:
        from fontTools.ttLib import TTFont
        path = font_manager.findfont(font_manager.FontProperties(family=name),
                                     fallback_to_default=False)
        font = TTFont(path, fontNumber=0, lazy=True)
        cmap = font.getBestCmap() or {}
        return ord("あ") in cmap and ord("液") in cmap
    except Exception:  # noqa: BLE001
        return False


def _install_error_log(app) -> None:
    """pythonw.exe で起動するとエラーが見えないので、レポートに書いてダイアログにも出す。
    フリーズ・クラッシュの記録もここで始める（csv_plotter.crash）。"""
    from csv_plotter import crash

    crash.install(app)
    base = sys.excepthook

    def hook(exc_type, exc, tb):
        base(exc_type, exc, tb)
        try:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.critical(None, "CSV Plotter エラー",
                                 f"{exc_type.__name__}: {exc}\n\n"
                                 "記録しました（ヘルプ → エラーレポートを作成 で送れます）")
        except Exception:  # noqa: BLE001
            pass

    sys.excepthook = hook


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    setup_style()
    app = QApplication(argv)
    if not os.environ.get("CSV_PLOTTER_SMOKE"):
        _install_error_log(app)
    from csv_plotter.ui.main_window import MainWindow

    win = MainWindow()
    win.show()
    if os.environ.get("CSV_PLOTTER_SMOKE"):
        return smoke_test(win)
    from csv_plotter import crash
    restored = win.offer_restore()       # 前回の作業（一時ファイル）から続けるか聞く
    if crash.previous_run_was_unclean() and not restored:
        win.statusBar().showMessage(
            "前回は正常に終了しませんでした。ヘルプ → エラーレポートを作成 で記録をまとめられます",
            30000)
    if len(argv) > 1:  # CSV をアイコンにドラッグ&ドロップして起動した場合
        win.load(argv[1])
    return app.exec()


def smoke_test(win) -> int:
    """配布物の起動確認用。全グラフを描いて PNG/PDF に保存し、終了する。"""
    import numpy as np
    import pandas as pd

    from csv_plotter import plots
    from csv_plotter.options import autofill
    from csv_plotter.render import render

    rng = np.random.default_rng(0)
    df = pd.DataFrame({"a": rng.normal(size=50), "b": rng.normal(size=50),
                       "g": rng.integers(0, 3, size=50)})
    from csv_plotter import ops

    if len(plots.all_plot_types()) < 5 or len(ops.all_operations()) < 30:
        return 2  # プラグインが exe に同梱されていない
    import tempfile
    from pathlib import Path

    from csv_plotter.render import save_figure
    out = Path(tempfile.mkdtemp())
    for cls in plots.all_plot_types():
        fig = render(cls, df, autofill(cls.all_options(), list(df.columns), list(df.columns)))
        save_figure(fig, out / f"{cls.key}.png")   # 軽くした配布物でも保存できるか
        save_figure(fig, out / f"{cls.key}.pdf")
    # 対数軸（目盛りが数式 10^2 の形）と、日本語・記号の入った文字も保存できるか
    sc = plots.get("scatter")
    o = autofill(sc.all_options(), list(df.columns), list(df.columns))
    fig = render(sc, df.abs() + 0.1, {**o, "logx": True, "logy": True,
                                      "title": "温度 R² $x^2$ ±℃"})
    save_figure(fig, out / "log.png")
    save_figure(fig, out / "log.pdf")
    # 使用例が全ノードで動くか
    from csv_plotter.ops.examples import EXAMPLES, run
    for key in EXAMPLES:
        run(key)
    from csv_plotter import multi
    from csv_plotter.options import defaults
    for kind in multi.KINDS:   # 複数グラフも全種類
        items = [(multi.Layer(1, x="a", y="b", cmap_col="g" if kind == "scatter" else None),
                  "A", df),
                 (multi.Layer(2, x="a", y="a", right_axis=kind in multi.USES_X), "B", df)]
        fig = multi.render_layers(kind, items, defaults(multi.common_options(kind)))
        save_figure(fig, out / f"multi_{kind}.png")
        save_figure(fig, out / f"multi_{kind}.pdf")
    win.close()
    return 0
