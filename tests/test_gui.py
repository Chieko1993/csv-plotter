import pytest

pytest.importorskip("PySide6")


def test_main_window_loads_and_draws(tmp_path):
    from PySide6.QtWidgets import QApplication

    from csv_plotter.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    p = tmp_path / "d.csv"
    p.write_text("x,y,g\n1,2,0\n2,3,1\n3,5,0\n4,4,1\n", encoding="utf-8")
    w = MainWindow()
    w.load(p)
    assert w.df.shape == (4, 3)
    for i in range(w.plot_combo.count()):
        w.plot_combo.setCurrentIndex(i)
        w.draw_plot()
    w.close()
    app.processEvents()
