from __future__ import annotations
import sys
import pytest

if sys.platform != "win32":
    pytest.skip("Win32 only", allow_module_level=True)

import ctypes

import capture.text_capture as text_capture


def test_capture_restores_empty_clipboard_after_success(monkeypatch) -> None:
    clipboard_reads = iter([None, "selected text"])
    sequence_numbers = iter([10, 11])
    cleared: list[bool] = []

    monkeypatch.setattr(
        text_capture, "_read_clipboard_text", lambda: next(clipboard_reads)
    )
    monkeypatch.setattr(
        text_capture, "_sequence_number", lambda: next(sequence_numbers)
    )
    monkeypatch.setattr(text_capture, "_release_stuck_modifiers", lambda: None)
    monkeypatch.setattr(text_capture, "_send_ctrl_c", lambda: True)
    monkeypatch.setattr(text_capture.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        text_capture,
        "_clear_clipboard",
        lambda: cleared.append(True),
        raising=False,
    )

    result = text_capture.capture_selected_text()

    assert result == "selected text"
    assert cleared == [True]


def test_input_structure_matches_win32_input_size() -> None:
    expected_size = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28

    assert ctypes.sizeof(text_capture._Input) == expected_size


def test_key_input_uses_zero_extra_info() -> None:
    key_input = text_capture._make_key_input(text_capture._VK_C, key_up=False)

    assert key_input.union.ki.dwExtraInfo == 0
