"""列の操作: filter, drop, rename, eval, astype, round, ..."""
from __future__ import annotations

import pandas as pd

from csv_plotter.ops import register
from csv_plotter.ops.base import Operation, py
from csv_plotter.options import Option

CAT = "列の操作"


@register
class Filter(Operation):
    key = "filter"
    category = CAT
    order = 10
    summary = "列を選ぶ（items: 列を指定 / like: 名前に含む / regex: 正規表現）"
    options = (
        Option("items", "items (残す列)", "columns"),
        Option("like", "like (列名に含む文字)", "text", default=""),
        Option("regex", "regex (列名の正規表現)", "text", default=""),
    )

    def kwargs(self, df, opts):
        given = [k for k in ("items", "like", "regex") if opts.get(k)]
        if len(given) > 1:
            raise ValueError(f"{' と '.join(given)} が両方入っています。filter はどれか1つだけ使えます"
                             "（2段階にしたいときは filter ノードを2つつないでください）")
        if opts.get("items"):
            return {"items": list(opts["items"])}
        if opts.get("like"):
            return {"like": opts["like"]}
        if opts.get("regex"):
            return {"regex": opts["regex"]}
        raise ValueError("items / like / regex のどれかを指定してください")

    def apply(self, df, opts, *others):
        return df.filter(axis=1, **self.kwargs(df, opts))


@register
class Drop(Operation):
    key = "drop"
    category = CAT
    order = 11
    summary = "列を削除"
    options = (Option("columns", "columns (消す列)", "columns"),)

    def kwargs(self, df, opts):
        self.require(opts, "columns")
        return {"columns": list(opts["columns"])}


@register
class Rename(Operation):
    key = "rename"
    category = CAT
    order = 12
    summary = "列名を変更"
    options = (
        Option("column", "変更する列", "column"),
        Option("new", "新しい列名", "text", default=""),
    )

    def kwargs(self, df, opts):
        self.require(opts, "column", "new")
        new = str(opts["new"]).strip()
        if new != opts["column"] and new in [str(c) for c in df.columns]:
            raise ValueError(f"「{new}」という列はもうあります。同じ名前の列が2つになるので、別の名前にしてください")
        return {"columns": {opts["column"]: new}}


@register
class Eval(Operation):
    key = "eval"
    category = CAT
    order = 20
    summary = "計算した列を追加（例: 比 = `A` / `B`）"
    options = (Option("expr", "expr (新しい列 = 式)", "text", default="",
                      help="例: 差 = `温度` - `基準`   (列名はバッククォートで囲むと安全)"),)

    def kwargs(self, df, opts):
        self.require(opts, "expr")
        return {"expr": opts["expr"]}

    def apply(self, df, opts, *others):
        out = df.eval(**self.kwargs(df, opts))
        if isinstance(out, pd.Series):
            raise ValueError("「新しい列名 = 式」の形で書いてください")
        return out


@register
class AsType(Operation):
    key = "astype"
    category = CAT
    order = 30
    summary = "列の型を変換"
    options = (
        Option("columns", "変換する列", "columns", default="first"),
        Option("dtype", "dtype", "choice", default="float64",
               choices=["float64", "float32", "int64", "Int64", "string", "category",
                        "bool", "datetime64[ns]", "str"]),
        Option("errors", "errors (raise=変換できなければエラー / ignore=元のまま)", "choice",
               default="raise", choices=["raise", "ignore"], group="細かい設定"),
    )

    def kwargs(self, df, opts):
        self.require(opts, "columns")
        kw = {"dtype": {c: opts.get("dtype", "float64") for c in opts["columns"]}}
        if opts.get("errors", "raise") != "raise":
            kw["errors"] = opts["errors"]
        return kw


@register
class Replace(Operation):
    key = "replace"
    category = CAT
    order = 33
    summary = "値を置き換える（例: 1=男性, 2=女性 → 凡例が 1, 2 ではなく名前になる）"
    options = (Option("columns", "置き換える列", "columns", default="first"),
               Option("mapping", "置き換え (前=後 をカンマ区切り)", "text", default="",
                      help="例: 1=男性, 2=女性   （全角の ＝ や 、 でも可）"))

    @staticmethod
    def parse(text: str) -> dict:
        from csv_plotter.dataops import zen2han
        from csv_plotter.ops.base import split_list
        out = {}
        for part in zen2han(str(text)).split(","):
            if not part.strip():
                continue
            if "=" not in part:
                raise ValueError(f"「{part.strip()}」に = がありません（例: 1=男性）")
            a, b = part.split("=", 1)
            key = split_list(a)
            val = split_list(b)
            out[key[0] if key else a.strip()] = val[0] if val else b.strip()
        if not out:
            raise ValueError("置き換えを「1=男性, 2=女性」のように入力してください")
        return out

    def apply(self, df, opts, *others):
        self.require(opts, "columns")
        m = self.parse(opts.get("mapping", ""))
        df = df.copy()
        for c in opts["columns"]:
            df[c] = df[c].replace(m)
        return df

    def code(self, opts, df=None, others=()):
        m = py(self.parse(opts.get("mapping", "")))
        return "\n".join(f"df[{py(c)}] = df[{py(c)}].replace({m})"
                         for c in opts.get("columns") or [])


