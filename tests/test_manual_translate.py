from __future__ import annotations

from collections.abc import Iterator

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.manual_translate import ManualTranslateWindow


_QT_APP = QApplication.instance() or QApplication([])


@pytest.fixture
def window() -> Iterator[ManualTranslateWindow]:
    widget = ManualTranslateWindow()
    yield widget
    widget.close()
    widget.deleteLater()
    QApplication.processEvents()


def test_speak_button_emits_current_input(window: ManualTranslateWindow) -> None:
    window._input.setPlainText("Read this sentence")
    captured: list[tuple[str, str]] = []
    window.speak_requested.connect(lambda side, text: captured.append((side, text)))

    QTest.mouseClick(window._speak_button, Qt.MouseButton.LeftButton)

    assert captured == [("source", "Read this sentence")]


def test_result_control_and_stop(window: ManualTranslateWindow) -> None:
    spoken = []
    stopped = []
    window.speak_requested.connect(lambda side, text: spoken.append((side, text)))
    window.stop_requested.connect(stopped.append)
    window._input.setPlainText("Hello")
    window.show_loading()
    assert window._result_speak_button.isHidden()
    window.show_result("你好", "model")
    window._result_speak_button.click()
    assert spoken == [("result", "你好")]
    window.set_speech_active("result")
    assert window._result_speak_button.toolTip() == "停止朗读"
    assert window._speak_button.toolTip() == "朗读原文"
    assert window._result_speak_button.isEnabled()
    window.set_speech_active(None)
    assert window._result_speak_button.accessibleName() == "朗读译文"
    stopped.clear()
    window._clear()
    assert "source" in stopped and "result" in stopped
    assert (
        not window._speak_button.isEnabled() and window._result_speak_button.isHidden()
    )


def test_hide_stops_manual_speech(window: ManualTranslateWindow) -> None:
    stopped = []
    window.stop_requested.connect(stopped.append)
    window.show()
    window.hide()
    assert stopped == [""]


def test_speech_error_preserves_translation(window: ManualTranslateWindow) -> None:
    window.show_result("内容", "model")
    window.show_speech_error("朗读失败")
    assert window._result_label.text() == "内容"
    window.set_speech_active("source")
    assert window._footer_label.text() == "model"
