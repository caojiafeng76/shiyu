from __future__ import annotations

from collections.abc import Iterator

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel

from ui.manual_translate import ManualTranslateWindow
from ui.manual_translate_view import WaveDecoration


_QT_APP = QApplication.instance() or QApplication([])


@pytest.fixture
def window() -> Iterator[ManualTranslateWindow]:
    widget = ManualTranslateWindow()
    yield widget
    widget.close()
    widget.deleteLater()
    QApplication.processEvents()


def test_default_view_uses_reference_hero_and_static_waves(
    window: ManualTranslateWindow,
) -> None:
    assert window.size().width() == 560
    assert window.size().height() == 460
    assert window._ui.content_stack.currentWidget() is window._ui.hero_page
    wave = window._ui.hero_page.findChild(WaveDecoration)
    assert wave is not None
    assert wave.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert window._speak_button.accessibleName() == "朗读原文"
    assert window.findChild(QLabel, "brand").text() == "Fanyi"
    assert window.findChild(QLabel, "heroBrand").text() == "Fanyi"
    assert window.findChild(QLabel, "heroTitle").text() == "翻译"
    assert window._ui.input.placeholderText() == "输入要翻译的文本…"


def test_result_and_clear_keep_the_same_window_geometry(
    window: ManualTranslateWindow,
) -> None:
    window.show_result("translated", "model")
    assert window._ui.content_stack.currentWidget() is window._ui.result_page
    assert not window._copy_button.isHidden()
    window._clear()
    assert window._ui.content_stack.currentWidget() is window._ui.hero_page
    assert window.size().width() == 560
    assert window.size().height() == 460


def test_focus_input_keeps_count_and_focus_edge_contract(
    window: ManualTranslateWindow,
) -> None:
    window.show()
    QApplication.processEvents()
    window._input.setFocus()
    QApplication.processEvents()
    QTest.keyClicks(window._input, "document search")
    assert window._input.hasFocus()
    assert window._count_label.text() == "15 / 5000"
    assert window._ui.input_surface.objectName() == "inputSurface"
