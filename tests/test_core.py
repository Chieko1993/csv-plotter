import numpy as np
import pandas as pd
import pytest

from csv_plotter import plots
from csv_plotter.data import load_csv, numeric_columns
from csv_plotter.options import defaults
from csv_plotter.render import render, save_figure


@pytest.fixture
def df():
    rng = np.random.default_rng(0)
    return pd.DataFrame({"温度": rng.normal(size=40), "圧力": rng.normal(size=40),
                         "条件": rng.integers(0, 3, size=40)})


def test_registry_has_plots():
    keys = {c.key for c in plots.all_plot_types()}
    assert {"scatter", "pairplot"} <= keys


def test_load_csv_cp932(tmp_path):
    p = tmp_path / "sjis.csv"
    p.write_bytes("温度,圧力\n1,2\n3,4\n".encode("cp932"))
    d = load_csv(p)
    assert list(d.columns) == ["温度", "圧力"]
    assert numeric_columns(d) == ["温度", "圧力"]


@pytest.mark.parametrize("cls", plots.all_plot_types(), ids=lambda c: c.key)
def test_every_plot_renders_and_saves(cls, df, tmp_path):
    opts = defaults(cls.all_options())
    opts.update({"x": "温度", "y": "圧力", "hue": "条件"})
    fig = render(cls, df, opts)
    for ext in ("png", "pdf"):
        out = save_figure(fig, tmp_path / f"{cls.key}.{ext}")
        assert out.stat().st_size > 0


def test_save_rejects_other_formats(df, tmp_path):
    fig = render(plots.get("scatter"), df, {"x": "温度", "y": "圧力"})
    with pytest.raises(ValueError):
        save_figure(fig, tmp_path / "x.jpg")
