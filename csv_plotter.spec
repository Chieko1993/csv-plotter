# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 設定。
# ウイルス対策ソフトに誤検知されにくいよう、
#   - onefile ではなく onedir（自己展開しない）
#   - UPX 圧縮なし
# にしている。
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

# グラフ種類 (csv_plotter/plots/*.py) と操作 (csv_plotter/ops/*.py) は動的に import されるので、
# 明示的に同梱させる。新しいグラフを足しても spec の修正は不要。
sys.path.insert(0, SPECPATH)
os.environ["PYTHONPATH"] = SPECPATH + os.pathsep + os.environ.get("PYTHONPATH", "")
hiddenimports = collect_submodules("csv_plotter.plots") + collect_submodules("csv_plotter.ops")
if not any(m.endswith(".pairplot") for m in hiddenimports) or \
        not any(m.endswith(".aggregate") for m in hiddenimports):
    raise SystemExit("plots / ops のモジュールを集められませんでした")

a = Analysis(
    ["run.py"],
    pathex=[SPECPATH],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "IPython", "jupyter", "notebook", "pytest", "PyQt5", "PyQt6"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CSVPlotter",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    version="version_info.txt",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="CSVPlotter",
)
