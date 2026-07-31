#!/usr/bin/env python3
"""Unit tests for RotationEngine paste-gate (no secrets, fake slot text only)."""

from __future__ import annotations

import time

from rotation_engine import RotationEngine


def _eng() -> RotationEngine:
    e = RotationEngine(
        texts=["A", "B", "C", ""],
        checked=[True, True, True, False],
        rotation_on=True,
        paste_guard_s=0.2,
        advance_delay_s=0.05,
    )
    return e


def test_normal_cycle_order() -> None:
    e = _eng()
    assert e.current_text() == "A"
    assert e.advance() == 1
    assert e.current_text() == "B"
    assert e.advance() == 2
    assert e.current_text() == "C"
    assert e.advance() == 0
    assert e.current_text() == "A"


def test_rapid_v_does_not_stack_skips() -> None:
    """Mashed Ctrl+V must not skip B/C while pastes still see A."""
    e = _eng()
    t0 = 1000.0
    # First rising edge accepted
    assert e.note_v_state(True, True, now=t0) is True
    # Auto-repeat / rapid second press while V still down path: need release first
    e.note_v_state(True, False, now=t0 + 0.01)
    # Immediate re-press while busy (before complete) → rejected
    assert e.note_v_state(True, True, now=t0 + 0.02) is False
    slot = e.complete_paste_cycle()
    assert slot == 1
    assert e.current_text() == "B"
    # Inside guard window even after release → rejected (fail-closed, no skip)
    e.note_v_state(True, False, now=t0 + 0.1)
    assert e.note_v_state(True, True, now=t0 + 0.11) is False
    assert e.current_text() == "B"  # still B, did not jump to C


def test_after_guard_accepts_next() -> None:
    e = _eng()
    t0 = time.monotonic()
    assert e.note_v_state(True, True, now=t0) is True
    e.complete_paste_cycle()
    e.note_v_state(True, False, now=t0 + 0.05)
    # Wait out guard
    assert e.note_v_state(True, True, now=t0 + 0.05 + e.paste_guard_s + 0.01) is True
    e.complete_paste_cycle()
    assert e.current_text() == "C"


def test_rotation_off_ignores() -> None:
    e = _eng()
    e.rotation_on = False
    assert e.note_v_state(True, True, now=1.0) is False


def test_empty_and_huge_slot_text_still_advances() -> None:
    e = RotationEngine(
        texts=["", "x" * 10_000, "ok"],
        checked=[True, True, True],
        rotation_on=True,
    )
    assert e.current_text() == ""
    e.advance()
    assert e.current_text() == "x" * 10_000
    e.advance()
    assert e.current_text() == "ok"


def test_no_checked_slots() -> None:
    e = RotationEngine(texts=["A"], checked=[False], rotation_on=True)
    assert e.current_slot() is None
    assert e.advance() is None
