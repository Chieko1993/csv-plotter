import pandas as pd
import pytest

pytest.importorskip("PySide6")


@pytest.fixture
def win(tmp_path):
    from PySide6.QtWidgets import QApplication

    from csv_plotter.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    w = MainWindow()
    w.show()
    yield w
    w.close()
    app.processEvents()


@pytest.fixture
def csv(tmp_path):
    p = tmp_path / "d.csv"
    pd.DataFrame({"x": [1, 2, 3, 4], "y": [10, 20, 30, 20], "g": [1, 1, 2, 2]}).to_csv(
        p, index=False)
    return p


def test_data_page_shows_csv_and_summary(win, csv):
    nid = win.load(csv)
    dp = win.data_page
    assert dp.df.shape == (4, 3)
    assert dp.model.rowCount() == 4
    assert dp.summary_model.rowCount() == 3       # 列ごとの概要
    dp.search.val.setText("20")
    dp.search.search()
    assert dp.search.last_rows == [1, 3]
    assert win.state.current == nid


def test_node_flow_query_builder_and_plot(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.select(src)
    q = np_.add_node("query")
    assert win.state.graph.nodes[q].inputs == [src]      # 選択中のノードに自動でつながる
    qb = np_.query
    assert qb.isVisibleTo(np_)
    # グループ1: x >= 2 and g == 2  /  グループ2: y == 10   → or
    g1 = qb.tree.topLevelItem(0)
    c = g1.child(0)
    qb.tree.itemWidget(c, 0).setCurrentText("x")
    qb.tree.itemWidget(c, 1).setCurrentIndex(qb.tree.itemWidget(c, 1).findData(">="))
    qb.tree.itemWidget(c, 2).setText("2")
    qb.add_condition("g", "==", "2", group=g1)
    g2 = qb.add_group(with_condition=False)
    qb.add_condition("y", "==", "10", group=g2)
    assert qb.expression() == "((`x` >= 2) and (`g` == 2)) or (`y` == 10)"
    qb._update_count()
    assert qb.count.text().startswith("一致: 3 / 4")
    np_.apply()
    out = win.state.graph.cached(q)
    assert out.index.tolist() == [0, 2, 3]
    # 操作ノードを追加して設定
    gb = np_.add_node("groupby")
    np_.apply()
    assert win.state.graph.cached(gb) is not None
    # 設定を開き直しても値が残っている
    np_.scene.select(q)
    assert np_.query.expression() == "((`x` >= 2) and (`g` == 2)) or (`y` == 10)"
    # グラフページで query の結果を描く
    win.tabs.setCurrentWidget(win.graph_page)
    gp = win.graph_page
    gp.combo.set_id(q)
    gp._load_source()
    for i in range(gp.kind.count()):
        gp.kind.setCurrentIndex(i)
        gp.update_estimate()
        assert "見積もり" in gp.est.text()
        gp.draw()
    assert "実測" in gp.est.text()


def test_flow_save_and_load(win, csv, tmp_path):
    src = win.load(csv)
    win.node_page.scene.select(src)
    win.node_page.add_node("head")
    p = tmp_path / "flow.json"
    win.flow_path = p
    win.save_flow()
    from csv_plotter.graph.model import Graph
    win.state.set_graph(Graph())
    win.node_page.reload_graph()
    assert not win.node_page.scene.items_by_id
    win.flow_path = None
    g = Graph.load(str(p))
    win.state.set_graph(g)
    win.node_page.reload_graph()
    assert len(win.node_page.scene.items_by_id) == 2 and len(win.node_page.scene.edges) == 1


def test_delete_node_and_settings_page(win, csv):
    src = win.load(csv)
    win.node_page.scene.select(src)
    h = win.node_page.add_node("head")
    win.node_page.scene.select(h)
    win.node_page.scene.delete_selected()
    assert h not in win.state.graph.nodes
    sp = win.settings_page
    sp.max_points.setValue(5000)
    sp.save()
    from csv_plotter.settings import settings
    assert settings["max_points"] == 5000
    sp.reset()
