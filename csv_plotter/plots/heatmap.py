"""ヒートマップ（seaborn heatmap）。相関行列、または2つの列で集計した表を色で表す。"""
from __future__ import annotations

import numpy as np
import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType, preferred_numeric

MODES = ["相関行列 (corr)", "2つの列で集計 (pivot_table)", "値をそのまま (行×列)"]
AGGS = {"平均 (mean)": "mean", "中央値 (median)": "median", "合計 (sum)": "sum",
        "件数 (count)": "count", "最大 (max)": "max", "最小 (min)": "min",
        "標準偏差 (std)": "std"}
CMAPS = ["coolwarm", "RdBu_r", "vlag", "viridis", "magma", "rocket", "mako", "YlGnBu", "Blues",
         "Reds", "Greys"]
MAX_CELLS = 200


@register
class HeatmapPlot(PlotType):
    key = "heatmap"
    label = "ヒートマップ (heatmap)"
    order = 45
    options = (
        Option("mode", "何を描くか", "choice", default="相関行列 (corr)", choices=MODES),
        Option("cols", "列 (相関行列・値をそのまま)", "columns", numeric_only=True,
               help="未選択なら数値の列を全部（最大30列）"),
        Option("method", "相関の種類 (method)", "choice", default="pearson",
               choices=["pearson", "spearman", "kendall"]),
        Option("index", "縦に並べる列 (index)", "column", optional=True, group="2つの列で集計",
               help="例: 温度の条件"),
        Option("columns", "横に並べる列 (columns)", "column", optional=True, group="2つの列で集計",
               help="例: 圧力の条件"),
        Option("values", "値の列 (values)", "column", optional=True, numeric_only=True,
               group="2つの列で集計"),
        Option("aggfunc", "集計 (aggfunc)", "choice", default="平均 (mean)", choices=list(AGGS),
               group="2つの列で集計"),
        Option("annot", "マスに数値を書く (annot)", "bool", default=True, group="体裁"),
        Option("fmt", "数値の書式 (fmt)", "text", default=".2f", group="体裁",
               help="例: .2f → 0.12、.0f → 12、.1% → 12.3%"),
        Option("cmap", "色 (cmap)", "choice", default="coolwarm", choices=CMAPS, group="体裁"),
        Option("vmin", "色の最小 (空=自動。相関は -1)", "text", default="", group="体裁"),
        Option("vmax", "色の最大 (空=自動。相関は 1)", "text", default="", group="体裁"),
        Option("center", "色の中心 (空=なし。相関は 0)", "text", default="", group="体裁"),
        Option("triangle", "下三角だけ (相関行列)", "bool", default=False, group="体裁"),
        Option("square", "マスを正方形に (square)", "bool", default=False, group="体裁"),
        Option("linewidths", "マスの間の線の太さ", "float", default=0.5, minimum=0, maximum=5,
               step=0.5, group="体裁"),
    )

    def draw(self, df, opts, ax):
        from csv_plotter.plots.base import _num
        mode = opts.get("mode", MODES[0])
        corr = mode == MODES[0]
        if mode == MODES[1]:
            idx, col, val = opts.get("index"), opts.get("columns"), opts.get("values")
            if not idx or not col:
                raise ValueError("『縦に並べる列』と『横に並べる列』を選んでください")
            agg = AGGS.get(opts.get("aggfunc", "平均 (mean)"), "mean")
            if not val and agg != "count":
                raise ValueError("『値の列』を選んでください（件数なら不要です）")
            self.group_count_check(df, idx, "縦に並べる列", MAX_CELLS)
            self.group_count_check(df, col, "横に並べる列", MAX_CELLS)
            if agg == "count" and not val:
                table = df.groupby([idx, col], observed=True).size().unstack(col)
            else:
                table = df.pivot_table(index=idx, columns=col, values=val, aggfunc=agg,
                                       observed=True)
            title = f"{val or '件数'} ({agg})"
        else:
            cols = list(opts.get("cols") or []) or preferred_numeric(df)[:30]
            if not cols:
                raise ValueError("数値の列がありません")
            if corr:
                if len(cols) < 2:
                    cols = preferred_numeric(df)[:30]
                    if len(cols) < 2:
                        raise ValueError("相関行列には数値の列が2つ以上必要です")
                    self.notes.append("列が1つだけだったので、数値の列を全部使いました")
                table = df[cols].corr(method=opts.get("method", "pearson"), numeric_only=True)
            else:
                if len(df) > MAX_CELLS:
                    raise ValueError(f"行が {len(df):,} 行あります。値をそのまま描くのは "
                                     f"{MAX_CELLS} 行までです（head や query で絞ってください）")
                table = df[cols]
            title = ""
        if table.size == 0:
            raise ValueError("描く値がありません")
        vmin = _num(opts.get("vmin", ""), "色の最小")
        vmax = _num(opts.get("vmax", ""), "色の最大")
        center = _num(opts.get("center", ""), "色の中心")
        if corr:
            vmin = -1.0 if vmin is None else vmin
            vmax = 1.0 if vmax is None else vmax
            center = 0.0 if center is None else center
        mask = None
        if corr and opts.get("triangle"):
            mask = np.triu(np.ones(table.shape, dtype=bool), k=1)
        annot = bool(opts.get("annot", True)) and table.size <= 900
        fmt = opts.get("fmt") or ".2f"
        try:
            format(1.0, fmt)
        except ValueError:
            raise ValueError(f"数値の書式「{fmt}」が読めません（例: .2f）") from None
        sns.heatmap(table, ax=ax, annot=annot, fmt=fmt, cmap=opts.get("cmap", "coolwarm"),
                    vmin=vmin, vmax=vmax, center=center, mask=mask,
                    square=bool(opts.get("square")),
                    linewidths=float(opts.get("linewidths", 0.5) or 0),
                    cbar_kws={"label": "相関係数" if corr else title})
        if opts.get("annot", True) and not annot:
            self.notes.append("マスが多いので数値は書いていません")
        ax.set_xlabel(opts.get("columns") or "" if mode == MODES[1] else "")
        ax.set_ylabel(opts.get("index") or "" if mode == MODES[1] else "")
        opts = {**opts, "grid": False}
        self.finish_axes(ax, opts)
