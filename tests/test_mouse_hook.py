from __future__ import annotations
import sys
import pytest

if sys.platform != "win32":
    pytest.skip("Win32 only", allow_module_level=True)

from collections.abc import Callable

import hooks.mouse_hook as mouse_hook
from hooks.mouse_hook import MiddleClickHook
from pynput import mouse


class _FakeTimer:
    def __init__(
        self,
        delay: float,
        callback: Callable[..., None],
        args: tuple[int, int],
    ) -> None:
        self.delay = delay
        self._callback = callback
        self._args = args
        self.started = False
        self.cancelled = False

    def start(self) -> None:
        self.started = True

    def cancel(self) -> None:
        self.cancelled = True

    def fire(self) -> None:
        if not self.cancelled:
            self._callback(*self._args)


def _install_fake_timer(monkeypatch) -> list[_FakeTimer]:
    timers: list[_FakeTimer] = []

    def make_timer(
        delay: float,
        callback: Callable[..., None],
        args: tuple[int, int],
    ) -> _FakeTimer:
        timer = _FakeTimer(delay, callback, args)
        timers.append(timer)
        return timer

    monkeypatch.setattr(mouse_hook, "Timer", make_timer, raising=False)
    return timers


def test_middle_press_does_not_fire_callback_immediately(monkeypatch) -> None:
    callbacks: list[tuple[int, int]] = []
    timers = _install_fake_timer(monkeypatch)
    hook = MiddleClickHook(lambda x, y: callbacks.append((x, y)))

    hook._on_click(10, 20, mouse.Button.middle, True)

    assert callbacks == []
    assert len(timers) == 1
    assert timers[0].started
    assert timers[0].delay == 0.5


def test_middle_release_cancels_pending_long_press(monkeypatch) -> None:
    callbacks: list[tuple[int, int]] = []
    timers = _install_fake_timer(monkeypatch)
    hook = MiddleClickHook(lambda x, y: callbacks.append((x, y)))

    hook._on_click(10, 20, mouse.Button.middle, True)
    hook._on_click(10, 20, mouse.Button.middle, False)
    timers[0].fire()

    assert callbacks == []
    assert timers[0].cancelled


def test_middle_long_press_fires_callback_once(monkeypatch) -> None:
    callbacks: list[tuple[int, int]] = []
    timers = _install_fake_timer(monkeypatch)
    hook = MiddleClickHook(lambda x, y: callbacks.append((x, y)))

    hook._on_click(10, 20, mouse.Button.middle, True)
    timers[0].fire()
    timers[0].fire()

    assert callbacks == [(10, 20)]
