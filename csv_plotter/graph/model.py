"""ノードグラフ（データ処理の流れ）のモデル。GUI 非依存。

- read_csv ノード: CSV を読み込む（入力なし）
- 操作ノード: csv_plotter.ops の操作（入力 1つ、merge/concat は 2つ）

結果はノードごとにキャッシュし、設定やつなぎ方が変わったノードと
その下流だけを計算し直す。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from csv_plotter import ops
from csv_plotter.data import load_csv
from csv_plotter.options import Option, resolve

READ_CSV = "read_csv"
NOT_CONNECTED = "入力がつながっていません"
READ_CSV_OPTIONS = (
    Option("filepath_or_buffer", "filepath_or_buffer (CSV ファイル)", "file", default=""),
    Option("encoding", "encoding (文字コード, auto=設定ページに従う)", "choice", default="auto",
           choices=["auto", "utf-8", "utf-8-sig", "cp932", "shift_jis", "euc-jp", "latin-1"],
           group="細かい設定 (read_csv)"),
    Option("sep", "sep (区切り文字, 空=カンマ。\\t でタブ)", "text", default="",
           group="細かい設定 (read_csv)"),
    Option("header", "header (列名の行番号, -1=列名なし)", "int", default=0, minimum=-1,
           maximum=1000, group="細かい設定 (read_csv)"),
    Option("skiprows", "skiprows (先頭から読み飛ばす行数)", "int", default=0, minimum=0,
           maximum=10**7, group="細かい設定 (read_csv)"),
    Option("nrows", "nrows (読む行数, 0=全部)", "int", default=0, minimum=0, maximum=10**9,
           group="細かい設定 (read_csv)"),
    Option("usecols", "usecols (読む列, カンマ区切り, 空=全部)", "text", default="",
           group="細かい設定 (read_csv)"),
    Option("na_values", "na_values (空欄とみなす値, カンマ区切り)", "text", default="",
           group="細かい設定 (read_csv)"),
    Option("decimal", "decimal (小数点の文字)", "text", default=".",
           group="細かい設定 (read_csv)"),
    Option("thousands", "thousands (桁区切りの文字, 空=なし)", "text", default="",
           group="細かい設定 (read_csv)"),
    Option("comment", "comment (この文字以降をコメントとして無視)", "text", default="",
           group="細かい設定 (read_csv)"),
    Option("skipinitialspace", "skipinitialspace (区切りの後の空白を無視)", "bool",
           default=False, group="細かい設定 (read_csv)"),
)


def read_csv_kwargs(opts: dict[str, Any]) -> dict[str, Any]:
    """read_csv ノードの設定から pd.read_csv の引数（既定値と違うものだけ）を作る。"""
    kw: dict[str, Any] = {}
    sep = str(opts.get("sep") or "")
    if sep:
        kw["sep"] = "\t" if sep in ("\\t", "tab", "TAB") else sep
    header = int(opts.get("header", 0) or 0)
    if header != 0:
        kw["header"] = None if header < 0 else header
    for k in ("skiprows", "nrows"):
        if int(opts.get(k, 0) or 0):
            kw[k] = int(opts[k])
    for k in ("usecols", "na_values"):
        items = [t.strip() for t in str(opts.get(k) or "").split(",") if t.strip()]
        if items:
            kw[k] = items
    if str(opts.get("decimal") or ".") != ".":
        kw["decimal"] = str(opts["decimal"])
    for k in ("thousands", "comment"):
        if str(opts.get(k) or ""):
            kw[k] = str(opts[k])
    if opts.get("skipinitialspace"):
        kw["skipinitialspace"] = True
    return kw


@dataclass
class Node:
    id: int
    key: str                                   # "read_csv" または操作名
    opts: dict[str, Any] = field(default_factory=dict)
    inputs: list[int | None] = field(default_factory=list)
    pos: tuple[float, float] = (0.0, 0.0)
    enabled: bool = True                       # False なら入力をそのまま通す
    name: str = ""                             # ユーザーが付けた名前（空=なし）

    @property
    def is_source(self) -> bool:
        return self.key == READ_CSV

    @property
    def op(self) -> ops.Operation | None:
        return None if self.is_source else ops.get(self.key)()

    @property
    def n_inputs(self) -> int:
        return 0 if self.is_source else ops.get(self.key).n_inputs

    def options(self) -> tuple[Option, ...]:
        return READ_CSV_OPTIONS if self.is_source else tuple(ops.get(self.key).options)

    @property
    def title(self) -> str:
        return self.key


class GraphError(Exception):
    pass


class Graph:
    def __init__(self) -> None:
        self.nodes: dict[int, Node] = {}
        self._next_id = 1
        self._cache: dict[int, pd.DataFrame] = {}
        self._errors: dict[int, str] = {}
        self._file_stamp: dict[int, tuple] = {}
        #: ノード以外に一緒に保存するもの（「複数グラフ」のレイヤーなど）
        self.extra: dict[str, Any] = {}

    # ---------- 編集 ----------
    def add(self, key: str, opts: dict[str, Any] | None = None,
            pos: tuple[float, float] = (0, 0), node_id: int | None = None) -> Node:
        if key != READ_CSV:
            ops.get(key)  # 存在チェック
        nid = node_id if node_id is not None else self._next_id
        self._next_id = max(self._next_id, nid + 1)
        n = Node(nid, key, dict(opts or {}), pos=pos)
        if not opts:
            n.opts = {o.key: o.default for o in n.options()}
        n.inputs = [None] * n.n_inputs
        self.nodes[nid] = n
        return n

    def remove(self, nid: int) -> None:
        self.nodes.pop(nid, None)
        for n in self.nodes.values():
            for i, src in enumerate(n.inputs):
                if src == nid:
                    n.inputs[i] = None
                    self.invalidate(n.id)
        self._drop(nid)

    def connect(self, src: int, dst: int, port: int = 0) -> None:
        d = self.nodes[dst]
        if not 0 <= port < d.n_inputs:
            raise GraphError("このノードには入力がありません")
        if src == dst or dst in self.upstream(src):
            raise GraphError("ループになるつなぎ方はできません")
        d.inputs[port] = src
        self.invalidate(dst)

    def disconnect(self, dst: int, port: int) -> None:
        self.nodes[dst].inputs[port] = None
        self.invalidate(dst)

    def set_opts(self, nid: int, opts: dict[str, Any]) -> None:
        self.nodes[nid].opts = dict(opts)
        self.invalidate(nid)

    def set_name(self, nid: int, name: str) -> None:
        """名前は計算に関係しないので、結果のキャッシュは消さない。"""
        self.nodes[nid].name = " ".join(str(name).split())[:60]

    def set_enabled(self, nid: int, enabled: bool) -> None:
        self.nodes[nid].enabled = enabled
        self.invalidate(nid)

    # ---------- たどる ----------
    def upstream(self, nid: int) -> set[int]:
        seen: set[int] = set()
        stack = [s for s in self.nodes[nid].inputs if s is not None]
        while stack:
            s = stack.pop()
            if s in seen or s not in self.nodes:
                continue
            seen.add(s)
            stack += [x for x in self.nodes[s].inputs if x is not None]
        return seen

    def downstream(self, nid: int) -> set[int]:
        out: set[int] = set()
        frontier = {nid}
        while frontier:
            nxt = {n.id for n in self.nodes.values()
                   if any(s in frontier for s in n.inputs) and n.id not in out}
            out |= nxt
            frontier = nxt
        return out

    def edges(self) -> list[tuple[int, int, int]]:
        """(src, dst, port) の一覧。"""
        return [(s, n.id, i) for n in self.nodes.values()
                for i, s in enumerate(n.inputs) if s is not None]

    def topological(self) -> list[int]:
        order: list[int] = []
        seen: set[int] = set()

        def visit(i: int) -> None:
            if i in seen:
                return
            seen.add(i)
            for s in self.nodes[i].inputs:
                if s is not None and s in self.nodes:
                    visit(s)
            order.append(i)

        for i in sorted(self.nodes):
            visit(i)
        return order

    # ---------- 計算 ----------
    def invalidate(self, nid: int) -> None:
        for i in {nid} | self.downstream(nid):
            self._drop(i)

    def _drop(self, nid: int) -> None:
        self._cache.pop(nid, None)
        self._errors.pop(nid, None)

    def error(self, nid: int) -> str | None:
        return self._errors.get(nid)

    def cached(self, nid: int) -> pd.DataFrame | None:
        return self._cache.get(nid)

    def evaluate(self, nid: int) -> pd.DataFrame:
        n = self.nodes[nid]
        if n.is_source:
            self._check_file(n)
        if nid in self._cache:
            return self._cache[nid]
        try:
            if n.is_source:
                path = n.opts.get("filepath_or_buffer") or ""
                if not path:
                    raise GraphError("CSV ファイルを選んでください")
                df = load_csv(path, n.opts.get("encoding") or "auto",
                              **read_csv_kwargs(n.opts))
            else:
                inputs = []
                for i, s in enumerate(n.inputs):
                    if s is None or s not in self.nodes:
                        if i == 0:
                            raise GraphError(NOT_CONNECTED)
                        inputs.append(None)
                    else:
                        inputs.append(self.evaluate(s))
                if not n.enabled:
                    df = inputs[0]
                else:
                    # 「先頭の列」などの既定値を実際の列名にしてから計算する
                    n.opts = resolve(n.options(), n.opts, inputs[0])
                    df = n.op.apply(inputs[0], n.opts, *inputs[1:])
        except GraphError as e:
            self._errors[nid] = str(e)
            raise
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"
            self._errors[nid] = msg
            raise GraphError(f"[{n.key}] {msg}") from e
        self._cache[nid] = df
        self._errors.pop(nid, None)
        return df

    def _check_file(self, n: Node) -> None:
        """CSV が書き換わっていたら読み直す。"""
        path = n.opts.get("filepath_or_buffer") or ""
        try:
            st = os.stat(path)
            stamp = (path, st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = (path,)
        if self._file_stamp.get(n.id) != stamp:
            self._file_stamp[n.id] = stamp
            self.invalidate(n.id)

    # ---------- pandas スクリプトとして書き出し ----------
    def script(self, upto: int | None = None) -> str:
        ids = self.topological()
        if upto is not None:
            keep = self.upstream(upto) | {upto}
            ids = [i for i in ids if i in keep]
        lines = ["import numpy as np", "import pandas as pd", ""]
        for i in ids:
            n = self.nodes[i]
            var = f"df{i}"
            if n.name:
                lines.append(f"# {n.name}")
            if n.is_source:
                kw = read_csv_kwargs(n.opts)
                if (n.opts.get("encoding") or "auto") != "auto":
                    kw["encoding"] = n.opts["encoding"]
                extra = "".join(f", {k}={v!r}" for k, v in kw.items())
                lines.append(f"{var} = pd.read_csv({n.opts.get('filepath_or_buffer', '')!r}{extra})")
                continue
            src = [f"df{s}" if s is not None else "None" for s in n.inputs]
            lines.append(f"df = {src[0]}.copy()" if src else "df = None")
            inp = self._cache.get(n.inputs[0]) if n.inputs and n.inputs[0] is not None else None
            try:
                code = n.op.code(resolve(n.options(), n.opts, inp), inp, src[1:])
            except Exception as e:  # 未設定のノードがあっても他のノードは書き出す
                code = f"# [{n.key} #{i}] 設定が未完成のため省略: {e}"
                lines.append(code)
                lines.append(f"{var} = df")
                continue
            lines.append(code if n.enabled else f"# (無効) {code}")
            lines.append(f"{var} = df")
        return "\n".join(lines) + "\n"

    # ---------- 保存 / 読み込み (.json) ----------
    def to_dict(self) -> dict:
        return {"version": 1, "nodes": [
            {"id": n.id, "key": n.key, "opts": n.opts, "inputs": n.inputs,
             "pos": list(n.pos), "enabled": n.enabled, "name": n.name}
            for n in self.nodes.values()],
            "extra": json.loads(json.dumps(self.extra, default=str))}

    @classmethod
    def from_dict(cls, data: dict) -> "Graph":
        g = cls()
        for d in data.get("nodes", []):
            n = g.add(d["key"], d.get("opts") or {}, tuple(d.get("pos", (0, 0))), d["id"])
            n.inputs = list(d.get("inputs", n.inputs))[: n.n_inputs]
            n.inputs += [None] * (n.n_inputs - len(n.inputs))
            n.enabled = d.get("enabled", True)
            n.name = str(d.get("name") or "")
        g.extra = dict(data.get("extra") or {})
        return g

    def save(self, path: str) -> None:
        """保存する。CSV の場所は json からの相対パスも一緒に残す（フォルダごと移しても開ける）。"""
        data = self.to_dict()
        base = os.path.dirname(os.path.abspath(path))
        for d in data["nodes"]:
            src = (d["opts"] or {}).get("filepath_or_buffer")
            if d["key"] == READ_CSV and src:
                try:
                    d["opts"]["relpath"] = os.path.relpath(os.path.abspath(src), base)
                except ValueError:  # 別のドライブ
                    d["opts"].pop("relpath", None)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1, default=str)

    @classmethod
    def load(cls, path: str) -> "Graph":
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        base = os.path.dirname(os.path.abspath(path))
        for d in data.get("nodes", []):
            o = d.get("opts") or {}
            rel = o.pop("relpath", None)
            if d.get("key") == READ_CSV and rel and not os.path.exists(o.get("filepath_or_buffer", "")):
                cand = os.path.normpath(os.path.join(base, rel))
                if os.path.exists(cand):
                    o["filepath_or_buffer"] = cand
        return cls.from_dict(data)