@register
class ToDatetime(Operation):
    key = "to_datetime"
    category = CAT
    order = 32
    doc = "pandas.to_datetime"
    summary = "文字の列を日時に（例: 2026/12/01 09:00:00。グラフのX軸に使えるようになる）"
    options = (Option("columns", "変換する列", "columns", default="first"),
               Option("format", "format (空=自動。例: %Y/%m/%d %H:%M:%S)", "text", default=""),
               Option("errors", "errors", "choice", default="coerce",
                      choices=["coerce", "raise"]),
               Option("dayfirst", "dayfirst (01/02 を 2月1日と読む)", "bool", default=False,
                      group="細かい設定"))

    def apply(self, df, opts, *others):
        self.require(opts, "columns")
        df = df.copy()
        if opts.get("dayfirst"):
            fmt = str(opts.get("format") or "").strip() or "mixed"
            for c in opts["columns"]:
                df[c] = pd.to_datetime(df[c], format=fmt, dayfirst=True,
                                       errors=opts.get("errors", "coerce"))
            return df
        fmt = str(opts.get("format") or "").strip()
        for c in opts["columns"]:
            if fmt:
                df[c] = pd.to_datetime(df[c], format=fmt, errors=opts.get("errors", "coerce"))
            elif opts.get("errors", "coerce") == "coerce":
                from csv_plotter.data import to_datetime
                df[c] = to_datetime(df[c])
            else:
                df[c] = pd.to_datetime(df[c], format="mixed", errors="raise")
        return df

    def code(self, opts, df=None, others=()):
        fmt = str(opts.get("format") or "").strip() or "mixed"
        return "\n".join(
            f"df[{py(c)}] = pd.to_datetime(df[{py(c)}], format={py(fmt)}, "
            f"errors={py(opts.get('errors', 'coerce'))}"
            + (", dayfirst=True" if opts.get("dayfirst") else "") + ")"
            for c in opts.get("columns") or [])


@register
class ToNumeric(Operation):
    key = "to_numeric"
    category = CAT
    order = 31
    doc = "pandas.to_numeric"
    summary = "文字の列を数値に（変換できない値は空欄に）"
    options = (Option("columns", "変換する列", "columns", default="first"),
               Option("errors", "errors", "choice", default="coerce",
                      choices=["coerce", "raise"]),
               Option("downcast", "downcast (小さい型にしてメモリを減らす)", "choice",
                      default="(なし)", choices=["(なし)", "integer", "signed", "unsigned",
                                                "float"], group="細かい設定"))

    def _kw(self, opts):
        kw = {"errors": opts.get("errors", "coerce")}
        if opts.get("downcast") not in (None, "", "(なし)"):
            kw["downcast"] = opts["downcast"]
        return kw

    def apply(self, df, opts, *others):
        self.require(opts, "columns")
        df = df.copy()
        for c in opts["columns"]:
            df[c] = pd.to_numeric(df[c], **self._kw(opts))
        return df

    def code(self, opts, df=None, others=()):
        cols = py(list(opts.get("columns") or []))
        args = ", ".join(f"{k}={py(v)}" for k, v in self._kw(opts).items())
        return f"df[{cols}] = df[{cols}].apply(pd.to_numeric, {args})"


@register
class Round(Operation):
    key = "round"
    category = CAT
    order = 40
    summary = "小数点以下を丸める"
    options = (Option("columns", "対象の列 (未選択=数値の列すべて)", "columns", numeric_only=True),
               Option("decimals", "decimals (桁数)", "int", default=2, minimum=-10,
                      maximum=15),)

    def kwargs(self, df, opts):
        return {"decimals": int(opts.get("decimals", 2))}

    def apply(self, df, opts, *others):
        cols = list(opts.get("columns") or [])
        if not cols:
            return df.round(**self.kwargs(df, opts))
        df = df.copy()
        df[cols] = df[cols].round(**self.kwargs(df, opts))
        return df

    def code(self, opts, df=None, others=()):
        cols = list(opts.get("columns") or [])
        d = int(opts.get("decimals", 2))
        if not cols:
            return f"df = df.round(decimals={d})"
        return f"df[{py(cols)}] = df[{py(cols)}].round(decimals={d})"


@register
class Abs(Operation):
    key = "abs"
    category = CAT
    order = 41
    summary = "絶対値（数値の列だけ）"
    options = (Option("columns", "対象の列 (未選択=数値の列すべて)", "columns", numeric_only=True),)

    def apply(self, df, opts, *others):
        df = df.copy()
        num = list(opts.get("columns") or df.select_dtypes("number").columns)
        df[num] = df[num].abs()
        return df

    def code(self, opts, df=None, others=()):
        if opts.get("columns"):
            c = py(list(opts["columns"]))
            return f"df[{c}] = df[{c}].abs()"
        return "num = df.select_dtypes('number').columns\ndf[num] = df[num].abs()"


@register
class Clip(Operation):
    key = "clip"
    category = CAT
    order = 42
    summary = "値を下限〜上限に収める"
    options = (Option("columns", "対象の列 (未選択=数値の列すべて)", "columns", numeric_only=True),
               Option("lower", "lower (空=なし)", "text", default=""),
               Option("upper", "upper (空=なし)", "text", default=""))

    def kwargs(self, df, opts):
        def f(t):
            t = str(t).strip()
            return None if t == "" else float(t)
        return {"lower": f(opts.get("lower", "")), "upper": f(opts.get("upper", ""))}

    def apply(self, df, opts, *others):
        df = df.copy()
        num = list(opts.get("columns") or df.select_dtypes("number").columns)
        df[num] = df[num].clip(**self.kwargs(df, opts))
        return df

    def code(self, opts, df=None, others=()):
        kw = self.kwargs(df, opts)
        args = ", ".join(f"{k}={py(v)}" for k, v in kw.items())
        c = py(list(opts["columns"])) if opts.get("columns") else "num"
        pre = "" if opts.get("columns") else "num = df.select_dtypes('number').columns\n"
        return f"{pre}df[{c}] = df[{c}].clip({args})"


@register
class Transpose(Operation):
    key = "transpose"
    category = "変形"
    order = 90
    summary = "行と列を入れ替える (df.T)"
