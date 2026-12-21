import pandas as pd
import pytest

pytest.importorskip("PySide6")


@pytest.fixture
def win(tmp_path):
    from PySide6.QtWidgets import QApplication

    from csv_plotter.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    w = MainWindow()
    w.ask_before_close = False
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
        assert gp._last_est is not None and gp._last_est.seconds < 1
        assert gp.est.text() == ""          # 1秒未満なら見積もりは出さない
        gp.draw()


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
    sp.reset(confirm=False)


def test_query_added_first_then_wired(win, csv):
    """クエリを先に置いてから線をつないでも、列の候補が入り、空の条件はエラーにならない。"""
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.clearSelection()
    q = np_.add_node("query")
    assert win.state.graph.nodes[q].inputs == [None]
    qb = np_.query
    c = qb.tree.topLevelItem(0).child(0)
    assert qb.tree.itemWidget(c, 0).count() == 0
    # 後から線をつなぐ（出力 ● → 入力 ● のドラッグと同じ処理）
    win.state.graph.connect(src, q, 0)
    np_.scene._rebuild_edges()
    np_.scene.graph_changed.emit()
    c = qb.tree.topLevelItem(0).child(0)
    combo = qb.tree.itemWidget(c, 0)
    assert [combo.itemText(i) for i in range(combo.count())] == ["x", "y", "g"]
    # 値が空のまま適用 → エラーにせず全行を通す
    np_.apply()
    df, err = win.state.evaluate(q)
    assert err is None and len(df) == 4
    assert "エラー" not in np_.result.text()
    # 値を入れれば絞り込まれる
    qb.tree.itemWidget(c, 0).setCurrentText("y")
    qb.tree.itemWidget(c, 2).setText("20")
    np_.apply()
    assert win.state.graph.cached(q).index.tolist() == [1, 3]


