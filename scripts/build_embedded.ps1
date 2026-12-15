# 署名済みの公式「埋め込み版 Python」にアプリと依存ライブラリを同梱した配布物を作る。
# 自作の exe を含まないので、SmartScreen やウイルス対策に引っかかりにくい。
#
# 使い方 (Windows, Python 3.x が入った環境で):
#   powershell -ExecutionPolicy Bypass -File scripts\build_embedded.ps1
# 出力: dist-embedded\CSVPlotter\  と  CSVPlotter-v<ver>-win64.zip
param(
    [string]$Python = "python",
    [string]$OutDir = "dist-embedded"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$pyver = & $Python -c "import platform; print(platform.python_version())"
$short = & $Python -c "import sys; print(f'{sys.version_info.major}{sys.version_info.minor}')"
$ver = (Select-String -Path csv_plotter\__init__.py -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
Write-Host "Python $pyver / CSV Plotter $ver"

$dest = Join-Path $OutDir "CSVPlotter"
if (Test-Path $OutDir) { Remove-Item -Recurse -Force $OutDir }
New-Item -ItemType Directory -Force -Path "$dest\python" | Out-Null

# 1. 公式の埋め込み版 Python (python.org, PSF 署名付き)
$url = "https://www.python.org/ftp/python/$pyver/python-$pyver-embed-amd64.zip"
$zip = Join-Path $env:TEMP "python-embed.zip"
Invoke-WebRequest -Uri $url -OutFile $zip
Expand-Archive -Path $zip -DestinationPath "$dest\python" -Force
$sig = Get-AuthenticodeSignature "$dest\python\pythonw.exe"
Write-Host "pythonw.exe signature: $($sig.Status) / $($sig.SignerCertificate.Subject)"

# 2. site-packages と app フォルダを読み込むよう ._pth を書き換える
$pth = Get-ChildItem "$dest\python" -Filter "python*._pth" | Select-Object -First 1
@("python$short.zip", ".", "Lib\site-packages", "..\app", "import site") |
    Set-Content -Path $pth.FullName -Encoding ascii

# 3. 依存ライブラリ (同じ Python のバージョン用の wheel)
& $Python -m pip install --no-compile --target "$dest\python\Lib\site-packages" -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
# 配布に不要なもの（テスト・ヘッダー・キャッシュ）を削る
Get-ChildItem "$dest\python\Lib\site-packages" -Recurse -Directory -Include "__pycache__","tests","test" |
    Where-Object { $_.FullName -notmatch "\\pandas\\_libs" } |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$dest\python\Lib\site-packages\bin" -ErrorAction SilentlyContinue

# 3b. 使っていない部品を外して軽くする（ユーザー承認済み: 約 134 MB → 65 MB）
#  - PySide6: 使うのは QtCore / QtGui / QtWidgets と画面用プラグインだけ。
#    QML・Quick・Designer・OpenGL のソフト描画・翻訳・Web 用データ・開発ツールは外す
$ps = "$dest\python\Lib\site-packages\PySide6"
$keepDll = '^(Qt6(Core|Gui|Widgets|Svg)\.dll|pyside6\.abi3\.dll|msvcp.*\.dll|vcruntime.*\.dll|concrt.*\.dll)$'
$keepPyd = '^Qt(Core|Gui|Widgets|Svg)\.pyd$'  # QtSvg は matplotlib の Qt 画面で使う
Get-ChildItem $ps -File | Where-Object {
    ($_.Extension -eq ".dll" -and $_.Name -notmatch $keepDll) -or
    ($_.Extension -eq ".pyd" -and $_.Name -notmatch $keepPyd) -or
    ($_.Extension -in ".exe", ".pyi")
} | Remove-Item -Force
foreach ($d in "qml", "translations", "resources", "include", "typesystems", "glue", "metatypes", "doc") {
    Remove-Item -Recurse -Force (Join-Path $ps $d) -ErrorAction SilentlyContinue
}
Get-ChildItem "$ps\plugins" -Directory |
    Where-Object { $_.Name -notin "platforms", "styles", "imageformats", "iconengines" } |
    Remove-Item -Recurse -Force
#  - Pillow の AVIF 対応（PNG/PDF 保存には不要）
Remove-Item -Force "$dest\python\Lib\site-packages\PIL\_avif*" -ErrorAction SilentlyContinue
#  - Pillow の WebP と色管理（ICC）（PNG/PDF 保存には不要）
Remove-Item -Force "$dest\python\Lib\site-packages\PIL\_webp*", "$dest\python\Lib\site-packages\PIL\_imagingcms*" -ErrorAction SilentlyContinue
# matplotlib の使わないデータ（サンプルデータ・明朝体 DejaVu Serif・TeX 風の cm フォント）
$mpl = "$dest\python\Lib\site-packages\matplotlib\mpl-data"
Remove-Item -Recurse -Force "$mpl\sample_data" -ErrorAction SilentlyContinue
# STIX（数式用の明朝体）も外す。数式の記号は DejaVu Sans で描く（起動確認で対数軸と数式を描いて確かめる）
Get-ChildItem "$mpl\fonts\ttf" -Include "DejaVuSerif*","DejaVuSansDisplay.ttf","cm*.ttf","STIX*" -Recurse |
    Remove-Item -Force
#  - 埋め込み版 Python の SSL・SQLite（アプリは通信も DB も使わない）
foreach ($f in "libcrypto-3.dll", "libssl-3.dll", "_ssl.pyd", "_hashlib.pyd", "sqlite3.dll", "_sqlite3.pyd") {
    Remove-Item -Force "$dest\python\$f" -ErrorAction SilentlyContinue
}
$mb = [math]::Round(((Get-ChildItem $dest -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), 1)
Write-Host "size after pruning: $mb MB"

# 4. アプリ本体と起動用ファイル
New-Item -ItemType Directory -Force -Path "$dest\app" | Out-Null
Copy-Item -Recurse csv_plotter "$dest\app\csv_plotter"
Get-ChildItem "$dest\app" -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Copy-Item packaging\CSVPlotter.bat "$dest\CSVPlotter.bat"
Copy-Item packaging\CSVPlotter_debug.bat "$dest\CSVPlotter_debug.bat"
Copy-Item docs\GUIDE.md "$dest\GUIDE.md"
Copy-Item docs\QuickStart.pdf "$dest\QuickStart.pdf"
New-Item -ItemType Directory -Force "$dest\samples" | Out-Null
Copy-Item samples\sample_timeseries.csv "$dest\samples\sample_timeseries.csv"
Copy-Item LICENSE "$dest\LICENSE.txt" -ErrorAction SilentlyContinue

# 5. zip
$name = "CSVPlotter-v$ver-win64.zip"
if (Test-Path $name) { Remove-Item $name }
Compress-Archive -Path $dest -DestinationPath $name
Write-Host "created $name"
if ($env:GITHUB_ENV) { "ZIP=$name" | Out-File -FilePath $env:GITHUB_ENV -Append -Encoding utf8 }
