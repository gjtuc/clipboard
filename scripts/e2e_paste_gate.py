#!/usr/bin/env python3
"""
Real-device E2E for paste-gate: tk UI + pyperclip (not pytest-only).

Uses fake slot strings only. Does not touch Trading UI 8766 / Link 8765.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

# Allow import from package root
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pyperclip

from rotation_engine import RotationEngine


def e2e_engine_rapid_gate() -> None:
    e = RotationEngine(
        texts=["SLOT_A", "SLOT_B", "SLOT_C"],
        checked=[True, True, True],
        rotation_on=True,
        paste_guard_s=0.2,
        advance_delay_s=0.05,
    )
    assert e.current_text() == "SLOT_A"
    # Simulate 5 rapid Ctrl+V edges; only first should accept before complete.
    accepted = 0
    t = 100.0
    for i in range(5):
        if e.note_v_state(True, False, now=t + i * 0.01):
            pass
        if e.note_v_state(True, True, now=t + i * 0.01 + 0.001):
            accepted += 1
    assert accepted == 1, f"expected 1 accept, got {accepted}"
    e.complete_paste_cycle()
    assert e.current_text() == "SLOT_B"
    # Rapid attempts inside guard
    e.note_v_state(True, False, now=t + 1)
    for i in range(5):
        assert e.note_v_state(True, True, now=t + 1 + i * 0.01) is False
        e.note_v_state(True, False, now=t + 1 + i * 0.01 + 0.002)
    assert e.current_text() == "SLOT_B", "must not skip to C during guard"
    print("e2e_engine_rapid_gate: PASS")


def e2e_gui_manual_advance() -> None:
    """Launch real Tk app against temp slots; press 다음 칸으로; read clipboard."""
    with tempfile.TemporaryDirectory() as td:
        data = Path(td) / "slots.json"
        payload = {
            "rotation_on": True,
            "index": 0,
            "slots": [
                {"checked": True, "text": "E2E_ONE"},
                {"checked": True, "text": "E2E_TWO"},
                {"checked": True, "text": "E2E_THREE"},
            ]
            + [{"checked": False, "text": ""} for _ in range(7)],
        }
        data.write_text(json.dumps(payload), encoding="utf-8")
        os.environ["CLIPBOARD_ROTATE_DATA"] = str(data)

        # Re-import path picks DATA_PATH at import — set env before import of app.
        import importlib
        import clipboard_rotate as cr

        importlib.reload(cr)

        app = cr.ClipboardRotateApp()
        app.root.update()
        # Rotation ON already from file
        clip0 = pyperclip.paste()
        assert clip0 == "E2E_ONE", clip0
        app._manual_advance()
        app.root.update()
        clip1 = pyperclip.paste()
        assert clip1 == "E2E_TWO", clip1
        app._manual_advance()
        app.root.update()
        clip2 = pyperclip.paste()
        assert clip2 == "E2E_THREE", clip2
        # Status must not claim success with empty active — still shows cycle
        status = app.status.get()
        assert "슬롯" in status, status
        app._stop_poll.set()
        app.root.destroy()
        print("e2e_gui_manual_advance: PASS", "status=", status[:80])


def e2e_corrupt_slots_fail_closed() -> None:
    with tempfile.TemporaryDirectory() as td:
        data = Path(td) / "slots.json"
        data.write_text("{not-json", encoding="utf-8")
        os.environ["CLIPBOARD_ROTATE_DATA"] = str(data)
        import importlib
        import clipboard_rotate as cr

        importlib.reload(cr)
        app = cr.ClipboardRotateApp()
        app.root.update()
        assert "실패" in app.status.get() or "꺼짐" in app.status.get() or "빈" in app.status.get()
        app._stop_poll.set()
        app.root.destroy()
        print("e2e_corrupt_slots_fail_closed: PASS")


if __name__ == "__main__":
    e2e_engine_rapid_gate()
    e2e_gui_manual_advance()
    e2e_corrupt_slots_fail_closed()
    print("ALL E2E PASS")
