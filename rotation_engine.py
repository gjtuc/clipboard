#!/usr/bin/env python3
"""Pure rotation engine (no GUI) — one advance per accepted paste cycle."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field


@dataclass
class RotationEngine:
    """
    Checked-slot cycle for clipboard paste.

    Why gate exists: if Ctrl+V is mashed faster than the OS finishes pasting,
    stacking advances skips slots while pastes still see the old clipboard —
    user sees duplicated then jumped text ("꼬임"). Fail-closed: at most one
    advance per paste cycle; extra taps inside the guard window are ignored.
    """

    texts: list[str] = field(default_factory=list)
    checked: list[bool] = field(default_factory=list)
    index: int = 0  # index into active (checked) list
    rotation_on: bool = False
    # After accepting a paste, ignore further Ctrl+V until release + guard.
    paste_guard_s: float = 0.22
    advance_delay_s: float = 0.08

    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _busy: bool = field(default=False, repr=False)
    _ignore_until: float = field(default=0.0, repr=False)
    _need_v_release: bool = field(default=False, repr=False)
    _v_was_down: bool = field(default=False, repr=False)

    def set_slots(self, texts: list[str], checked: list[bool]) -> None:
        if len(texts) != len(checked):
            raise ValueError("texts/checked length mismatch")
        # Keep cycle position when UI re-syncs texts; resetting to 0 here
        # caused "always slot 1" after every paste sync.
        prev = self.index
        self.texts = list(texts)
        self.checked = list(checked)
        active = self.active_indices()
        if not active:
            self.index = 0
        else:
            self.index = prev % len(active)

    def active_indices(self) -> list[int]:
        return [i for i, c in enumerate(self.checked) if c]

    def current_slot(self) -> int | None:
        active = self.active_indices()
        if not active:
            return None
        if self.index >= len(active):
            self.index = 0
        return active[self.index]

    def current_text(self) -> str | None:
        slot = self.current_slot()
        if slot is None:
            return None
        return self.texts[slot]

    def advance(self) -> int | None:
        """Move to next checked slot; return new slot index or None."""
        active = self.active_indices()
        if not active:
            return None
        self.index = (self.index + 1) % len(active)
        return active[self.index]

    def note_v_state(self, ctrl_down: bool, v_down: bool, now: float | None = None) -> bool:
        """
        Poll-style key update. Returns True if this edge should schedule an advance
        (caller waits advance_delay_s then calls complete_paste_cycle).
        """
        now = time.monotonic() if now is None else now
        rising = v_down and not self._v_was_down
        self._v_was_down = v_down

        if not v_down:
            self._need_v_release = False

        if not self.rotation_on or not ctrl_down or not rising:
            return False
        # Fail-closed: no second cycle until V released after the previous accept.
        if self._need_v_release:
            return False
        with self._lock:
            if self._busy or now < self._ignore_until:
                # Too-fast tap: ignore so we do not skip ahead of what was pasted.
                return False
            self._busy = True
            self._need_v_release = True
        return True

    def complete_paste_cycle(self) -> int | None:
        """
        Called after advance_delay_s so the OS has read the old clipboard.
        Advances once, opens the guard window, clears busy.
        """
        try:
            return self.advance()
        finally:
            with self._lock:
                self._busy = False
                self._ignore_until = time.monotonic() + self.paste_guard_s

    def try_manual_advance(self) -> int | None:
        if not self.rotation_on:
            return None
        return self.advance()
