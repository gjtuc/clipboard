#!/usr/bin/env python3
"""Slot clipboard rotator: checked slots cycle onto the clipboard after each Ctrl+V."""

from __future__ import annotations

import ctypes
import json
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import pyperclip

from rotation_engine import RotationEngine

import os

SLOT_COUNT = 10
# Tests may point DATA_PATH at a temp file via env (never commit real slots).
DATA_PATH = Path(
    os.environ.get(
        "CLIPBOARD_ROTATE_DATA",
        str(Path(__file__).resolve().parent / "slots.json"),
    )
)
POLL_S = 0.02

VK_CONTROL = 0x11
VK_V = 0x56
user32 = ctypes.windll.user32


def _key_down(vk: int) -> bool:
    # high bit set => currently pressed
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


class ClipboardRotateApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("클립보드 로테이션")
        self.root.geometry("720x580")
        self.root.minsize(560, 420)

        self.rotation_on = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="로테이션 꺼짐")
        self.texts: list[tk.Text] = []
        self.checks: list[tk.BooleanVar] = []
        # Engine owns paste-gate: prevents rapid Ctrl+V from stacking advances.
        self.engine = RotationEngine(
            texts=[""] * SLOT_COUNT,
            checked=[False] * SLOT_COUNT,
        )
        self._stop_poll = threading.Event()

        self._build_ui()
        self._load()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._start_poller()

    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill=tk.X)

        ttk.Checkbutton(
            top,
            text="로테이션 ON (체크한 칸만 Ctrl+V마다 순환)",
            variable=self.rotation_on,
            command=self._on_toggle,
        ).pack(side=tk.LEFT)

        ttk.Button(top, text="저장", command=self._save).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(top, text="다음 칸으로 (테스트)", command=self._manual_advance).pack(
            side=tk.RIGHT, padx=(6, 0)
        )
        ttk.Button(top, text="지금 클립보드 ← 현재 칸", command=self._push_current).pack(
            side=tk.RIGHT
        )

        ttk.Label(self.root, textvariable=self.status, padding=(10, 0)).pack(anchor=tk.W)

        hint = (
            "각 칸에 내용을 넣고 체크하세요. 로테이션 ON이면 체크된 순서로 "
            "클립보드에 올리고, Ctrl+V 할 때마다 다음 칸으로 넘어갑니다. "
            "예: 1·2·4 체크 → 붙여넣기마다 1→2→4→1→…  "
            "너무 빠르게 연속 붙여넣기하면 같은 칸이 반복될 수 있으니 "
            "한 번 붙인 뒤 약 0.2초 간격을 두세요 (슬롯 건너뛰기 방지)."
        )
        ttk.Label(self.root, text=hint, wraplength=680, padding=(10, 4)).pack(anchor=tk.W)

        canvas = tk.Canvas(self.root, highlightthickness=0)
        scroll = ttk.Scrollbar(self.root, orient=tk.VERTICAL, command=canvas.yview)
        rows = ttk.Frame(canvas)
        rows.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=rows, anchor=tk.NW)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0), pady=8)
        scroll.pack(side=tk.RIGHT, fill=tk.Y, pady=8, padx=(0, 10))

        def _wheel(event: tk.Event) -> None:
            canvas.yview_scroll(int(-event.delta / 120), "units")

        canvas.bind_all("<MouseWheel>", _wheel)

        for i in range(SLOT_COUNT):
            row = ttk.LabelFrame(rows, text=f"슬롯 {i + 1}", padding=6)
            row.pack(fill=tk.X, pady=4, padx=4)

            var = tk.BooleanVar(value=False)
            self.checks.append(var)

            bar = ttk.Frame(row)
            bar.pack(fill=tk.X)
            ttk.Checkbutton(bar, text="로테이션 포함", variable=var, command=self._on_checks).pack(
                side=tk.LEFT
            )
            ttk.Button(
                bar,
                text="클립보드에서 가져오기",
                command=lambda idx=i: self._capture(idx),
            ).pack(side=tk.RIGHT)
            ttk.Button(
                bar,
                text="이 칸 → 클립보드",
                command=lambda idx=i: self._set_clipboard_slot(idx),
            ).pack(side=tk.RIGHT, padx=(0, 6))

            text = tk.Text(row, height=3, wrap=tk.WORD, font=("Consolas", 10))
            text.pack(fill=tk.X, pady=(4, 0))
            text.bind("<<Modified>>", lambda e, idx=i: self._on_text_modified(idx))
            self.texts.append(text)

    def _sync_engine_from_ui(self) -> None:
        self.engine.set_slots(
            [self._slot_text(i) for i in range(SLOT_COUNT)],
            [self.checks[i].get() for i in range(SLOT_COUNT)],
        )
        # Preserve index when possible after set_slots resets to 0 — caller sets index.
        self.engine.rotation_on = self.rotation_on.get()

    def _slot_text(self, idx: int) -> str:
        return self.texts[idx].get("1.0", "end-1c")

    def _refresh_status(self) -> None:
        active = self.engine.active_indices()
        if not self.rotation_on.get():
            self.status.set("로테이션 꺼짐 — 체크 후 ON 하세요")
            return
        if not active:
            self.status.set("로테이션 ON — 체크된 칸이 없습니다")
            return
        cur = self.engine.current_slot()
        if cur is None:
            return
        nxt_list = active
        nxt = nxt_list[(self.engine.index + 1) % len(nxt_list)]
        order = " → ".join(str(i + 1) for i in active)
        self.status.set(
            f"순환: {order}   |   지금 클립보드 = 슬롯 {cur + 1}   |   다음 붙여넣기 후 → 슬롯 {nxt + 1}"
        )

    def _push_current(self) -> None:
        self._sync_engine_from_ui()
        self.engine.index = getattr(self, "_ui_index", self.engine.index)
        slot = self.engine.current_slot()
        if slot is None:
            return
        self._set_clipboard_slot(slot)
        self._ui_index = self.engine.index
        self._refresh_status()

    def _manual_advance(self) -> None:
        """Advance without waiting for Ctrl+V — for verifying rotation."""
        if not self.rotation_on.get():
            messagebox.showinfo("안내", "먼저 로테이션 ON을 켜세요.")
            return
        self._sync_engine_from_ui()
        self.engine.index = getattr(self, "_ui_index", 0)
        slot = self.engine.try_manual_advance()
        if slot is None:
            messagebox.showinfo("안내", "체크된 칸이 없습니다.")
            return
        self._ui_index = self.engine.index
        self._set_clipboard_slot(slot)
        self._refresh_status()
        self._save()

    def _set_clipboard_slot(self, idx: int) -> None:
        try:
            # Never log slot body — may contain user secrets / personal prompts.
            pyperclip.copy(self._slot_text(idx))
        except Exception as exc:  # noqa: BLE001
            self.status.set(f"클립보드 쓰기 실패: {type(exc).__name__}")

    def _capture(self, idx: int) -> None:
        try:
            data = pyperclip.paste()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("오류", f"클립보드 읽기 실패:\n{type(exc).__name__}")
            return
        # Bound size: absurd clipboard should not lock UI / bloat slots.json.
        if len(data) > 200_000:
            messagebox.showerror("오류", "클립보드 내용이 너무 깁니다 (20만 자 초과).")
            return
        self.texts[idx].delete("1.0", tk.END)
        self.texts[idx].insert("1.0", data)
        self.texts[idx].edit_modified(False)
        if self.rotation_on.get():
            self._push_current()
        self._save()

    def _on_text_modified(self, idx: int) -> None:
        widget = self.texts[idx]
        if not widget.edit_modified():
            return
        widget.edit_modified(False)
        if not self.rotation_on.get():
            return
        self._sync_engine_from_ui()
        self.engine.index = getattr(self, "_ui_index", 0)
        if self.engine.current_slot() == idx:
            self._set_clipboard_slot(idx)

    def _on_checks(self) -> None:
        self._ui_index = 0
        self.engine.index = 0
        if self.rotation_on.get():
            self._push_current()
        self._refresh_status()
        self._save()

    def _on_toggle(self) -> None:
        self._ui_index = 0
        self.engine.index = 0
        self.engine.rotation_on = self.rotation_on.get()
        if self.rotation_on.get():
            if not any(c.get() for c in self.checks):
                messagebox.showinfo("안내", "로테이션에 포함할 칸을 체크하세요.")
            self._push_current()
        self._refresh_status()
        self._save()

    def _run_paste_cycle(self) -> None:
        """
        OS has (hopefully) pasted the *current* clipboard; now move to next slot.
        Failure here must not leave _busy stuck — engine.complete_paste_cycle clears it.
        """
        time.sleep(self.engine.advance_delay_s)
        self._sync_engine_from_ui()
        self.engine.index = getattr(self, "_ui_index", 0)
        slot = self.engine.complete_paste_cycle()
        self._ui_index = self.engine.index
        if slot is not None:
            self._set_clipboard_slot(slot)
        self.root.after(0, self._refresh_status)
        self.root.after(0, self._save)

    def _poll_loop(self) -> None:
        """Detect Ctrl+V via Win32 key state; engine gates rapid repeats."""
        while not self._stop_poll.is_set():
            try:
                self.engine.rotation_on = self.rotation_on.get()
                ctrl = _key_down(VK_CONTROL)
                v_down = _key_down(VK_V)
                if self.engine.note_v_state(ctrl, v_down):
                    threading.Thread(target=self._run_paste_cycle, daemon=True).start()
            except Exception:  # noqa: BLE001
                # Never crash the poller; a dead poller silently breaks rotation.
                pass
            self._stop_poll.wait(POLL_S)

    def _start_poller(self) -> None:
        t = threading.Thread(target=self._poll_loop, daemon=True, name="ctrlv-poll")
        t.start()

    def _load(self) -> None:
        self._ui_index = 0
        if not DATA_PATH.exists():
            self._refresh_status()
            return
        try:
            data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # Corrupt save: fail closed to empty UI rather than crashing.
            self._refresh_status()
            self.status.set("저장 파일 읽기 실패 — 빈 상태로 시작합니다")
            return
        slots = data.get("slots", [])
        for i in range(min(SLOT_COUNT, len(slots))):
            slot = slots[i] or {}
            self.checks[i].set(bool(slot.get("checked", False)))
            self.texts[i].delete("1.0", tk.END)
            self.texts[i].insert("1.0", str(slot.get("text", ""))[:200_000])
            self.texts[i].edit_modified(False)
        self.rotation_on.set(bool(data.get("rotation_on", False)))
        self._ui_index = int(data.get("index", 0))
        self.engine.index = self._ui_index
        self.engine.rotation_on = self.rotation_on.get()
        if self.rotation_on.get():
            self._push_current()
        self._refresh_status()

    def _save(self) -> None:
        self._sync_engine_from_ui()
        self.engine.index = getattr(self, "_ui_index", 0)
        payload = {
            "rotation_on": self.rotation_on.get(),
            "index": self.engine.index,
            "slots": [
                {"checked": self.checks[i].get(), "text": self._slot_text(i)}
                for i in range(SLOT_COUNT)
            ],
        }
        try:
            DATA_PATH.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            self.status.set("저장 실패")

    def _on_close(self) -> None:
        self._save()
        self._stop_poll.set()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    ClipboardRotateApp().run()
