from __future__ import annotations

from collections.abc import Iterator

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel

from ui.manual_translate import ManualTranslateWindow
from ui.glass import GlassPanel


_QT_APP = QApplication.instance() or QApplication([])


@pytest.fixture
def window() -> Iterator[ManualTranslateWindow]:
    widget = ManualTranslateWindow()
    yield widget
    widget.close()
    widget.deleteLater()
    QApplication.processEvents()


def test_default_view_uses_glass_panels_and_one_wordmark(
    window: ManualTranslateWindow,
) -> None:
    assert window.size().width() == 560
    assert window.size().height() == 460
    assert window._ui.content_stack.currentWidget() is window._ui.hero_page
    wave = window._ui.hero_page.findChild(QLabel, "emptyMark")
    assert wave is not None
    assert wave.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert window._speak_button.accessibleName() == "朗读原文"
    assert window.findChild(QLabel, "brand").text() == "拾语 Shiyu"
    assert window.findChild(QLabel, "heroBrand") is None
    assert len(window.findChildren(GlassPanel)) == 3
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


def test_long_translation_can_scroll_without_moving_controls(window):
    from PyQt6.QtWidgets import QScrollArea

    window.set_font_size(28)
    window.resize(480, 380)
    window.show()
    window.show_result("多行文本及长译文。" * 300, "model")
    QApplication.processEvents()
    scroll = window._ui.result_page.findChild(QScrollArea)
    assert scroll.verticalScrollBar().maximum() > 0
    assert window.rect().contains(
        window._copy_button.mapTo(window, window._copy_button.rect().center())
    )
    assert (
        window._result_label.textInteractionFlags()
        & Qt.TextInteractionFlag.TextSelectableByMouse
    )


def test_theme_change_repaints_both_panels(window):
    from ui.theme import LIGHT, DARK

    for t in (LIGHT, DARK):
        window.apply_theme(t)
        assert all(panel.theme is t for panel in window.findChildren(GlassPanel))
        assert window._copy_button.icon().isNull() is False
