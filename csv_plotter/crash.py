"""クラッシュ・フリーズのレポート（動作の重さに影響しない軽い仕組み）。

保存先: %APPDATA%\\csv-plotter\\reports\\  （ヘルプ → エラーレポートのフォルダを開く）

- error.log   : Python のエラー（今までダイアログに出ていたもの）と Qt の警告
- crash.log   : アプリごと落ちたとき（faulthandler が全スレッドの場所を書く）
- freeze.log  : 画面が FREEZE_SECONDS 秒以上止まったとき、その瞬間に何をしていたか
               （faulthandler の C のスレッドが書くので、固まっている最中でも書ける）
- report-*.txt: 「エラーレポートを作成」で作るまとめ（上の3つ + 直近の操作 + 環境）

個人情報が入らないよう、直近の操作には CSV のパスや列名・値は入れず、
操作名・行数・列の型・かかった秒数だけを残す。
"""
from __future__ import annotations

import collections
import datetime as _dt
import faulthandler
import os
import platform
import sys
import threading
import time
import traceback
from pathlib import Path

FREEZE_SECONDS = 15        # これだけ画面が止まったら freeze.log に書く
MAX_LOG_BYTES = 1_000_000  # ログは起動時にこの大きさを超えていたら後ろ半分だけ残す
MAX_REPORTS = 20

_crumbs: collections.deque[str] = collections.deque(maxlen=80)
_lock = threading.Lock()
_files: dict[str, object] = {}
_timer = None
_installed = False


def report_dir() -> Path:
    from csv_plotter.settings import config_path
    return Path(config_path()).with_name("reports")


def breadcrumb(text: str) -> None:
    """直近の操作を覚えておく（メモリ上だけ。レポート作成時とエラー時に書き出す）。"""
    with _lock:
        _crumbs.append(f"{_dt.datetime.now():%H:%M:%S} {text}")


def recent() -> list[str]:
    with _lock:
        return list(_crumbs)


