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


def test_data_panel_filter_and_search(tmp_path):
    from PySide6.QtWidgets import QApplication

    from csv_plotter.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    p = tmp_path / "d.csv"
    p.write_text("x,y\n1,10\n2,20\n3,30\n4,20\n", encoding="utf-8")
    w = MainWindow()
    w.load(p)
    w.data_panel.add_condition("x", ">=", "2")
    assert w.data_panel.expr.text() == "(`x` >= 2)"
    w.data_panel.apply()
    assert w.view_df.index.tolist() == [1, 2, 3]
    assert w.model.rowCount() == 3
    w.data_panel.search_val.setText("20")
    w.data_panel.search()
    assert w.data_panel._last_rows == [1, 3]
    w.draw_plot()  # 絞り込み後のデータで描ける
    w.data_panel.clear_filter()
    assert len(w.view_df) == 4
    w.close()
    app.processEvents()
