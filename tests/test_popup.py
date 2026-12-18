from __future__ import annotations

from collections.abc import Iterator

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.popup import TranslationPopup
from ui.theme import DARK, LIGHT


_QT_APP = QApplication.instance() or QApplication([])


@pytest.fixture
def popup() -> Iterator[TranslationPopup]:
    widget = TranslationPopup(auto_close_seconds=0)
    yield widget
    widget.hide()
    widget.deleteLater()
    QApplication.processEvents()


def test_close_button_hides_visible_popup(popup: TranslationPopup) -> None:
    popup.show_loading("source", QPoint(100, 100))
    QApplication.processEvents()

    QTest.mouseClick(popup._close_button, Qt.MouseButton.LeftButton)
    QApplication.processEvents()

    assert not popup.isVisible()


def test_close_button_is_visible_while_loading(popup: TranslationPopup) -> None:
    popup.show_loading("source", QPoint(100, 100))
    QApplication.processEvents()

    assert popup._close_button.isVisible()
    assert popup._close_button.accessibleName() == "关闭"
    assert not popup._close_button.icon().isNull()


def test_result_state_keeps_copy_action(popup: TranslationPopup) -> None:
    popup.show_loading("source", QPoint(100, 100))
    popup.show_result("source", "译文", "deepseek-chat")
    QApplication.processEvents()

    assert popup._close_button.isVisible()
    assert popup._result_label.text() == "译文"
    assert popup._copy_button.isVisible()


def test_speak_button_emits_source_text(popup: TranslationPopup) -> None:
    popup.show_result("Selected English", "选中的英文", "deepseek-chat")
    captured: list[tuple[str, str]] = []
    popup.speak_requested.connect(lambda side, text: captured.append((side, text)))

    QTest.mouseClick(popup._speak_button, Qt.MouseButton.LeftButton)

    assert captured == [("source", "Selected English")]


def test_clicking_outside_popup_hides_it(popup: TranslationPopup) -> None:
    popup.show_loading("source", QPoint(100, 100))
    QApplication.processEvents()

    popup._hide_if_clicked_outside(900, 900)
    QApplication.processEvents()

    assert not popup.isVisible()


def test_popup_result_and_full_source(popup: TranslationPopup) -> None:
    original = "a " * 120 + "end"
    popup.show_loading(original)
    assert popup._result_speak_button.isHidden()
    popup.show_result(original, "你好", "model")
    spoken = []
    popup.speak_requested.connect(lambda side, text: spoken.append((side, text)))
    popup._speak_button.click()
    popup._result_speak_button.click()
    assert spoken == [("source", original), ("result", "你好")]
    popup.show_error("出错")
    assert popup._speak_button.isHidden() and popup._result_speak_button.isHidden()


def test_popup_speech_timer_and_hide(popup: TranslationPopup) -> None:
    popup._auto_close_ms = 8000
    popup.show_loading("English")
    popup.show_result("English", "译文", "model")
    assert popup._close_timer.isActive()
    popup.set_speech_active("source")
    assert popup._speak_button.toolTip() == "停止朗读"
    assert popup._speak_button.isEnabled()
    assert not popup._close_timer.isActive()
    popup.set_speech_active(None)
    assert popup._close_timer.isActive()
    popup.set_speech_active("result")
    stopped = []
    popup.stop_requested.connect(stopped.append)
    popup._hide_if_clicked_outside(9999, 9999)
    assert stopped == [""]
    assert not popup._close_timer.isActive()


def test_popup_timer_disabled(popup: TranslationPopup) -> None:
    popup.show_loading("a")
    popup.show_result("a", "甲", "model")
    popup.set_speech_active("source")
    popup.set_speech_active(None)
    assert not popup._close_timer.isActive()


def test_dragging_popup_moves_it(popup: TranslationPopup) -> None:
    popup.show_loading("source", QPoint(100, 100))
    QApplication.processEvents()
    start_position = popup.pos()

    QTest.mousePress(popup, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
    QTest.mouseMove(popup, QPoint(80, 70), delay=20)
    QTest.mouseRelease(popup, Qt.MouseButton.LeftButton, pos=QPoint(80, 70))
    QApplication.processEvents()

    assert popup.pos() != start_position


def test_apply_theme_switches_stylesheet(popup: TranslationPopup) -> None:
    popup.apply_theme(LIGHT)
    assert LIGHT.ink in popup.styleSheet()
    popup.show_loading("Hello")
    popup.show_result("Hello", "你好", "test")
    QApplication.processEvents()
    assert (
        popup._result_label.palette().windowText().color().name() == LIGHT.ink.lower()
    )

    popup.apply_theme(DARK)
    assert DARK.ink in popup.styleSheet()


def test_long_output_keeps_controls_on_screen(popup: TranslationPopup) -> None:
    area = popup.screen().availableGeometry()
    popup.apply_settings(width=240, font_size=14, opacity=1, auto_close_seconds=8)
    popup.show_loading("hello", area.bottomRight() - QPoint(20, 20))
    popup.show_result("hello", "今日天气晴朗。" * 200, "model")
    QApplication.processEvents()
    for button in (popup._speak_button, popup._result_speak_button):
        assert area.contains(button.mapToGlobal(button.rect().center()))


def test_wrapped_result_grows_for_both_controls(popup: TranslationPopup) -> None:
    popup.apply_settings(width=240, font_size=14, opacity=1, auto_close_seconds=8)
    popup.show_loading("hello")
    popup.show_result("hello", "你好", "deepseek-chat")
    QApplication.processEvents()
    popup.show_result(
        "Examples of a slightly longer sentence. " * 3,
        "第二次展示的译文需要换行。" * 6,
        "deepseek-chat",
    )
    QApplication.processEvents()
    label = popup._result_label
    assert label.height() >= label.heightForWidth(label.width())
