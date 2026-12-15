"""ノードごとの使用例（どんな時に使うか・設定例・変換前 → 変換後）。

変換後の表は、変換前のデータにその設定で実際にノードを使って作る（説明と動作がずれない）。
例のデータは架空の測定データ。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

# 共通の小さな例データ（架空）
M = pd.DataFrame({"時刻": ["09:00", "09:01", "09:02", "09:03", "09:04"],
                  "条件": ["A", "B", "A", "B", "A"],
                  "温度": [20.5, 21.0, np.nan, 22.4, 23.1],
                  "圧力": [101.2, 101.5, 101.1, 101.8, 102.0]})
T = M.assign(時刻=pd.to_datetime("2026-12-01 " + M["時刻"]))
S = pd.DataFrame({"品番": ["AB-12", " cd-3 ", "ＥＦ-45"], "値": [1, 2, 3]})
W = pd.DataFrame({"条件": ["A", "B"], "1回目": [10.0, 12.0], "2回目": [11.0, 13.0]})


@dataclass
class Example:
    when: str                      # どんな時に使うか
    opts: dict[str, Any]           # 設定例（オプションのキー → 値）
    before: pd.DataFrame = field(default_factory=lambda: M)
    other: pd.DataFrame | None = None   # 2つ目の入力（merge など）
    note: str = ""                 # 補足


def _str(method: str) -> str:
    from csv_plotter.ops.strings import _label
    return _label(method)


def _np(func: str) -> str:
    from csv_plotter.ops.mathfunc import LABELS
    return next(k for k, v in LABELS.items() if v == func)


EXAMPLES: dict[str, Example] = {
    # ---- 行の抽出・並べ替え ----
    "query": Example("条件に合う行だけ残す（例: 条件 A で温度 21 より上）",
                     {"expr": "`条件` == 'A' and `温度` > 21"},
                     note="条件はグループごとに and / or を選べます"),
    "loc": Example("インデックスのラベルで範囲を切り出す（終わりも含む）",
                   {"row_start": "1", "row_stop": "3", "col_start": "条件", "col_stop": "温度"}),
    "iloc": Example("行番号・列番号で切り出す（0 始まり、終わりは含まない）",
                    {"row_start": "0", "row_stop": "2", "col_start": "1", "col_stop": "3"}),
    "head": Example("先頭の数行だけで試したいとき", {"n": 2}),
    "tail": Example("最後の数行だけ見たいとき", {"n": 2}),
    "sample": Example("データが多すぎるので一部をランダムに取り出す", {"n": 3, "random_state": 0}),
    "sort_values": Example("温度の低い順に並べる", {"by": ["温度"], "ascending": True}),
    "sort_index": Example("並べ替えた後、元の行の順に戻す", {"ascending": True},
                          before=M.sort_values("圧力")),
    "nlargest": Example("圧力が大きい上位の行", {"n": 2, "columns": ["圧力"]}),
    "nsmallest": Example("圧力が小さい下位の行", {"n": 2, "columns": ["圧力"]}),
    "reset_index": Example("抽出後に行番号を 0,1,2… に振り直す", {"drop": True},
                           before=M.iloc[[1, 3]]),
    "set_index": Example("時刻を行のラベルにする（loc で時刻を指定できる）", {"keys": ["時刻"]}),
    # ---- 列の操作 ----
    "filter": Example("名前に「温」を含む列だけ残す", {"like": "温"}),
    "drop": Example("いらない列を消す", {"columns": ["圧力"]}),
    "rename": Example("列名を変える", {"column": "温度", "new": "温度_℃"}),
    "eval": Example("列どうしの計算で新しい列を作る", {"expr": "比 = `圧力` / `温度`"}),
    "astype": Example("数値を文字にする（色分け用など）", {"columns": ["圧力"], "dtype": "string"}),
    "to_numeric": Example("文字で読まれた数値を数値にする（読めない値は空欄）",
                          {"columns": ["値"], "errors": "coerce"},
                          before=pd.DataFrame({"値": ["1.5", "2", "エラー"]})),
    "to_datetime": Example("文字の時刻を日時にする（グラフの X 軸に使える）",
                           {"columns": ["日時"], "format": ""},
                           before=pd.DataFrame({"日時": ["2026/12/01 09:00", "2026/12/01 09:05"]})),
    "replace": Example("番号を名前にする（凡例が読みやすくなる）",
                       {"columns": ["条件"], "mapping": "A=加熱あり, B=加熱なし"}),
    "round": Example("小数点以下をそろえる", {"columns": ["圧力"], "decimals": 0}),
    "abs": Example("マイナスの値を正にする（ずれの大きさ）", {"columns": ["ずれ"]},
                   before=pd.DataFrame({"ずれ": [-0.2, 0.1, -0.5]})),
    "clip": Example("範囲外の値を上限・下限にそろえる",
                    {"columns": ["温度"], "lower": "21", "upper": "23"}),
    # ---- 列・行の演算 ----
    "assign": Example("2つの列を計算して新しい列に（例: 圧力 − 温度）",
                      {"left": "圧力", "operator": "-", "right": "温度", "name": "差"}),
    "aggregate": Example("行ごとに複数の列を集計（例: 3回の測定の平均）",
                         {"columns": ["1回目", "2回目"], "func": "mean", "name": "平均"}, before=W),
    "str.cat": Example("複数の列をつないで1つの名前にする",
                       {"columns": ["条件", "時刻"], "sep": "_", "name": "ID"}),
    "np": Example("角度の列から sin を計算する（度 → 自動でラジアンに）",
                  {"columns": ["角度"], "func": _np("sin"), "unit": "度 (°)"},
                  before=pd.DataFrame({"角度": [0.0, 30.0, 90.0]}),
                  note="log10・log・sqrt・exp なども同じように選べます"),
    "str": Example("文字列の列を整える（例: 全角→半角、空白を消す、- で分ける）",
                   {"column": "品番", "method": _str("normalize"), "form": "NFKC", "name": "品番"},
                   before=S,
                   note="split を選ぶと「品番_split_0」「品番_split_1」のように列が分かれます"),
    # ---- 欠損値・重複 ----
    "dropna": Example("空欄のある行を消す", {"how": "any"}),
    "fillna": Example("空欄を決まった値で埋める", {"value": "0", "columns": ["温度"]}),
    "ffill": Example("空欄を1つ上の値で埋める（センサーの抜けなど）", {"limit": 0}),
    "bfill": Example("空欄を1つ下の値で埋める", {"limit": 0}),
    "interpolate": Example("空欄を前後の値から直線で補う", {"method": "linear"}),
    "drop_duplicates": Example("同じ内容の行を1つにする", {"subset": ["条件"], "keep": "first"}),
    # ---- 集計 ----
    "groupby": Example("条件ごとの平均を出す", {"by": ["条件"], "columns": ["温度", "圧力"],
                                         "agg": "mean"}),
    "agg": Example("列ごとの平均と最大を一覧にする", {"func": ["mean", "max"],
                                          "columns": ["温度", "圧力"]}),
    "resample": Example("1秒ごとのデータを 2分ごとの平均にまとめる",
                        {"on": "時刻", "rule": "2min", "func": "mean"}, before=T),
    "describe": Example("件数・平均・標準偏差・最小・最大などを一度に見る", {"include": "number"}),
    "value_counts": Example("条件ごとの件数を数える", {"subset": ["条件"]}),
    "corr": Example("列どうしの相関係数（-1〜1）", {"method": "pearson"}),
    "cov": Example("列どうしの共分散", {}),
    "pivot_table": Example("条件 × 時刻のクロス集計表", {"index": "条件", "columns": "時刻",
                                                "values": ["圧力"], "aggfunc": "mean"},
                           before=M.head(4)),
    # ---- 変形 ----
    "melt": Example("横に並んだ測定を縦長にする（グラフで色分けしやすい形）",
                    {"id_vars": ["条件"], "value_vars": ["1回目", "2回目"],
                     "var_name": "回", "value_name": "値"}, before=W),
    "pivot": Example("縦長を横長に戻す", {"index": "条件", "columns": "回", "values": "値"},
                     before=W.melt(id_vars="条件", var_name="回", value_name="値")),
    "transpose": Example("行と列を入れ替える", {}, before=W),
    # ---- 計算・窓関数 ----
    "rolling": Example("ばらつきをならす移動平均（直近 window 行）",
                       {"columns": ["圧力"], "window": 2, "func": "mean"}),
    "ewm": Example("最近の値ほど重くする指数移動平均", {"columns": ["圧力"], "param": "span",
                                              "span": 2}),
    "diff": Example("1つ前の行との差（増えた量）", {"columns": ["圧力"], "periods": 1}),
    "shift": Example("1つ前の値を隣に並べる", {"columns": ["圧力"], "periods": 1}),
    "pct_change": Example("1つ前からの変化率", {"columns": ["圧力"], "periods": 1}),
    "cumsum": Example("累積の合計", {"columns": ["圧力"]}),
    "cummax": Example("ここまでの最大値", {"columns": ["圧力"]}),
    "cummin": Example("ここまでの最小値", {"columns": ["圧力"]}),
    "rank": Example("値の順位", {"columns": ["圧力"], "ascending": False, "method": "min"}),
    "normalize": Example("単位の違う列を比べるため 0〜1 にそろえる",
                         {"columns": ["温度", "圧力"], "method": "0〜1化 (x-最小)/(最大-最小)"}),
    # ---- 結合 ----
    "merge": Example("条件の説明表を、条件の列で横につなぐ", {"how": "left", "on": "条件"},
                     other=pd.DataFrame({"条件": ["A", "B"], "説明": ["加熱あり", "加熱なし"]})),
    "merge_asof": Example("別の装置のログを、時刻が一番近い行どうしでつなぐ",
                          {"on": "時刻", "direction": "nearest", "tolerance": "1min"},
                          before=T.drop(columns="温度"),
                          other=pd.DataFrame({"時刻": pd.to_datetime(
                              ["2026-12-01 09:00:20", "2026-12-01 09:03:40"]),
                              "流量": [5.0, 6.5]})),
    "concat": Example("2つの CSV を縦につなぐ（同じ列のデータを足す）",
                      {"axis": 0, "ignore_index": True}, before=M.head(2), other=M.tail(2)),
    "add": Example("2つのデータの同じ列どうしを足す（例: 2回の測定の合計）",
                   {"columns": ["値"]}, before=pd.DataFrame({"値": [1.0, 2.0]}),
                   other=pd.DataFrame({"値": [10.0, 20.0]})),
    "sub": Example("基準のデータとの差（例: 測定 − ブランク）", {"columns": ["値"]},
                   before=pd.DataFrame({"値": [5.0, 7.0]}),
                   other=pd.DataFrame({"値": [1.0, 2.0]})),
    "mul": Example("係数のデータを掛ける", {"columns": ["値"]},
                   before=pd.DataFrame({"値": [5.0, 7.0]}),
                   other=pd.DataFrame({"値": [2.0, 0.5]})),
    "div": Example("基準のデータで割る（比）", {"columns": ["値"]},
                   before=pd.DataFrame({"値": [5.0, 8.0]}),
                   other=pd.DataFrame({"値": [2.0, 4.0]})),
    "combine_first": Example("空欄を、予備の測定データの値で埋める", {},
                             before=pd.DataFrame({"温度": [20.5, np.nan, 22.4]}),
                             other=pd.DataFrame({"温度": [20.0, 21.2, 22.0]})),
    "compare": Example("修正前と修正後で違う値だけを見る", {"result_names": "前, 後"},
                       before=pd.DataFrame({"温度": [20.5, 21.0, 22.4]}),
                       other=pd.DataFrame({"温度": [20.5, 21.3, 22.4]})),
    # ---- 自由記述 ----
    "expression": Example("ボタンにない pandas の操作を書く", {"expr": "df[df['温度'] > 21]"}),
}


def run(key: str) -> tuple[Example, pd.DataFrame]:
    """使用例を実行して (例, 変換後の表) を返す。"""
    from csv_plotter import ops
    ex = EXAMPLES[key]
    cls = ops.get(key)
    from csv_plotter.options import defaults
    opts = defaults(cls.options) | ex.opts
    others = [ex.other] if ex.other is not None else []
    out = cls().apply(ex.before.copy(), opts, *others)
    return ex, out


def settings_text(key: str) -> list[tuple[str, str]]:
    """設定例を (オプションの表示名, 値) の一覧にする。"""
    from csv_plotter import ops
    labels = {o.key: o.label for o in ops.get(key).options}
    out = []
    for k, v in EXAMPLES[key].opts.items():
        if isinstance(v, (list, tuple)):
            v = "、".join(map(str, v))
        out.append((labels.get(k, k), str(v)))
    return out


def html_table(df: pd.DataFrame, max_rows: int = 8) -> str:
    d = df.head(max_rows)
    show_index = not isinstance(d.index, pd.RangeIndex) or d.index.start != 0 \
        or bool(d.index.name)

    def cell(v) -> str:
        if isinstance(v, float) and np.isnan(v):
            return '<span style="color:#999">NaN</span>'
        if v is pd.NA or v is None or v is pd.NaT:
            return '<span style="color:#999">NaN</span>'
        if isinstance(v, float):
            return f"{v:.4g}"
        if isinstance(v, pd.Timestamp):
            return v.strftime("%m-%d %H:%M:%S" if v.second else "%m-%d %H:%M")
        return str(v).replace("&", "&amp;").replace("<", "&lt;")

    head = "".join(f"<th>{cell(c)}</th>" for c in ([d.index.name or ""] if show_index else [])
                   + list(d.columns))
    rows = ""
    for idx, r in zip(d.index, d.itertuples(index=False)):
        cells = ([cell(idx)] if show_index else []) + [cell(v) for v in r]
        rows += "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
    more = f"<div style='color:#888'>… ほか {len(df) - max_rows} 行</div>" \
        if len(df) > max_rows else ""
    return ("<table border='1' cellspacing='0' cellpadding='3' "
            "style='border-collapse:collapse;border-color:#ccc'>"
            f"<tr style='background:#eef'>{head}</tr>{rows}</table>{more}")


def example_html(key: str) -> str:
    """使用例のダイアログに出す HTML。"""
    from csv_plotter import ops
    cls = ops.get(key)
    link = (f"<p><a href='{cls.doc_url()}'>pandas の公式ヘルプを開く（英語）</a>"
            f"<br><span style='color:#777'>名前は pandas と同じなので、引数の意味はそのまま使えます</span></p>")
    if key not in EXAMPLES:
        return f"<b>{key}</b>: {cls.summary}{link}"
    try:
        ex, out = run(key)
        after = html_table(out)
    except Exception as e:   # 念のため（テストで全部動くことを確かめている）
        ex, after = EXAMPLES[key], f"(例を実行できませんでした: {e})"
    sets = "".join(f"<li>{a}： <b>{b}</b></li>" for a, b in settings_text(key)) or \
        "<li>(設定なし)</li>"
    other = ""
    if ex.other is not None:
        other = f"<p><b>2つ目の入力</b></p>{html_table(ex.other)}"
    note = f"<p style='color:#555'>💡 {ex.note}</p>" if ex.note else ""
    return (f"<h3>{key}</h3><p>{cls.summary}</p>"
            f"<p><b>こんな時に</b>： {ex.when}</p>"
            f"<p><b>設定例</b></p><ul>{sets}</ul>"
            f"<p><b>変換前</b></p>{html_table(ex.before)}{other}"
            f"<p><b>変換後</b></p>{after}{note}{link}")
