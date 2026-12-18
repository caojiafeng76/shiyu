"""主题 tokens 数据结构测试。"""

from __future__ import annotations

import pytest
import sys
from PyQt6.QtWidgets import QApplication

import core.theme
from core.theme import ThemeWatcher
from ui.theme import DARK, LIGHT, THEMES, theme_for_mode


def test_theme_instances_are_complete() -> None:
    """LIGHT/DARK 必须包含全部字段，防止漏配颜色。"""
    fields = {
        "name",
        "popup_bg",
        "popup_border",
        "popup_source",
        "popup_result",
        "popup_status",
        "popup_error",
        "popup_footer",
        "popup_button",
        "popup_button_hover",
        "manual_canvas",
        "manual_surface",
        "manual_surface_rgba",
        "manual_ink",
        "manual_muted",
        "manual_line",
        "manual_blue",
        "manual_blue_hover",
        "manual_peach",
        "manual_danger",
        "settings_bg",
        "settings_fg",
        "settings_field_bg",
        "settings_field_border",
        "settings_hint",
    }
    for theme in (LIGHT, DARK):
        assert fields == set(theme.__dataclass_fields__)


def test_themes_are_distinct() -> None:
    assert LIGHT is not DARK
    assert LIGHT.popup_bg != DARK.popup_bg


def test_themes_mapping() -> None:
    assert THEMES == {"light": LIGHT, "dark": DARK}


def test_theme_for_mode() -> None:
    assert theme_for_mode(True) is DARK
    assert theme_for_mode(False) is LIGHT


def test_theme_instances_are_frozen() -> None:
    with pytest.raises(Exception):
        DARK.popup_bg = "#000000"  # type: ignore[misc]


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 only")
def test_is_dark_mode_true_when_registry_is_zero(monkeypatch) -> None:
    class FakeKey:
        def __enter__(self) -> FakeKey:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def fake_open(*args: object, **kwargs: object) -> FakeKey:
        return FakeKey()

    def fake_query(*args: object, **kwargs: object) -> tuple[int, int]:
        return (0, 1)

    monkeypatch.setattr(core.theme.winreg, "OpenKey", fake_open)
    monkeypatch.setattr(core.theme.winreg, "QueryValueEx", fake_query)
    assert core.theme.is_dark_mode() is True


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 only")
def test_is_dark_mode_false_when_registry_is_one(monkeypatch) -> None:
    class FakeKey:
        def __enter__(self) -> FakeKey:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def fake_open(*args: object, **kwargs: object) -> FakeKey:
        return FakeKey()

    def fake_query(*args: object, **kwargs: object) -> tuple[int, int]:
        return (1, 1)

    monkeypatch.setattr(core.theme.winreg, "OpenKey", fake_open)
    monkeypatch.setattr(core.theme.winreg, "QueryValueEx", fake_query)
    assert core.theme.is_dark_mode() is False


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 only")
def test_is_dark_mode_falls_back_light_on_oserror(monkeypatch) -> None:
    def fake_open(*args: object, **kwargs: object) -> object:
        raise OSError("key missing")

    monkeypatch.setattr(core.theme.winreg, "OpenKey", fake_open)
    assert core.theme.is_dark_mode() is False


def _qt_app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_watcher_emits_theme_on_change(monkeypatch) -> None:
    _qt_app()
    monkeypatch.setattr(core.theme, "is_dark_mode", lambda: False)
    watcher = ThemeWatcher()
    captured: list[object] = []
    watcher.theme_changed.connect(captured.append)
    assert captured == []  # 初始 emit 发生在 connect 之前

    monkeypatch.setattr(core.theme, "is_dark_mode", lambda: True)
    watcher._refresh()
    assert captured == [DARK]

    watcher._refresh()  # 值未变，不应重复发信号
    assert len(captured) == 1

    watcher.shutdown()


def test_watcher_initial_theme_follows_system(monkeypatch) -> None:
    _qt_app()
    monkeypatch.setattr(core.theme, "is_dark_mode", lambda: True)
    watcher = ThemeWatcher()
    captured: list[object] = []
    watcher.theme_changed.connect(captured.append)

    watcher._refresh()  # 值未变（仍是 DARK），不发
    assert captured == []

    monkeypatch.setattr(core.theme, "is_dark_mode", lambda: False)
    watcher._refresh()
    assert captured == [LIGHT]

    watcher.shutdown()
