"""トレンド（折れ線）グラフ。"""
from __future__ import annotations

import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import MAX_GROUPS, PlotType

INDEX = "(行番号)"


@register
class LinePlot(PlotType):
    key = "line"
    label = "トレンド (折れ線)"
    downsample = "stride"
    order = 20
    options = (
        Option("x", "X軸 (なし=行番号。日時の列も可)", "column", optional=True, numeric_only=True,
               datetime_ok=True),
        Option("ys", "Y軸の列 (複数選ぶと重ねて表示)", "columns", default="first", numeric_only=True),
        Option("hue", "色で分ける列", "column", optional=True, group="重ね描き (条件)",
               help="Y を複数選んだ場合は線の形 (実線/破線) で分けます"),
        Option("estimator", "同じXが複数あるとき", "choice", default="そのまま結ぶ",
               choices=["そのまま結ぶ", "平均", "中央値"]),
        Option("errorbar", "ばらつきの帯", "choice", default="なし",
               choices=["なし", "標準偏差 (sd)", "95%信頼区間 (ci)"]),
        Option("ys2", "右のY軸 (2本目) の列", "columns", numeric_only=True, optional=True, group="Y軸を増やす",
               help="単位の違う列（例: 液面 mm と 温度 ℃）を、右側の別の目盛りで重ねて描きます"),
        Option("y2label", "右のY軸 (2本目) の名前 (空=列名)", "text", default="", group="Y軸を増やす"),
        Option("y2min", "右のY軸 (2本目) 最小 (空=自動)", "text", default="", group="Y軸を増やす"),
        Option("y2max", "右のY軸 (2本目) 最大 (空=自動)", "text", default="", group="Y軸を増やす"),
        Option("ys3", "右のY軸 (3本目) の列", "columns", numeric_only=True, optional=True, group="Y軸を増やす",
               help="さらに外側に3本目の目盛りを付けます"),
        Option("y3label", "右のY軸 (3本目) の名前 (空=列名)", "text", default="", group="Y軸を増やす"),
        Option("y3min", "右のY軸 (3本目) 最小 (空=自動)", "text", default="", group="Y軸を増やす"),
        Option("y3max", "右のY軸 (3本目) 最大 (空=自動)", "text", default="", group="Y軸を増やす"),
        Option("style", "描き方", "choice", default="線", choices=["線", "点だけ", "線と点"],
               group="体裁", help="点だけ: 線でつながず、データの位置に点を打ちます"),
        Option("markersize", "点の大きさ", "float", default=4.0, minimum=0.5, maximum=30,
               step=0.5, group="体裁"),
        Option("linewidth", "線の太さ", "float", default=1.5, minimum=0.2,
               maximum=10, step=0.5, group="体裁"),
    )

    def draw(self, df, opts, ax):
        ys = opts.get("ys") or []
        if not ys:
            raise ValueError("Y軸の列を1つ以上チェックしてください")
        x, hue = opts.get("x"), opts.get("hue")
        df = self.text_axis(df, x, "X軸")
        df = self.as_category(df, hue).reset_index(names=INDEX)
        pal = self.hue_palette(opts, hue, df)
        if x is None:
            x = INDEX
        est = {"そのまま結ぶ": None, "平均": "mean", "中央値": "median"}[
            opts.get("estimator", "そのまま結ぶ")]
        err = {"なし": None, "標準偏差 (sd)": "sd", "95%信頼区間 (ci)": ("ci", 95)}[
            opts.get("errorbar", "なし")]
        if est is None:
            err = None
        style = opts.get("style") or ("線と点" if opts.get("markers") else "線")
        points_only = style == "点だけ"
        kw = dict(estimator=est, errorbar=err, marker="o" if style != "線" else None,
                  markersize=float(opts.get("markersize", 4.0) or 4.0),
                  linewidth=0 if points_only else opts.get("linewidth", 1.5), ax=ax, sort=True)
        if points_only:
            kw["markeredgewidth"] = 0
        if est is None and x != INDEX and not points_only:
            self._check_zigzag(df, x, hue)
        extra = [list(opts.get("ys2") or []), list(opts.get("ys3") or [])]
        if any(extra):
            if hue:
                raise ValueError("右のY軸を使うときは『色で分ける列』は使えません"
                                 "（列ごとに色を分けて描きます）")
            self._draw_multi_axes(df, x, ys, extra, opts, ax, kw)
            if x == INDEX:
                ax.set_xlabel("行番号")
            self.date_axis(ax, df, x)
            self.finish_axes(ax, opts)
            return
        if len(ys) == 1:
            sns.lineplot(data=df, x=x, y=ys[0], hue=hue, palette=pal, **kw)
        else:
            long = self.melt(df, ys, [x, hue])
            if hue:
                sns.lineplot(data=long, x=x, y="値", hue=hue, style="系列", palette=pal, **kw)
            else:
                sns.lineplot(data=long, x=x, y="値", hue="系列",
                             palette=sns.color_palette(opts.get("palette"), len(ys)), **kw)
            ax.set_ylabel("、".join(ys) if len(ys) <= 3 else "")
        if x == INDEX:
            ax.set_xlabel("行番号")
        self.date_axis(ax, df, x)
        self.finish_axes(ax, opts)

    def _draw_multi_axes(self, df, x, ys, extra, opts, ax, kw):
        """左の Y 軸 + 右に2本目・3本目の Y 軸（twinx）。凡例は1つにまとめる。"""
        from csv_plotter.plots.base import _num
        groups = [g for g in [ys] + extra if g]
        n = sum(len(g) for g in groups)
        colors = iter(sns.color_palette(opts.get("palette"), n))
        axes = [ax]
        handles, labels = [], []
        kw = {k: v for k, v in kw.items() if k != "ax"}
        for i, cols in enumerate([ys] + extra):
            if not cols:
                continue
            if i == 0:
                a = ax
            else:
                a = ax.twinx()
                a.grid(False)
                if len(axes) >= 2:   # 3本目は少し外側にずらす
                    a.spines["right"].set_position(("axes", 1.0 + 0.2 * (len(axes) - 1)))
                axes.append(a)
            first_color = None
            for c in cols:
                color = next(colors)
                first_color = first_color or color
                sns.lineplot(data=df, x=x, y=c, color=color, ax=a, label=c, legend=False, **kw)
                handles.append(a.get_lines()[-1])
                labels.append(c)
            name = opts.get(f"y{i + 1}label") if i else opts.get("ylabel")
            a.set_ylabel(name or "、".join(cols))
            if len(cols) == 1:   # 列が1つなら、目盛りの色を線の色にそろえる
                a.yaxis.label.set_color(first_color)
                a.tick_params(axis="y", colors=first_color)
            if i:
                lo = _num(opts.get(f"y{i + 1}min", ""), f"右のY軸 ({i + 1}本目) 最小")
                hi = _num(opts.get(f"y{i + 1}max", ""), f"右のY軸 ({i + 1}本目) 最大")
                if lo is not None or hi is not None:
                    a.set_ylim(bottom=lo, top=hi)
        ax.legend(handles, labels)

    def _check_zigzag(self, df, x, hue):
        """同じ X に複数の行（実験1〜3回目など）があると、線が往復してギザギザになる。"""
        keys = [x] + ([hue] if hue else [])
        if not df.duplicated(keys).any():
            return
        hint = ""
        for c in df.columns:
            if c in keys or c == INDEX or df[c].nunique() > MAX_GROUPS or df[c].nunique() < 2:
                continue
            if not df.duplicated(keys + [c]).any():
                hint = f"「{c}」で色分けすると、1本ずつの線になります。"
                break
        self.notes.append("同じ X に複数の値があるので、線が往復しています。" + hint +
                          "または『同じXが複数あるとき』を平均にしてください")
