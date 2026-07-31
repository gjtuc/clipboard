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

SLOT_COUNT = 10
DATA_PATH = Path(__file__).resolve().parent / "slots.json"
ADVANCE_DELAY_S = 0.12  # let the OS finish pasting before we rewrite the clipboard
POLL_S = 0.03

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
        self.root.geometry("720x560")
        self.root.minsize(560, 420)

        self.rotation_on = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="로테이션 꺼짐")
        self.texts: list[tk.Text] = []
        self.checks: list[tk.BooleanVar] = []
        self._index = 0  # index into active (checked) slots
        self._pending_advances = 0
        self._lock = threading.Lock()
        self._stop_poll = threading.Event()
        self._v_was_down = False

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
            "예: 1·2·4 체크 → 붙여넣기마다 1→2→4→1→…"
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

    def _active_indices(self) -> list[int]:
        return [i for i, v in enumerate(self.checks) if v.get()]

    def _slot_text(self, idx: int) -> str:
        return self.texts[idx].get("1.0", "end-1c")

    def _refresh_status(self) -> None:
        active = self._active_indices()
        if not self.rotation_on.get():
            self.status.set("로테이션 꺼짐 — 체크 후 ON 하세요")
            return
        if not active:
            self.status.set("로테이션 ON — 체크된 칸이 없습니다")
            return
        if self._index >= len(active):
            self._index = 0
        cur = active[self._index]
        nxt = active[(self._index + 1) % len(active)]
        order = " → ".join(str(i + 1) for i in active)
        self.status.set(
            f"순환: {order}   |   지금 클립보드 = 슬롯 {cur + 1}   |   다음 붙여넣기 후 → 슬롯 {nxt + 1}"
        )

    def _push_current(self) -> None:
        active = self._active_indices()
        if not active:
            return
        if self._index >= len(active):
            self._index = 0
        self._set_clipboard_slot(active[self._index])
        self._refresh_status()

    def _manual_advance(self) -> None:
        """Advance without waiting for Ctrl+V — for verifying rotation."""
        if not self.rotation_on.get():
            messagebox.showinfo("안내", "먼저 로테이션 ON을 켜세요.")
            return
        active = self._active_indices()
        if not active:
            messagebox.showinfo("안내", "체크된 칸이 없습니다.")
            return
        self._index = (self._index + 1) % len(active)
        self._set_clipboard_slot(active[self._index])
        self._refresh_status()
        self._save()

    def _set_clipboard_slot(self, idx: int) -> None:
        try:
            pyperclip.copy(self._slot_text(idx))
        except Exception as exc:  # noqa: BLE001
            self.status.set(f"클립보드 쓰기 실패: {exc}")

    def _capture(self, idx: int) -> None:
        try:
            data = pyperclip.paste()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("오류", f"클립보드 읽기 실패:\n{exc}")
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
        active = self._active_indices()
        if active and active[self._index % len(active)] == idx:
            self._set_clipboard_slot(idx)

    def _on_checks(self) -> None:
        self._index = 0
        if self.rotation_on.get():
            self._push_current()
        self._refresh_status()
        self._save()

    def _on_toggle(self) -> None:
        self._index = 0
        if self.rotation_on.get():
            if not self._active_indices():
                messagebox.showinfo("안내", "로테이션에 포함할 칸을 체크하세요.")
            self._push_current()
        self._refresh_status()
        self._save()

    def _schedule_advance(self) -> None:
        with self._lock:
            self._pending_advances += 1
            if self._pending_advances > 1:
                return
        threading.Thread(target=self._drain_advances, daemon=True).start()

    def _drain_advances(self) -> None:
        time.sleep(ADVANCE_DELAY_S)
        while True:
            with self._lock:
                if self._pending_advances <= 0 or not self.rotation_on.get():
                    self._pending_advances = 0
                    return
                self._pending_advances -= 1
            active = self._active_indices()
            if not active:
                with self._lock:
                    self._pending_advances = 0
                return
            self._index = (self._index + 1) % len(active)
            self._set_clipboard_slot(active[self._index])
            self.root.after(0, self._refresh_status)
            self.root.after(0, self._save)
            with self._lock:
                more = self._pending_advances > 0
            if more:
                time.sleep(ADVANCE_DELAY_S)
            else:
                return

    def _poll_loop(self) -> None:
        """Detect Ctrl+V via Win32 key state (works even when Ctrl remaps char)."""
        while not self._stop_poll.is_set():
            try:
                ctrl = _key_down(VK_CONTROL)
                v_down = _key_down(VK_V)
                # rising edge of V while Ctrl held
                if self.rotation_on.get() and ctrl and v_down and not self._v_was_down:
                    self._schedule_advance()
                self._v_was_down = v_down
            except Exception:  # noqa: BLE001
                pass
            self._stop_poll.wait(POLL_S)

    def _start_poller(self) -> None:
        t = threading.Thread(target=self._poll_loop, daemon=True, name="ctrlv-poll")
        t.start()

    def _load(self) -> None:
        if not DATA_PATH.exists():
            self._refresh_status()
            return
        try:
            data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._refresh_status()
            return
        slots = data.get("slots", [])
        for i in range(min(SLOT_COUNT, len(slots))):
            slot = slots[i] or {}
            self.checks[i].set(bool(slot.get("checked", False)))
            self.texts[i].delete("1.0", tk.END)
            self.texts[i].insert("1.0", str(slot.get("text", "")))
            self.texts[i].edit_modified(False)
        self.rotation_on.set(bool(data.get("rotation_on", False)))
        self._index = int(data.get("index", 0))
        if self.rotation_on.get():
            self._push_current()
        self._refresh_status()

    def _save(self) -> None:
        payload = {
            "rotation_on": self.rotation_on.get(),
            "index": self._index,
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
        except OSError as exc:
            self.status.set(f"저장 실패: {exc}")

    def _on_close(self) -> None:
        self._save()
        self._stop_poll.set()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    ClipboardRotateApp().run()