def test_between_partial_value_does_not_raise(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.select(src)
    q = np_.add_node("query")
    qb = np_.query
    c = qb.tree.topLevelItem(0).child(0)
    qb.tree.itemWidget(c, 1).setCurrentIndex(qb.tree.itemWidget(c, 1).findData("between"))
    qb.tree.itemWidget(c, 2).setText("5")
    qb._update_count()                      # ダイアログ（例外）にならない
    assert "入力途中" in qb.count.text()
    np_.apply()                             # 未完成なので適用しない
    assert "未完成" in np_.result.text()
    assert win.state.graph.nodes[q].opts.get("expr", "") == ""


def test_column_nodes_start_without_error(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.select(src)
    n = np_.add_node("sort_values")
    df, err = win.state.evaluate(n)
    assert err is None and df["x"].tolist() == [1, 2, 3, 4]


def test_second_csv_does_not_overlap(win, csv):
    a = win.load(csv)
    b = win.load(csv)
    items = win.node_page.scene.items_by_id
    assert abs(items[a].pos().y() - items[b].pos().y()) > 60


def test_unapplied_changes_are_applied_on_switch(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.select(src)
    h = np_.add_node("head")
    np_.apply()
    tree = np_.options
    spin = [tree.itemWidget(it, 1) for it in _items(tree) if it.text(0).startswith("n")][0]
    spin.setValue(2)
    np_.scene.select(src)                  # 適用せずに別のノードへ
    assert win.state.graph.nodes[h].opts["n"] == 2
    assert len(win.state.evaluate(h)[0]) == 2


def test_not_connected_message_is_gentle(win):
    np_ = win.node_page
    n = np_.add_node("head")
    np_._show_result(n)
    assert "ドラッグしてつない" in np_.result.text()
    assert "エラー" not in np_.result.text()


def _items(tree):
    from PySide6.QtWidgets import QTreeWidgetItemIterator
    it = QTreeWidgetItemIterator(tree)
    while it.value():
        yield it.value()
        it += 1


def test_palette_search(win):
    pal = win.node_page.palette
    win.node_page.search.setText("sort")
    shown = [pal.topLevelItem(i).child(j).text(0) for i in range(pal.topLevelItemCount())
             for j in range(pal.topLevelItem(i).childCount())
             if not pal.topLevelItem(i).child(j).isHidden()]
    assert "sort_values" in shown and "query" not in shown


def test_undo_and_duplicate(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.select(src)
    h = np_.add_node("head")
    assert h in win.state.graph.nodes
    np_.duplicate()
    assert len(win.state.graph.nodes) == 3
    dup = max(win.state.graph.nodes)
    assert win.state.graph.nodes[dup].inputs == [src]
    np_.undo()
    assert len(win.state.graph.nodes) == 2
    np_.undo()
    assert len(win.state.graph.nodes) == 1


def test_unsaved_flow_asks_before_close(win, csv, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    win.load(csv)
    assert win.dirty
    win.ask_before_close = True
    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: asked.append(1) or QMessageBox.Cancel))
    assert win.confirm_discard() is False and asked
    win.ask_before_close = False


def test_graph_settings_survive_kind_switch_and_pairplot_scrolls(win, csv):
    src = win.load(csv)
    win.tabs.setCurrentWidget(win.graph_page)
    gp = win.graph_page
    gp.combo.set_id(src)
    gp._load_source()
    tree = gp.options
    title = [tree.itemWidget(it, 1) for it in _items(tree) if it.text(0) == "タイトル"][0]
    title.setText("液面の変化")
    gp.kind.setCurrentIndex(gp.kind.findData("line"))
    assert gp.options.values()["title"] == "液面の変化"
    gp.kind.setCurrentIndex(gp.kind.findData("pairplot"))
    gp.draw()
    gp.canvas.resize(500, 400)                   # 小さい画面でも詰め直して見切れない
    assert getattr(gp.figure, "_grid", None) is not None
    gp.kind.setCurrentIndex(gp.kind.findData("scatter"))
    gp.draw()
    assert gp.figure is gp.main_figure


def test_result_table_tabs_rows_and_stats(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.select(src)
    assert np_.preview_model.rowCount() == 4
    np_.result_tabs.setCurrentWidget(np_.stats)
    assert np_.stats_model.rowCount() == 3          # 列ごとに1行


def test_result_rows_any_range(win, tmp_path):
    """結果の表は、開始・終わりの欄で好きな範囲の行（iloc）を表示できる。"""
    import pandas as pd
    p = tmp_path / "many.csv"
    pd.DataFrame({"a": range(1000), "b": range(1000)}).to_csv(p, index=False)
    src = win.load(str(p))
    np_ = win.node_page
    np_.scene.select(src)
    m = np_.preview_model
    from PySide6.QtCore import Qt
    assert m.rowCount() == 200 and m.headerData(0, Qt.Vertical) == "0"
    np_.row_start.setValue(500)                    # 開始だけ変えると幅はそのまま
    assert m.rowCount() == 200 and m.headerData(0, Qt.Vertical) == "500"
    np_.row_end.setValue(509)
    assert m.rowCount() == 10 and m.headerData(9, Qt.Vertical) == "509"
    np_.row_end.setValue(100)                      # 開始より前なら開始も合わせる
    assert np_.row_start.value() == 100 and m.rowCount() == 1
    np_.row_end.setValue(119)
    np_.row_start.setValue(300)                    # 20 行の幅のままずれる
    assert np_.row_end.value() == 319 and m.rowCount() == 20
    np_.set_row_range(0, 99)
    np_._jump_rows(tail=True)
    assert m.rowCount() == 100 and m.headerData(99, Qt.Vertical) == "999"
    np_.row_end.setValue(5000)                     # 行数を超えた値は最後の行まで
    assert np_.row_end.value() == 999
    assert "900 ～ 999" in np_.result.text()


def test_node_text_fits_for_every_node_type(win):
    """全部のノードで、見出し（名前 #番号）が枠に収まり、入力名が本文と重ならない。"""
    from PySide6.QtGui import QFontMetrics
    from csv_plotter import ops
    from csv_plotter.ui.node_editor import HEAD, W, NodeItem
    np_ = win.node_page
    tf, _bf, _sf = NodeItem.fonts()
    fm = QFontMetrics(tf)
    keys = ["read_csv"] + [c.key for c in ops.all_operations()]
    for key in keys:
        nid = np_.add_node(key, select=False)
        item = np_.scene.items_by_id[nid]
        n = win.state.graph.nodes[nid]
        n.id, n.enabled = 999, False                # 番号が3桁・無効でも収まるか
        assert item.w >= W
        assert fm.horizontalAdvance(NodeItem.title_text(n)) <= item.w - 18, key
        n.enabled = True
        n.id = nid
        if len(item.in_ports) > 1:
            assert all(pt.y() > HEAD for pt in item.in_ports), key   # 見出しと重ならない
        item.update()
    win.node_page.scene.views()[0].viewport().grab()   # 実際に描いてもエラーにならない


def _set_spin(np_, label_prefix, value):
    tree = np_.options
    w = [tree.itemWidget(it, 1) for it in _items(tree) if it.text(0).startswith(label_prefix)][0]
    w.setValue(value)


def test_undo_goes_back_one_value_at_a_time(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.select(src)
    h = np_.add_node("head")
    _set_spin(np_, "n", 2)
    np_.apply()
    _set_spin(np_, "n", 3)
    np_.apply()
    _set_spin(np_, "n", 4)          # 適用前の入力も1手として扱う
    np_.undo()
    assert win.state.graph.nodes[h].opts["n"] == 3
    np_.undo()
    assert win.state.graph.nodes[h].opts["n"] == 2
    assert np_.current == h          # 選んでいたノードのまま
    np_.redo()
    assert win.state.graph.nodes[h].opts["n"] == 3


def test_copy_paste_keeps_values_and_links(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.select(src)
    h = np_.add_node("head")
    _set_spin(np_, "n", 2)
    np_.apply()
    np_.scene.select(h)
    np_.copy_nodes()
    np_.paste_nodes()
    new = max(win.state.graph.nodes)
    assert new != h
    assert win.state.graph.nodes[new].opts["n"] == 2
    assert win.state.graph.nodes[new].inputs == [src]
    assert len(win.state.evaluate(new)[0]) == 2
    np_.scene.select(new)
    np_.duplicate()
    assert win.state.graph.nodes[max(win.state.graph.nodes)].opts["n"] == 2


def test_expression_bookmarks(win, csv):
    """自由記述の式をお気に入りに登録して、別のノードで呼び出せる。"""
    from csv_plotter.ui import bookmarks
    src = win.load(csv)
    np_ = win.node_page
    e = np_.add_node("eval")
    win.state.graph.connect(src, e, 0)
    np_._node_selected(e)
    bar = np_.bookmarks
    assert not bar.isHidden() and not bar.use_btn.isEnabled()
    np_._use_bookmark("z = x * y")            # 式を入れて計算（お気に入りから使うのと同じ）
    assert win.state.graph.nodes[e].opts["expr"] == "z = x * y"
    assert bar.add_current()
    assert bookmarks.load("eval")[0] == "z = x * y"
    # 別の eval ノードで呼び出す
    e2 = np_.add_node("eval")
    win.state.graph.connect(src, e2, 0)
    np_._node_selected(e2)
    assert bar.combo.currentData() == "z = x * y"
    bar.use_btn.click()
    df, err = win.state.evaluate(e2)
    assert err is None and df["z"].tolist() == [10, 40, 90, 80]
    # query は query の一覧だけ（eval の式は出ない）
    q = np_.add_node("query")
    win.state.graph.connect(src, q, 0)
    np_._node_selected(q)
    assert "z = x * y" not in [bar.combo.itemData(i) for i in range(bar.combo.count())]
    np_._use_bookmark("x > 2")
    assert bar.add_current() and bookmarks.load("query")[0] == "x > 2"
    df, err = win.state.evaluate(q)
    assert err is None and df["x"].tolist() == [3, 4]
    # 削除
    np_._node_selected(e2)
    bar.del_btn.click()
    assert "z = x * y" not in bookmarks.load("eval")
    # read_csv などでは表示しない
    np_._node_selected(src)
    assert bar.isHidden()


def test_node_name(win, csv, tmp_path):
    """ノードに名前を付けられ、グラフの選択欄・保存・コピペ・元に戻すに反映される。"""
    from csv_plotter.graph.model import Graph
    src = win.load(csv)
    np_ = win.node_page
    q = np_.add_node("query")
    win.state.graph.connect(src, q, 0)
    np_._node_selected(q)
    np_.name_edit.setText("  12月  だけ ")
    np_.name_edit.editingFinished.emit()
    n = win.state.graph.nodes[q]
    assert n.name == "12月 だけ" and n.key == "query"
    assert win.state.label(q).startswith(f"#{q} 12月 だけ [query]")
    assert "12月 だけ" in np_.scene.items_by_id[q].toolTip()
    assert "# 12月 だけ" in win.state.graph.script()
    np_.scene.views()[0].viewport().grab()          # 名前つきで描いてもエラーにならない
    # 保存して読み直しても残る
    p = tmp_path / "f.json"
    win.state.graph.save(str(p))
    assert Graph.load(str(p)).nodes[q].name == "12月 だけ"
    # コピペで名前も残る
    np_.scene.select(q)
    np_.copy_nodes()
    np_.paste_nodes()
    pasted = max(win.state.graph.nodes)
    assert win.state.graph.nodes[pasted].name == "12月 だけ"
    # 元に戻すと名前も1手ずつ戻る
    np_._node_selected(q)
    np_.name_edit.setText("別の名前")
    np_.name_edit.editingFinished.emit()
    np_.scene.select(q)
    np_.undo()
    assert win.state.graph.nodes[q].name == "12月 だけ"
    assert np_.name_edit.text() == "12月 だけ"


def test_export_csv_and_reread_with_format(win, tmp_path):
    """ノードの結果を CSV に書き出せる。データページで読み取り形式を変えて読み直せる。"""
    p = tmp_path / "semi.csv"
    p.write_text("# メモ\nA;B\n1,5;2\n3,5;4\n", encoding="utf-8")
    src = win.load(p)
    dp = win.data_page
    assert dp.source_id() == src
    assert "A;B" in dp.raw.toPlainText()
    # 区切り ; 小数点 , コメント # を設定して読み直す
    tree = dp.read_opts

    def set_text(prefix, value):
        it = [it for it in _items(tree) if it.text(0).startswith(prefix)][0]
        tree.itemWidget(it, 1).setText(value)
    set_text("sep", ";")
    set_text("decimal", ",")
    set_text("comment", "#")
    dp.reread()
    df, err = win.state.evaluate(src)
    assert err is None and list(df.columns) == ["A", "B"] and df["A"].tolist() == [1.5, 3.5]
    # 後ろのノードからでも元の read_csv の形式を変えられる
    np_ = win.node_page
    q = np_.add_node("query")
    win.state.graph.connect(src, q, 0)
    dp.combo.set_id(q)
    assert dp.source_id() == src
    # CSV に書き出す（行番号は書かない、Excel で開ける utf-8-sig）
    out = win.export_csv(src, str(tmp_path / "out"))
    assert out.endswith(".csv")
    back = pd.read_csv(out, encoding="utf-8-sig")
    assert back.columns.tolist() == ["A", "B"] and back["A"].tolist() == [1.5, 3.5]
    # 集計結果のように見出し（インデックス）がある表は、見出しも書く
    gb = np_.add_node("describe")
    win.state.graph.connect(src, gb, 0)
    out = win.export_csv(gb, str(tmp_path / "desc.csv"))
    assert pd.read_csv(out, encoding="utf-8-sig").iloc[:, 0].tolist()[:2] == ["count", "mean"]


def test_multi_graph_layers_from_different_nodes(win, csv, tmp_path):
    """複数グラフ: 別々のノードのデータを重ねて描け、流れの保存で設定も残る。"""
    from csv_plotter.graph.model import Graph
    src = win.load(csv)
    np_ = win.node_page
    q = np_.add_node("query")
    win.state.graph.connect(src, q, 0)
    win.state.graph.set_opts(q, {"expr": "x > 2"})
    win.state.graph.set_name(q, "後半")
    win.state.graph_changed.emit()
    mp = win.multi_page
    mp.kind.setCurrentIndex(mp.kind.findData("line"))
    win.state.select(src)
    mp.add_layer()
    win.state.select(q)
    mp.add_layer()                 # 前のレイヤーの列 (x, y) を引き継ぐ
    assert [lay.node for lay in mp.layers] == [src, q]
    assert mp.layers[1].x == "x" and mp.layers[1].y == "y"
    assert mp.label_of(mp.layers[1]) == "後半: y"
    mp.layers[1].right_axis = True
    mp.draw()
    ax = mp.figure.axes[0]
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert labels == ["read_csv #%d: y" % src, "後半: y (右軸)"]
    assert len(mp.figure.axes) == 2          # 右軸
    # 種類を変えても描ける
    for kind in ("scatter", "hist", "box"):
        mp.kind.setCurrentIndex(mp.kind.findData(kind))
        mp.draw()
        assert mp.figure.axes
    # 流れを保存して開き直すと、レイヤーも戻る
    p = tmp_path / "flow.json"
    mp.store()
    win.state.graph.save(str(p))
    g = Graph.load(str(p))
    assert [d["node"] for d in g.extra["multi"]["layers"]] == [src, q]
    win.state.set_graph(g)
    assert [lay.node for lay in mp.layers] == [src, q] and mp.kind_key() == "box"
    assert mp.table.rowCount() == 2


def test_options_tree_show_if(win):
    from csv_plotter import ops
    from csv_plotter.ops.strings import _label
    from csv_plotter.ui.options_tree import OptionsTree
    t = OptionsTree()
    t.build(ops.get("str").options, ["s"], [], {"method": _label("replace")})
    assert t.is_shown("repl") and not t.is_shown("width")
    t.build(ops.get("str").options, ["s"], [], {"method": _label("zfill")})
    assert t.is_shown("width") and not t.is_shown("repl")


def test_example_window_opens(win):
    from csv_plotter import ops
    np_ = win.node_page
    for cls in ops.all_operations():
        np_.show_example(cls.key)
        html = np_._example_dlg.browser.toPlainText()
        assert "変換後" in html, cls.key
    np_._example_dlg.close()


def test_csv_formula_guard_and_expression_switch(win, tmp_path):
    import pandas as pd
    from csv_plotter.ui.main_window import guard_formulas
    d = pd.DataFrame({"s": ["=1+1", "-1.5", "@x", "ok", None], "v": [-1, 2, 3, 4, 5]})
    g = guard_formulas(d)
    assert list(g["s"][:4]) == ["'=1+1", "-1.5", "'@x", "ok"] and list(g["v"]) == list(d["v"])
    from csv_plotter import ops
    from csv_plotter.settings import settings
    settings["allow_expression"] = False
    try:
        with pytest.raises(ValueError, match="設定"):
            ops.get("expression")().apply(d, {"expr": "df"})
    finally:
        settings["allow_expression"] = True
    out = ops.get("expression")().apply(d, {"expr": "df.assign(n=len(df), t=type(df).__name__)"})
    assert out["t"][0] == "DataFrame"


def test_graph_settings_remembered_per_node(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    np_.scene.select(src)
    h = np_.add_node("head")
    np_.apply()
    win.tabs.setCurrentWidget(win.graph_page)
    gp = win.graph_page
    gp.combo.set_id(src)
    gp._load_source()
    gp.kind.setCurrentIndex(gp.kind.findData("hist"))
    gp.rebuild_options(keep=True, override={"title": "元データ"})
    gp.draw()
    gp.combo.set_id(h)
    gp._load_source()
    gp.kind.setCurrentIndex(gp.kind.findData("scatter"))
    gp.rebuild_options(keep=True, override={"title": "先頭"})
    gp.combo.set_id(src)        # 前のノードに戻すと、そのときの設定に戻る
    gp._load_source()
    assert gp.kind.currentData() == "hist"
    assert gp.options.values()["title"] == "元データ"
    gp.combo.set_id(h)
    gp._load_source()
    assert gp.kind.currentData() == "scatter"
    assert gp.options.values()["title"] == "先頭"


def test_gui_reductions(win, csv):
    src = win.load(csv)
    np_ = win.node_page
    # よく使う操作が先頭にあり、ほかの分類は閉じている
    from csv_plotter.ui.node_page import FAVORITES_LABEL
    pal = np_.palette
    tops = [pal.topLevelItem(i) for i in range(pal.topLevelItemCount())]
    assert tops[1].text(0) == FAVORITES_LABEL and tops[1].isExpanded()
    assert not any(t.isExpanded() for t in tops[2:])
    # 右クリックメニューに CSV 書き出しが入っている
    np_.scene.select(src)
    m = np_._context_menu(np_.view.viewport().rect().center())
    texts = [a.text() for a in m.actions()]
    assert any("CSV に書き出す" in t for t in texts) and any("元に戻す" in t for t in texts)
    m.close()
    # グラフ: 日時の表示は日時の列を選んだときだけ、閉じたグループは作り直しても閉じたまま
    win.tabs.setCurrentWidget(win.graph_page)
    gp = win.graph_page
    gp.combo.set_id(src)
    gp._load_source()
    assert not gp.options.is_shown("date_format")      # csv フィクスチャに日時の列はない
    tops = {gp.options.topLevelItem(i).text(0): gp.options.topLevelItem(i)
            for i in range(gp.options.topLevelItemCount())}
    assert tops["基本"].isExpanded() and not tops["体裁"].isExpanded()
    tops["体裁"].setExpanded(True)
    gp.rebuild_options(keep=True)
    tops = {gp.options.topLevelItem(i).text(0): gp.options.topLevelItem(i)
            for i in range(gp.options.topLevelItemCount())}
    assert tops["体裁"].isExpanded()


def test_date_options_shown_for_datetime_column(win, tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("time,v\n2026-12-01 09:00,1\n2026-12-01 10:00,2\n", encoding="utf-8")
    src = win.load(str(p))
    np_ = win.node_page
    np_.scene.select(src)
    td = np_.add_node("to_datetime")
    np_.apply()
    gp = win.graph_page
    win.tabs.setCurrentWidget(gp)
    gp.kind.setCurrentIndex(gp.kind.findData("line"))
    gp.combo.set_id(td)
    gp._load_source()
    gp.rebuild_options(keep=True, override={"x": "v"})
    assert not gp.options.is_shown("date_format")
    gp.rebuild_options(keep=True, override={"x": "time"})
    assert gp.options.is_shown("date_format")


def test_node_hit_area_is_only_the_visible_box(win, csv):
    """右隣のノードや箱の右の空白をクリックしても、左のノードが選ばれないこと。"""
    from PySide6.QtCore import QPointF
    from csv_plotter.ui.node_editor import NodeItem
    src = win.load(csv)
    sc = win.node_page.scene
    sc.select(src)
    b = win.node_page.add_node("head")          # src の右隣に置かれる
    win.state.graph.nodes[src].name = "とても長い名前のノード"
    sc.items_by_id[src].refresh()
    a_item, b_item = sc.items_by_id[src], sc.items_by_id[b]
    a_item.setZValue(5)                          # 左のノードが上に重なっていても
    inside_b = b_item.mapToScene(QPointF(30, 40))
    hits = [i for i in sc.items(inside_b) if isinstance(i, NodeItem)]
    assert hits == [b_item]
    blank = a_item.mapToScene(QPointF(a_item.w + 20, 40))   # 箱の右の空白
    assert not [i for i in sc.items(blank) if isinstance(i, NodeItem)
                and i.nid == src and i.contains(i.mapFromScene(blank))]
    assert a_item.contains(QPointF(10, -5))       # 上の名前の文字はクリックできる


def test_autosave_and_restore(win, csv, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from csv_plotter.ui.main_window import MainWindow
    src = win.load(csv)
    win.node_page.scene.select(src)
    h = win.node_page.add_node("head")
    win.state.graph.nodes[h].name = "先頭だけ"
    assert win.autosave() is True
    assert win.autosave() is False            # 変わっていなければ書かない
    assert win.autosave_path().exists()
    w2 = MainWindow()
    w2.ask_before_close = False
    # 「続きから読み込む」を押したことにする
    monkeypatch.setattr(QMessageBox, "exec", lambda self: setattr(
        self, "_clicked", self.buttons()[0]))
    monkeypatch.setattr(QMessageBox, "clickedButton",
                        lambda self: next(b for b in self.buttons() if b.text() == "続きから読み込む"))
    assert w2.offer_restore() is True
    assert [n.name for n in w2.state.graph.nodes.values()] == ["", "先頭だけ"]
    # 「最初から」
    w3 = MainWindow()
    w3.ask_before_close = False
    monkeypatch.setattr(QMessageBox, "clickedButton",
                        lambda self: next(b for b in self.buttons() if b.text() == "最初から"))
    assert w3.offer_restore() is False and not w3.state.graph.nodes
    w2.close(); w3.close()


def test_auto_switch_shows_popup(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    p = tmp_path / "t.csv"
    rows = "\n".join(f"2026-12-01 09:{i // 60:02d}:{i % 60:02d},{i},{i * 2}" for i in range(300))
    p.write_text("time,a,b\n" + rows + "\n", encoding="utf-8")
    src = win.load(str(p))
    np_ = win.node_page
    np_.scene.select(src)
    td = np_.add_node("to_datetime")
    np_.apply()
    shown = []
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda _p, title, text, *a, **k: shown.append((title, text))))
    gp = win.graph_page
    win.tabs.setCurrentWidget(gp)
    gp.kind.setCurrentIndex(gp.kind.findData("scatter"))
    gp.combo.set_id(td)
    gp._load_source()
    gp.rebuild_options(keep=True, override={"x": "a", "y": "b", "hue": "time"})
    gp.draw()
    assert shown and "カラーマップ" in shown[0][1]
