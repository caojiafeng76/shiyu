"""Presentation-only widgets for the manual translate window."""

from __future__ import annotations

from dataclasses import dataclass
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
    QScrollArea,
    QGraphicsOpacityEffect,
)
from ui.glass import GlassPanel
from ui.tray import load_app_icon
from ui.speech_button import SpeechButton
from core.brand import DISPLAY_NAME


@dataclass(frozen=True, slots=True)
class ManualTranslateUi:
    """Widget references consumed by the behavior controller."""

    target_label: QLabel
    input_surface: GlassPanel
    input: QPlainTextEdit
    count_label: QLabel
    clear_button: QPushButton
    speak_button: SpeechButton
    result_speak_button: SpeechButton
    translate_button: QPushButton
    content_stack: QStackedWidget
    hero_page: GlassPanel
    result_page: GlassPanel
    result_label: QLabel
    footer_label: QLabel
    copy_button: QPushButton
    hint_label: QLabel


def build_manual_translate_ui(parent: QWidget) -> ManualTranslateUi:
    """Build the view without connecting application callbacks."""
    root = QVBoxLayout(parent)
    root.setContentsMargins(16, 16, 16, 12)
    root.setSpacing(5)

    header = QHBoxLayout()
    header.setContentsMargins(8, 0, 8, 4)
    icon = load_app_icon()
    mark = QLabel(parent)
    mark.setPixmap(icon.pixmap(QSize(32, 32), parent.devicePixelRatioF()))
    header.addWidget(mark)
    header.setSpacing(9)
    brand = QLabel(DISPLAY_NAME, parent)
    brand.setObjectName("brand")
    header.addWidget(brand)
    header.addStretch()
    target_label = QLabel("原文 → 简体中文", parent)
    target_label.setObjectName("targetLabel")
    header.addWidget(target_label)
    root.addLayout(header)

    input_surface = GlassPanel(parent, "inputSurface")
    input_surface.setFixedHeight(153)
    input_layout = QVBoxLayout(input_surface)
    input_layout.setContentsMargins(20, 14, 17, 17)
    input = QPlainTextEdit(input_surface)
    input.setObjectName("input")
    input.setPlaceholderText("输入要翻译的文本…")
    input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    input_layout.addWidget(input)
    input_surface.focus_target = input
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
    input_layout.addLayout(actions)

    content_stack = QStackedWidget(parent)
    content_stack.setObjectName("contentStack")
    content_stack.setSizePolicy(
        QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
    )

    hero_page = GlassPanel(content_stack, "emptyPanel")
    hero_layout = QVBoxLayout(hero_page)
    hero_layout.setSpacing(10)
    hero_layout.addStretch()
    empty = QLabel(hero_page)
    empty.setObjectName("emptyMark")
    empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    empty.setPixmap(icon.pixmap(QSize(58, 58), parent.devicePixelRatioF()))
    fade = QGraphicsOpacityEffect(empty)
    fade.setOpacity(0.60)
    empty.setGraphicsEffect(fade)
    hero_layout.addWidget(empty, 0, Qt.AlignmentFlag.AlignCenter)
    caption = QLabel("译文将在这里显示", hero_page)
    caption.setObjectName("emptyHint")
    hero_layout.addWidget(caption, 0, Qt.AlignmentFlag.AlignCenter)
    hero_layout.addStretch()

    result_page = GlassPanel(content_stack, "resultContainer")
    result_layout = QVBoxLayout(result_page)
    result_layout.setContentsMargins(21, 17, 17, 15)
    result_layout.setSpacing(8)
    result_label = QLabel(result_page)
    result_label.setObjectName("result")
    result_label.setWordWrap(True)
    result_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    result_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    result_label.setTextFormat(Qt.TextFormat.PlainText)
    scroll = QScrollArea(result_page)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(result_label)
    result_layout.addWidget(scroll, 1)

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

    hint_label = QLabel("Ctrl + Enter   翻译      ·      Esc   关闭", parent)
    hint_label.setObjectName("hint")
    root.addWidget(hint_label, 0, Qt.AlignmentFlag.AlignCenter)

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
    )
