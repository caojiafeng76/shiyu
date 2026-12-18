"""Presentation-only widgets for the manual translate window."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PyQt6.QtCore import QEvent, QObject, QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.speech_button import SpeechButton
from ui.theme import DARK, Theme


class InputSurface(QFrame):
    """Rounded input frame with a static blue-to-peach focus edge."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._input: QPlainTextEdit | None = None
        self._theme = DARK
        self.setObjectName("inputSurface")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_theme(self, theme: Theme) -> None:
        """主题切换后重绘边框。"""
        self._theme = theme
        self.update()

    def attach_input(self, input_widget: QPlainTextEdit) -> None:
        self._input = input_widget
        input_widget.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self._input and event.type() in {
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        }:
            self.update()
        return super().eventFilter(watched, event)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        theme = self._theme
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(1, 1, -2, -2)
        is_focused = self._input is not None and self._input.hasFocus()
        painter.setBrush(QColor(theme.manual_surface))
        painter.setPen(
            QPen(
                QColor(theme.manual_blue if is_focused else theme.manual_line),
                2.0 if is_focused else 1.0,
            )
        )
        painter.drawRoundedRect(rect, 25.0, 25.0)
        if is_focused:
            painter.setPen(QPen(QColor(theme.manual_peach), 2.0))
            painter.drawLine(
                rect.center().x(), rect.top(), rect.right() - 12, rect.top()
            )


class WaveDecoration(QWidget):
    """Static, non-interactive lower-third wave motif."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._theme = DARK
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_theme(self, theme: Theme) -> None:
        """主题切换后重绘波浪。"""
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(self._theme.manual_line), 1.0))
        width = float(self.width())
        height = float(self.height())
        for index, amplitude in enumerate((10.0, 8.0, 6.0)):
            path = QPainterPath()
            baseline = height * (0.28 + index * 0.3)
            for step in range(-20, int(width) + 21, 8):
                x = float(step)
                phase = x / max(width, 1.0) * math.tau * 1.2 + index * 0.7
                point = QPointF(x, baseline + math.sin(phase) * amplitude)
                if step == -20:
                    path.moveTo(point)
                else:
                    path.lineTo(point)
            painter.drawPath(path)


@dataclass(frozen=True, slots=True)
class ManualTranslateUi:
    """Widget references consumed by the behavior controller."""

    target_label: QLabel
    input_surface: InputSurface
    input: QPlainTextEdit
    count_label: QLabel
    clear_button: QPushButton
    speak_button: SpeechButton
    result_speak_button: SpeechButton
    translate_button: QPushButton
    content_stack: QStackedWidget
    hero_page: QWidget
    result_page: QWidget
    result_label: QLabel
    footer_label: QLabel
    copy_button: QPushButton
    hint_label: QLabel
    wave: WaveDecoration


def build_manual_translate_ui(parent: QWidget) -> ManualTranslateUi:
    """Build the view without connecting application callbacks."""
    root = QVBoxLayout(parent)
    root.setContentsMargins(28, 18, 28, 14)
    root.setSpacing(8)

    header = QHBoxLayout()
    header.setContentsMargins(0, 0, 0, 0)
    brand = QLabel("Fanyi", parent)
    brand.setObjectName("brand")
    header.addWidget(brand)
    header.addStretch()
    target_label = QLabel("原文 → 简体中文", parent)
    target_label.setObjectName("targetLabel")
    header.addWidget(target_label)
    root.addLayout(header)

    input_surface = InputSurface(parent)
    input_surface.setFixedHeight(76)
    input_layout = QVBoxLayout(input_surface)
    input_layout.setContentsMargins(0, 0, 0, 0)
    input = QPlainTextEdit(input_surface)
    input.setObjectName("input")
    input.setPlaceholderText("输入要翻译的文本…")
    input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    input_layout.addWidget(input)
    input_surface.attach_input(input)
    root.addWidget(input_surface)

    actions = QHBoxLayout()
    actions.setContentsMargins(0, 0, 0, 0)
    actions.setSpacing(8)
    count_label = QLabel("0 / 5000", parent)
    count_label.setObjectName("countLabel")
    actions.addWidget(count_label)
    actions.addStretch()

    clear_button = QPushButton("清空", parent)
    clear_button.setObjectName("clearButton")
    clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
    actions.addWidget(clear_button)

    speak_button = SpeechButton(parent, "朗读原文", compact=False)
    speak_button.setEnabled(False)
    actions.addWidget(speak_button)

    translate_button = QPushButton("翻译", parent)
    translate_button.setObjectName("translateButton")
    translate_button.setCursor(Qt.CursorShape.PointingHandCursor)
    translate_button.setDefault(True)
    actions.addWidget(translate_button)
    root.addLayout(actions)

    content_stack = QStackedWidget(parent)
    content_stack.setObjectName("contentStack")
    content_stack.setSizePolicy(
        QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
    )

    hero_page = QWidget(content_stack)
    hero_layout = QVBoxLayout(hero_page)
    hero_layout.setContentsMargins(0, 0, 0, 0)
    hero_layout.setSpacing(3)
    hero_layout.addStretch()
    hero_brand = QLabel("Fanyi", hero_page)
    hero_brand.setObjectName("heroBrand")
    hero_brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
    hero_layout.addWidget(hero_brand)
    hero_title = QLabel("翻译", hero_page)
    hero_title.setObjectName("heroTitle")
    hero_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    hero_layout.addWidget(hero_title)
    hero_layout.addStretch()
    wave = WaveDecoration(hero_page)
    wave.setFixedHeight(92)
    hero_layout.addWidget(wave)

    result_page = QFrame(content_stack)
    result_page.setObjectName("resultContainer")
    result_layout = QVBoxLayout(result_page)
    result_layout.setContentsMargins(18, 14, 18, 12)
    result_layout.setSpacing(8)
    result_label = QLabel(result_page)
    result_label.setObjectName("result")
    result_label.setWordWrap(True)
    result_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    result_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    result_layout.addWidget(result_label, 1)

    footer_row = QHBoxLayout()
    footer_row.setContentsMargins(0, 0, 0, 0)
    footer_label = QLabel(result_page)
    footer_label.setObjectName("footer")
    footer_label.setWordWrap(True)
    footer_row.addWidget(footer_label, 1)
    result_speak_button = SpeechButton(result_page, "朗读译文")
    result_speak_button.hide()
    footer_row.addWidget(result_speak_button)
    copy_button = QPushButton("复制", result_page)
    copy_button.setObjectName("copyButton")
    copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
    copy_button.setVisible(False)
    footer_row.addWidget(copy_button)
    result_layout.addLayout(footer_row)

    content_stack.addWidget(hero_page)
    content_stack.addWidget(result_page)
    content_stack.setCurrentWidget(hero_page)
    root.addWidget(content_stack, 1)

    hint_label = QLabel("提示：Ctrl+Enter 翻译 | Esc 关闭", parent)
    hint_label.setObjectName("hint")
    root.addWidget(hint_label)

    return ManualTranslateUi(
        target_label=target_label,
        input_surface=input_surface,
        input=input,
        count_label=count_label,
        clear_button=clear_button,
        speak_button=speak_button,
        result_speak_button=result_speak_button,
        translate_button=translate_button,
        content_stack=content_stack,
        hero_page=hero_page,
        result_page=result_page,
        result_label=result_label,
        footer_label=footer_label,
        copy_button=copy_button,
        hint_label=hint_label,
        wave=wave,
    )
