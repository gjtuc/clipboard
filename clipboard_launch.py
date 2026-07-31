#!/usr/bin/env python3
"""Launch clipboard_rotate.py once (no console). Log: logs/clipboard_launch.log"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG_DIR = HERE / "logs"
LOG_PATH = LOG_DIR / "clipboard_launch.log"
SCRIPT = HERE / "clipboard_rotate.py"
TITLE = "클립보드 로테이션"


def log(msg: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n"
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line)
    print(msg, flush=True)


def _focus_window() -> bool:
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        found = ctypes.c_void_p()

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        def enum_proc(hwnd, _lparam):  # noqa: ANN001
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if buf.value == TITLE:
                found.value = hwnd
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                return False
            return True

        user32.EnumWindows(enum_proc, 0)
        return bool(found.value)
    except Exception as exc:  # noqa: BLE001
        log(f"L3 focus fail: {exc}")
        return False


def main() -> int:
    log("L1 start")
    if not SCRIPT.is_file():
        log(f"L9 missing {SCRIPT}")
        return 1

    if _focus_window():
        log("L4 already running - focused")
        return 0

    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pyw if pyw.is_file() else sys.executable)
    log(f"L6 spawn {exe} {SCRIPT.name}")
    creation = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    kwargs: dict = {
        "cwd": str(HERE),
        "env": {**os.environ, "PYTHONUNBUFFERED": "1"},
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = creation
    subprocess.Popen([exe, str(SCRIPT)], **kwargs)

    for _ in range(40):
        time.sleep(0.1)
        if _focus_window():
            log("L7 launched and focused")
            return 0
    log("L8 launched (window focus pending)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
