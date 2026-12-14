import numpy as np
import pandas as pd
import pytest

from csv_plotter.graph.model import READ_CSV, Graph, GraphError


@pytest.fixture
def csv(tmp_path):
    p = tmp_path / "d.csv"
    pd.DataFrame({"a": [1, 2, 3, 4], "b": [10.0, np.nan, 30, 40],
                  "g": [1, 1, 2, 2]}).to_csv(p, index=False)
    return str(p)


def test_chain_and_cache(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    q = g.add("query", {"expr": "a >= 2"})
    d = g.add("dropna")
    g.connect(s.id, q.id)
    g.connect(q.id, d.id)
    out = g.evaluate(d.id)
    assert out["a"].tolist() == [3, 4]
    assert g.cached(q.id) is not None
    g.set_opts(q.id, {"expr": "a >= 1"})
    assert g.cached(d.id) is None and g.cached(s.id) is not None
    assert g.evaluate(d.id)["a"].tolist() == [1, 3, 4]


def test_disabled_node_passes_through(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    h = g.add("head", {"n": 1})
    g.connect(s.id, h.id)
    g.set_enabled(h.id, False)
    assert len(g.evaluate(h.id)) == 4


def test_merge_two_inputs(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    agg = g.add("groupby", {"by": ["g"], "columns": ["a"], "agg": "sum", "as_index": False})
    m = g.add("merge", {"on": "g", "how": "left", "suffixes": "_x, _sum"})
    g.connect(s.id, agg.id)
    g.connect(s.id, m.id, 0)
    g.connect(agg.id, m.id, 1)
    out = g.evaluate(m.id)
    assert out["a_sum"].tolist() == [3, 3, 7, 7]


def test_cycle_and_errors(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    a = g.add("head")
    b = g.add("tail")
    g.connect(s.id, a.id)
    g.connect(a.id, b.id)
    with pytest.raises(GraphError):
        g.connect(b.id, a.id)
    q = g.add("query", {"expr": "nope >"})
    g.connect(s.id, q.id)
    with pytest.raises(GraphError):
        g.evaluate(q.id)
    assert g.error(q.id)
    with pytest.raises(GraphError, match="入力"):
        g.evaluate(g.add("head").id)


def test_script_runs_and_matches(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    q = g.add("query", {"expr": "a > 1"})
    r = g.add("rolling", {"columns": ["b"], "window": 2, "func": "mean", "suffix": "_r",
                          "center": False, "min_periods": 1})
    g.connect(s.id, q.id)
    g.connect(q.id, r.id)
    ns = {}
    exec(g.script(r.id), ns)
    pd.testing.assert_frame_equal(ns[f"df{r.id}"], g.evaluate(r.id))


def test_save_load_roundtrip(csv, tmp_path):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv}, pos=(10, 20))
    h = g.add("head", {"n": 2})
    g.connect(s.id, h.id)
    p = tmp_path / "flow.json"
    g.save(str(p))
    g2 = Graph.load(str(p))
    assert g2.nodes[h.id].inputs == [s.id] and g2.nodes[s.id].pos == (10, 20)
    assert len(g2.evaluate(h.id)) == 2
    assert g2.add("head").id > h.id


def test_csv_reloaded_when_file_changes(csv):
    g = Graph()
    s = g.add(READ_CSV, {"filepath_or_buffer": csv})
    assert len(g.evaluate(s.id)) == 4
    import os
    import time
    pd.DataFrame({"a": [1]}).to_csv(csv, index=False)
    os.utime(csv, (time.time() + 5, time.time() + 5))
    assert len(g.evaluate(s.id)) == 1
