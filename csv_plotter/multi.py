"""複数グラフ: 別々のノードのデータを、同じ軸に重ねて描く（GUI 非依存）。

1つのレイヤー = 1本の系列（どのノードの・どの列を・どんな見た目で）。
グラフの種類はタブ全体で1つ。軸・タイトル・凡例もタブ全体で1つ。
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from csv_plotter.options import Option
from csv_plotter.plots.base import (AXIS_OPTIONS, LOOK_OPTIONS, SAVE_OPTIONS, PlotType,
                                    apply_fonts)

KINDS = {"scatter": "散布図", "line": "トレンド (折れ線)", "hist": "ヒストグラム",
         "box": "箱ひげ図"}
#: X 軸を使う種類（ヒストグラム・箱ひげは「値の列」だけ）
USES_X = {"scatter", "line"}
MARKERS = {"なし": "", "●": "o", "■": "s", "▲": "^", "◆": "D", "×": "x", "＋": "+"}
LINESTYLES = {"実線": "-", "破線": "--", "点線": ":", "一点鎖線": "-.", "なし (点だけ)": "none"}


@dataclass
class Layer:
    node: int | None = None
    label: str = ""                 # 凡例の名前（空=ノードの名前や列名）
    x: str | None = None
    y: str | None = None
    visible: bool = True
    color: str = ""                 # "#1f77b4" など。空=配色から自動
    marker: str = "●"
    linestyle: str = "実線"
    width: float = 1.5              # 線の太さ（折れ線）/ 点の大きさの目安（散布図は ×15）
    alpha: float = 0.8
    right_axis: bool = False        # 右側の Y 軸に描く（散布図・トレンド）
    cmap_col: str | None = None     # 散布図: この列（時刻・数値）で点の色を連続的に変える

    def to_dict(self) -> dict:
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d: dict) -> "Layer":
        known = {k: v for k, v in (d or {}).items() if k in cls.__dataclass_fields__}
        return cls(**known)


def common_options(kind: str) -> list[Option]:
    """タブ全体の設定（軸・体裁・保存）。"""
    opts: list[Option] = [
        Option("max_points", "1つのレイヤーで描く最大点数 (0=全点)", "int", default=50_000,
               minimum=0, maximum=10**8, step=10_000, group="速さ"),
    ]
    if kind == "hist":
        opts += [Option("bins", "bins (棒の数)", "int", default=30, minimum=2, maximum=1000),
                 Option("stat", "stat (count=件数 / percent=割合% / density=密度)", "choice",
                        default="count", choices=["count", "percent", "density"])]
    if kind == "scatter":
        from csv_plotter.plots import colormap
        opts += [o for o in colormap.OPTIONS if o.key != "cmap_col"]   # 列はレイヤーごと
    if kind in USES_X:
        opts += [Option("y2label", "右のY軸ラベル", "text", default="", group="軸"),
                 Option("y2min", "右のY最小 (空=自動)", "text", default="", group="軸"),
                 Option("y2max", "右のY最大 (空=自動)", "text", default="", group="軸")]
    opts += [o for o in LOOK_OPTIONS if o.key != "palette"]
    opts.append(Option("palette", "配色 (色が空のレイヤー)", "choice", default="deep",
                       choices=next(o.choices for o in LOOK_OPTIONS if o.key == "palette"),
                       group="体裁"))
    from dataclasses import replace
    # 複数グラフでは列はレイヤーごとに選ぶので、日時の表示は常に出しておく
    opts += [replace(o, show_if=()) if o.show_if == ("@datetime", ()) else o
             for o in AXIS_OPTIONS] + list(SAVE_OPTIONS)
    if kind not in USES_X:
        opts = [o for o in opts if o.key not in ("logx", "xmin", "xmax")]
    if kind == "box":
        opts.append(Option("box_width", "箱の幅 (1.0=隣の箱とくっつく)", "float", default=0.8,
                           minimum=0.1, maximum=1.0, step=0.05, group="体裁"))
    if kind == "box":   # 箱ひげの X はレイヤー名なので目盛りの指定はない
        opts = [o for o in opts if o.key not in ("xticks", "xstep", "xminor")]
    return [replace(o) for o in opts]


@dataclass
class Prepared:
    layer: Layer
    label: str
    df: pd.DataFrame
    color: str = ""
    notes: list[str] = field(default_factory=list)


def _axis_kind(s: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(s):
        return "日時"
    if pd.api.types.is_numeric_dtype(s):
        return "数値"
    return "文字"


def prepare(kind: str, items: list[tuple[Layer, str, pd.DataFrame]],
            opts: dict[str, Any]) -> list[Prepared]:
    """レイヤーごとに列を確かめ、日時に直し、間引く。"""
    import seaborn as sns
    out: list[Prepared] = []
    n_max = int(opts.get("max_points", 0) or 0)
    visible = [(lay, lab, df) for lay, lab, df in items if lay.visible]
    if not visible:
        raise ValueError("表示するレイヤーがありません（「+ レイヤー」で追加し、✔ を付けてください）")
    pal = sns.color_palette(opts.get("palette") or "deep", max(len(visible), 1))
    for i, (lay, label, df) in enumerate(visible):
        name = f"レイヤー「{label}」"
        if df is None:
            raise ValueError(f"{name}: データがありません（ノードを選んでください）")
        need = ["y"] + (["x"] if kind in USES_X else [])
        for k in need:
            c = getattr(lay, k)
            if not c:
                raise ValueError(f"{name}: {'X' if k == 'x' else 'Y' if kind in USES_X else '値'}"
                                 "の列を選んでください")
            if c not in df.columns:
                raise ValueError(f"{name}: 列「{c}」がそのノードの結果にありません")
        cmc = lay.cmap_col if kind == "scatter" else None
        if cmc and cmc not in df.columns:
            raise ValueError(f"{name}: 色の列「{cmc}」がそのノードの結果にありません")
        cols = list(dict.fromkeys([c for c in (lay.x if kind in USES_X else None, lay.y, cmc)
                                   if c]))
        sub = df[cols]
        helper = PlotType()
        if kind in USES_X:
            sub = helper.text_axis(sub, lay.x, f"{name}の X 軸")
            sub = helper.text_axis(sub, lay.y, f"{name}の Y 軸")
            if cmc:
                sub = helper.text_axis(sub, cmc, f"{name}の色の列")
        if not pd.api.types.is_numeric_dtype(sub[lay.y]) and not (
                kind in USES_X and pd.api.types.is_datetime64_any_dtype(sub[lay.y])):
            raise ValueError(f"{name}: 「{lay.y}」は数値の列ではありません")
        sub = sub.dropna()
        if kind == "line":
            sub = sub.sort_values(lay.x)
        if n_max and len(sub) > n_max:
            if kind == "line":
                sub = sub.iloc[::-(-len(sub) // n_max)]
            else:
                sub = sub.sample(n=n_max, random_state=0).sort_index()
            helper.notes.append(f"{name}: {len(df):,} 行のうち {len(sub):,} 点を描きました（最大点数）")
        color = lay.color or "#%02x%02x%02x" % tuple(int(255 * v) for v in pal[i % len(pal)])
        out.append(Prepared(lay, label, sub, color, helper.notes))
    if kind in USES_X:
        kinds = {p.label: _axis_kind(p.df[p.layer.x]) for p in out}
        if len(set(kinds.values())) > 1:
            detail = "、".join(f"{k}: {v}" for k, v in kinds.items())
            raise ValueError("X 軸の型がレイヤーでそろっていないので重ねられません"
                             f"（{detail}）。to_datetime / to_numeric で型をそろえてください")
    return out


def render_layers(kind: str, items: list[tuple[Layer, str, pd.DataFrame]],
                  opts: dict[str, Any], figure: Figure | None = None) -> Figure:
    if kind not in KINDS:
        raise ValueError(f"複数グラフでは {kind} は使えません")
    layers = prepare(kind, items, opts)
    fig = figure if figure is not None else Figure(figsize=(7, 5))
    fig.clear()
    ax = fig.add_subplot(111)
    ax2 = None
    notes = [n for p in layers for n in p.notes]
    if kind in USES_X:
        if any(p.layer.right_axis for p in layers):
            ax2 = ax.twinx()
        from csv_plotter.plots import colormap
        cm_layers = [p for p in layers if kind == "scatter" and p.layer.cmap_col]
        limits = None
        bar_done = False
        if cm_layers:   # 色の範囲は全レイヤーでそろえる（同じ色 = 同じ時刻）
            vals = [colormap.values(p.df[p.layer.cmap_col].dropna()) for p in cm_layers]
            if len({d for _v, d in vals}) > 1:
                raise ValueError("色の列が、時刻のレイヤーと数値のレイヤーで混ざっています。"
                                 "どちらかにそろえてください")
            allv = np.concatenate([v for v, _d in vals if len(v)] or [np.array([0.0])])
            limits = (float(np.nanmin(allv)), float(np.nanmax(allv)))
        for p in layers:
            target = ax2 if p.layer.right_axis else ax
            m = MARKERS.get(p.layer.marker, p.layer.marker if p.layer.marker in "osD^x+" else "o")
            lab = p.label + (" (右軸)" if p.layer.right_axis else "")
            if kind == "scatter" and p.layer.cmap_col:
                colormap.draw(target, p.df, p.layer.x, p.layer.y, p.layer.cmap_col, opts,
                              size=max(p.layer.width, 0.1) * 15, alpha=p.layer.alpha,
                              marker=m or "o", label=lab, limits=limits,
                              colorbar=bool(opts.get("colorbar", True)) and not bar_done)
                bar_done = True
            elif kind == "scatter":
                target.scatter(p.df[p.layer.x], p.df[p.layer.y], s=max(p.layer.width, 0.1) * 15,
                               color=p.color, alpha=p.layer.alpha, marker=m or "o", label=lab,
                               rasterized=len(p.df) > 5000, edgecolors="none")
            else:
                ls = LINESTYLES.get(p.layer.linestyle, "-")
                if ls == "none" and not m:   # 線も点もなしでは何も見えないので点を打つ
                    m = "o"
                target.plot(p.df[p.layer.x], p.df[p.layer.y], color=p.color,
                            linewidth=p.layer.width, alpha=p.layer.alpha, marker=m or None,
                            markersize=4, linestyle=LINESTYLES.get(p.layer.linestyle, "-"),
                            label=lab)
        xs = {p.layer.x for p in layers}
        ys = {p.layer.y for p in layers if not p.layer.right_axis}
        ax.set_xlabel(xs.pop() if len(xs) == 1 else "")
        ax.set_ylabel(ys.pop() if len(ys) == 1 else "")
        dates = [p.df[p.layer.x] for p in layers
                 if pd.api.types.is_datetime64_any_dtype(p.df[p.layer.x])]
        if dates:
            from csv_plotter.plots.base import set_date_format
            set_date_format(ax, "x", pd.concat(dates, ignore_index=True), opts)
    elif kind == "hist":
        allv = np.concatenate([p.df[p.layer.y].to_numpy(dtype=float) for p in layers])
        if not len(allv):
            raise ValueError("値がありません")
        bins = np.histogram_bin_edges(allv, bins=int(opts.get("bins", 30) or 30))
        stat = opts.get("stat", "count")
        for p in layers:
            v = p.df[p.layer.y].to_numpy(dtype=float)
            w = None
            if stat == "percent" and len(v):
                w = np.full(len(v), 100.0 / len(v))
            ax.hist(v, bins=bins, weights=w, density=(stat == "density"), color=p.color,
                    alpha=min(p.layer.alpha, 0.6), label=p.label, edgecolor="white",
                    linewidth=0.5)
        ys = {p.layer.y for p in layers}
        ax.set_xlabel(ys.pop() if len(ys) == 1 else "値")
        ax.set_ylabel({"count": "件数", "percent": "割合 (%)", "density": "密度"}[stat])
    else:  # box
        data = [p.df[p.layer.y].to_numpy(dtype=float) for p in layers]
        bp = ax.boxplot(data, patch_artist=True, widths=float(opts.get("box_width", 0.8) or 0.8),
                        tick_labels=[p.label for p in layers])
        for patch, p in zip(bp["boxes"], layers):
            patch.set_facecolor(p.color)
            patch.set_alpha(p.layer.alpha)
        for med in bp["medians"]:
            med.set_color("black")
        ys = {p.layer.y for p in layers}
        ax.set_ylabel(ys.pop() if len(ys) == 1 else "値")
    # 凡例は左右の軸をまとめて1つに
    if kind != "box" and opts.get("legend", True):
        h, lab = ax.get_legend_handles_labels()
        if ax2 is not None:
            h2, l2 = ax2.get_legend_handles_labels()
            h, lab = h + h2, lab + l2
        if h:
            loc = opts.get("legend_loc", "best")
            if loc == "outside":
                ax.legend(h, lab, loc="upper left", bbox_to_anchor=(1.02 if ax2 is None else 1.12, 1),
                          frameon=False)
            else:
                ax.legend(h, lab, loc=loc)
    o = dict(opts)
    o["legend"] = True        # 凡例は上で作り済み（finish_axes に消させない）
    PlotType.finish_axes(ax, o)
    if ax2 is not None:
        from csv_plotter.plots.base import _num
        if opts.get("y2label"):
            ax2.set_ylabel(opts["y2label"])
        else:
            ys2 = {p.layer.y for p in layers if p.layer.right_axis}
            ax2.set_ylabel(ys2.pop() if len(ys2) == 1 else "")
        y0, y1 = _num(opts.get("y2min", ""), "右のY最小"), _num(opts.get("y2max", ""), "右のY最大")
        if y0 is not None or y1 is not None:
            ax2.set_ylim(bottom=y0, top=y1)
        ax2.grid(False)
    apply_fonts(fig, opts)
    try:
        fig.tight_layout()
    except Exception:  # noqa: BLE001
        pass
    fig._notes = notes
    return fig


def estimate_points(kind: str, items, opts) -> int:
    n_max = int(opts.get("max_points", 0) or 0)
    total = 0
    for lay, _lab, df in items:
        if lay.visible and df is not None:
            total += min(len(df), n_max) if n_max else len(df)
    return total
