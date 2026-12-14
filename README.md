# CSV Plotter

ヘッダー付き CSV を読み込んで、pandas のデータ操作と seaborn のグラフ描画を
**全部 GUI（ツリー操作）で** できる、Windows 向けの小さなツールです。

- Python のインストール不要・管理者権限不要（フォルダを置いて exe を起動するだけ）
- ウイルス対策ソフトに消されにくいよう、PyInstaller の **onedir 形式・UPX 圧縮なし** でビルド
- 出力は PNG / PDF

## 使い方（Windows）

1. GitHub の **Releases → 「最新ビルド (main)」** から `CSVPlotter-windows.zip` をダウンロード
   （バージョンのタグを打った場合はそのバージョンの Release にも置かれます）
2. zip を展開して、好きな場所（例: `ドキュメント\CSVPlotter`）にフォルダごと置く
3. `CSVPlotter\CSVPlotter.exe` をダブルクリック
4. ファイル → CSVを開く → 右の「グラフ設定」で種類とオプションを選び「描画」
5. ファイル → グラフを保存 で PNG / PDF に保存

> フォルダの中身（`_internal` など）は exe と一緒に置いたままにしてください。

## 開発

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python run.py                     # 起動
pytest -q                         # テスト
pyinstaller --noconfirm --clean csv_plotter.spec   # dist/CSVPlotter/ にビルド
```

## 構成

```
csv_plotter/
  app.py              起動処理・フォント設定
  data.py             CSV 読み込み（UTF-8 / Shift_JIS 自動判定）
  render.py           描画と PNG/PDF 保存（GUI 非依存）
  options.py          グラフのオプション定義 (Option)
  plots/              ← グラフ種類。1ファイル = 1種類
    __init__.py       レジストリ（plots/ 内を自動で読み込む）
    base.py           PlotType 基底クラスと共通オプション
    scatter.py        散布図
    pairplot.py       ペアプロット
  ui/
    main_window.py    メイン画面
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
