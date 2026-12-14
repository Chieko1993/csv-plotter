import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
import tempfile  # noqa: E402
os.environ["APPDATA"] = tempfile.mkdtemp()  # 本物の設定ファイルを読まない
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_modal_dialogs(monkeypatch):
    """GUI テストでダイアログが出たら、待たずに失敗させる。"""
    try:
        from PySide6.QtWidgets import QMessageBox
    except ImportError:
        return

    def fail(_parent, title, text, *a, **k):
        raise AssertionError(f"dialog shown: {title}: {text}")

    for name in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(fail))
