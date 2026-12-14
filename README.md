# CSV Plotter

> 会社の PC でグラフを描こうとしたら、使えるのが **Excel しかなかった**。
> 列を選んで、範囲をドラッグして、系列を1本ずつ足して、軸の書式をいじって……
> 100万行の CSV を開いたら固まるし、条件ごとに色分けしたいだけなのに一苦労。
> **もう無理！ ブチ切れて自分で作りました。** 💢📈
>
> pandas と seaborn の力を、Python のインストールも管理者権限もなしで、
> 全部マウスでポチポチ使えるようにしたツールです。

ヘッダー付き CSV を読み込んで、pandas のデータ操作と seaborn のグラフ描画を
**全部 GUI（ツリー操作）で** できる、Windows 向けの小さなツールです。

- Python のインストール不要・管理者権限不要（フォルダを置いて CSVPlotter.bat を起動するだけ）
- 自作の exe を使わず、**python.org 公式の署名付き「埋め込み版 Python」** にアプリを同梱して配布
  （SmartScreen やウイルス対策に止められにくい）。PyInstaller の exe 版は CI での確認用で、配布はしていません
- 出力は PNG / PDF

## 使い方（Windows）

詳しくは [使い方ガイド](docs/GUIDE.md)。

1. GitHub の **Releases → 「最新ビルド (main)」** から `CSVPlotter-v<バージョン>-win64.zip` をダウンロード
   （バージョンのタグを打った場合はそのバージョンの Release にも置かれます）
2. zip を展開して、好きな場所（例: `ドキュメント\CSVPlotter`）にフォルダごと置く
3. `CSVPlotter\CSVPlotter.bat` をダブルクリック
4. 画面は4ページです
   - **1 データ**: CSV を開くと表・列の概要・統計値 (describe) が出ます。「値の検索」で
     特定の値がある行・列のインデックスを取得できます
   - **2 ノード**: 左の一覧（pandas と同じ名前: query, groupby, dropna, …）から
     ダブルクリックでノードを追加し、線でつないでデータを加工します。
     query ノードは AND / OR のグループで条件を組み立てられ、一致件数がその場で出ます。
     「pandas ヘルプ」ボタンで公式の説明ページが開きます
   - **3 グラフ**: 描くノードとグラフの種類を選び、オプションを設定して「描画」。
     描く前に、かかる時間とメモリの見積もりが表示されます。PNG / PDF で保存できます
   - **4 設定**: フォント、配色、間引きの点数、解像度、文字コードなど
5. ノードの流れは「ファイル → ノードの流れを保存」で .json に保存でき、
   「pandas コードとして書き出す」で同じ処理の Python スクリプトにもなります

> フォルダの中身（`python` と `app`）は bat と一緒に置いたままにしてください。

## 開発

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python run.py                     # 起動
pytest -q                         # テスト
powershell -ExecutionPolicy Bypass -File scripts\build_embedded.ps1   # 配布用 zip（埋め込み版 Python）
pyinstaller --noconfirm --clean csv_plotter.spec   # 予備の exe 版 (dist/CSVPlotter/)
```

## 構成

```
csv_plotter/
  app.py              起動処理・フォント設定
  data.py             CSV 読み込み（UTF-8 / Shift_JIS 自動判定）
  render.py           描画と PNG/PDF 保存（GUI 非依存）
  estimate.py         描画時間・メモリの見積もり
  dataops.py          query 式の組み立て、値の検索
  settings.py         設定（%APPDATA%\csv-plotter\settings.json）
  graph/model.py      ノードグラフ（計算・キャッシュ・保存・コード書き出し）
  ops/                ← データ操作。名前は pandas と同じ
    rows.py / columns.py / missing.py / aggregate.py / reshape.py /
    compute.py / combine.py / free.py
  options.py          グラフのオプション定義 (Option)
  plots/              ← グラフ種類。1ファイル = 1種類
    __init__.py       レジストリ（plots/ 内を自動で読み込む）
    base.py           PlotType 基底クラスと共通オプション
    scatter.py        散布図
    pairplot.py       ペアプロット
  ui/
    main_window.py    メイン画面（4ページ）
    data_page.py / node_page.py / graph_page.py / settings_page.py
    node_editor.py    ノードエディタ
    query_builder.py  AND/OR 条件の組み立て
    options_tree.py   Option 定義からオプションツリーを自動生成
    pandas_model.py   DataFrame 表示用モデル
```

## グラフの種類を追加する

`csv_plotter/plots/` に新しいファイルを1つ置くだけです。GUI や spec の修正は不要です。

```python
# csv_plotter/plots/violin.py
import seaborn as sns

from csv_plotter.options import Option
from csv_plotter.plots import register
from csv_plotter.plots.base import PlotType


@register
class ViolinPlot(PlotType):
    key = "violin"          # 内部ID
    label = "バイオリン図"   # メニューの表示名
    order = 40              # 並び順
    options = (
        Option("x", "カテゴリ", "column"),
        Option("y", "値", "column", numeric_only=True),
        Option("hue", "色分け (条件)", "column", optional=True, group="重ね描き"),
    )

    def draw(self, df, opts, ax):
        sns.violinplot(data=df, x=opts["x"], y=opts["y"], hue=opts.get("hue"), ax=ax)
        self.finish_axes(ax, opts)
```

- `options` に書いたものが、右側のオプションツリーにそのまま出ます
  （`column` / `columns` / `choice` / `bool` / `int` / `float` / `text`）
- pairplot のように seaborn が Figure ごと作るグラフは `figure_level = True` にして
  `draw_figure(df, opts)` で Figure を返します
- テスト (`tests/test_core.py`) は登録された全グラフを自動で描画・保存チェックします

## データ操作（ノード）を追加する

`csv_plotter/ops/` のどこかのファイルに、`Operation` を継承したクラスを足すだけです。
`key` は pandas のメソッド名にしてください（パレットの表示名とヘルプのリンクになります）。

```python
@register
class Nunique(Operation):
    key = "nunique"                 # df.nunique()
    category = "集計"
    summary = "列ごとの種類数"
    options = (Option("dropna", "dropna", "bool", default=True),)

    def kwargs(self, df, opts):     # df.nunique(**kwargs) として呼ばれる
        return {"dropna": bool(opts.get("dropna", True))}
```

`tests/test_ops.py` が、全操作について「GUI での結果」と「書き出した pandas コードの結果」が
一致することを自動で確認します。