def _trim(path: Path) -> None:
    try:
        if path.stat().st_size > MAX_LOG_BYTES:
            data = path.read_bytes()[-MAX_LOG_BYTES // 2:]
            path.write_bytes("...(古い部分は削除)...\n".encode() + data)
    except OSError:
        pass


def _append(name: str, text: str) -> Path:
    path = report_dir() / name
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass
    return path


def _header(title: str) -> str:
    from csv_plotter import __version__
    return (f"===== {title}  {_dt.datetime.now():%Y-%m-%d %H:%M:%S}  "
            f"v{__version__} =====\n")


def environment() -> str:
    from csv_plotter import __version__
    lines = [f"CSV Plotter v{__version__}",
             f"Python {platform.python_version()} ({platform.architecture()[0]})",
             f"OS {platform.platform()}"]
    for mod in ("pandas", "numpy", "matplotlib", "seaborn", "PySide6"):
        try:
            lines.append(f"{mod} {__import__(mod).__version__}")
        except Exception:  # noqa: BLE001
            pass
    return "\n".join(lines)


def log_exception(exc_type, exc, tb, where: str = "") -> Path:
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    body = _header("エラー" + (f" ({where})" if where else "")) + text
    body += "直近の操作:\n" + "\n".join("  " + c for c in recent()[-15:]) + "\n\n"
    return _append("error.log", body)


# ---------- フリーズの見張り ----------
def _arm() -> None:
    """画面が動いている間、1秒ごとに「FREEZE_SECONDS 秒後に書く」予約を延ばし続ける。
    画面が止まると予約が延ばされず、faulthandler が全スレッドの場所を freeze.log に書く。"""
    f = _files.get("freeze")
    if f is None:
        return
    try:
        faulthandler.cancel_dump_traceback_later()
        faulthandler.dump_traceback_later(FREEZE_SECONDS, repeat=False, file=f)
    except Exception:  # noqa: BLE001
        pass


class _Watch(threading.Thread):
    """止まった時間を測って、直近の操作を freeze.log に書き足す（Python 側の補足情報）。"""

    def __init__(self):
        super().__init__(daemon=True, name="freeze-watch")
        self.beat = time.monotonic()
        self.reported = False

    def run(self):
        while True:
            time.sleep(2)
            stalled = time.monotonic() - self.beat
            if stalled >= FREEZE_SECONDS and not self.reported:
                self.reported = True
                _append("freeze.log", _header(f"画面が {stalled:.0f} 秒以上止まっています")
                        + "直近の操作:\n" + "\n".join("  " + c for c in recent()[-20:])
                        + "\n（この上か下に、止まった場所のスタックが faulthandler で書かれます）\n\n")
            elif stalled < 2 and self.reported:
                self.reported = False
                _append("freeze.log", _header("画面が動き出しました") + "\n")


_watch: _Watch | None = None


def _heartbeat() -> None:
    if _watch is not None:
        _watch.beat = time.monotonic()
    _arm()


def install(app=None) -> None:
    """起動時に1回呼ぶ。app (QApplication) を渡すとフリーズの見張りも始める。"""
    global _installed, _timer, _watch
    if _installed:
        return
    _installed = True
    d = report_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    for name in ("error.log", "crash.log", "freeze.log"):
        _trim(d / name)
    # 前回ちゃんと終われなかったかの印
    _files["prev_unclean"] = (d / "running.flag").exists()
    try:
        (d / "running.flag").write_text(str(os.getpid()), encoding="utf-8")
        crash = open(d / "crash.log", "a", encoding="utf-8")  # noqa: SIM115  開いたままにする
        crash.write(_header("起動"))
        crash.flush()
        faulthandler.enable(file=crash, all_threads=True)
        _files["crash"] = crash
        _files["freeze"] = open(d / "freeze.log", "a", encoding="utf-8")  # noqa: SIM115
    except OSError:
        pass

    def hook(exc_type, exc, tb):
        log_exception(exc_type, exc, tb)
        if sys.__excepthook__ and not getattr(sys, "frozen", False) and sys.stderr:
            try:
                sys.__excepthook__(exc_type, exc, tb)
            except Exception:  # noqa: BLE001
                pass

    sys.excepthook = hook
    threading.excepthook = lambda a: log_exception(a.exc_type, a.exc_value, a.exc_traceback,
                                                   f"thread {a.thread.name if a.thread else ''}")
    try:
        from PySide6.QtCore import QtMsgType, qInstallMessageHandler

        def qt_handler(mode, ctx, msg):
            if mode in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
                _append("error.log", _header("Qt") + f"{msg}\n\n")
        qInstallMessageHandler(qt_handler)
    except Exception:  # noqa: BLE001
        pass
    if app is not None:
        from PySide6.QtCore import QTimer
        _watch = _Watch()
        _watch.start()
        _timer = QTimer(app)
        _timer.setInterval(1000)
        _timer.timeout.connect(_heartbeat)
        _timer.start()
        _heartbeat()
        app.aboutToQuit.connect(shutdown)


def previous_run_was_unclean() -> bool:
    return bool(_files.get("prev_unclean"))


def shutdown() -> None:
    """正常に終わるとき: 見張りを止めて、印を消す。"""
    try:
        faulthandler.cancel_dump_traceback_later()
    except Exception:  # noqa: BLE001
        pass
    try:
        (report_dir() / "running.flag").unlink(missing_ok=True)
    except OSError:
        pass


def _tail(path: Path, n: int = 40_000) -> str:
    try:
        data = path.read_bytes()[-n:]
        return data.decode("utf-8", errors="replace")
    except OSError:
        return "(なし)"


def make_report(extra: str = "") -> Path:
    """送ってもらう用のまとめを1ファイルに作る。"""
    d = report_dir()
    d.mkdir(parents=True, exist_ok=True)
    olds = sorted(d.glob("report-*.txt"))
    for p in olds[:-(MAX_REPORTS - 1)] if len(olds) >= MAX_REPORTS else []:
        try:
            p.unlink()
        except OSError:
            pass
    stacks = []
    for tid, frame in sys._current_frames().items():  # noqa: SLF001
        name = next((t.name for t in threading.enumerate() if t.ident == tid), str(tid))
        stacks.append(f"--- {name} ---\n" + "".join(traceback.format_stack(frame)))
    parts = [
        _header("エラーレポート"), environment(), "",
        "## 直近の操作", *recent(), "",
        "## 今の状態", extra or "(なし)", "",
        "## error.log（最後の部分）", _tail(d / "error.log"), "",
        "## freeze.log（最後の部分）", _tail(d / "freeze.log"), "",
        "## crash.log（最後の部分）", _tail(d / "crash.log"), "",
        "## 今のスレッド", *stacks,
    ]
    text = "\n".join(parts)
    home = str(Path.home())
    if len(home) > 3:   # ユーザー名が入らないように C:\Users\<名前> を ~ にする
        text = text.replace(home, "~")
    path = d / f"report-{_dt.datetime.now():%Y%m%d-%H%M%S}.txt"
    path.write_text(text, encoding="utf-8")
    return path
