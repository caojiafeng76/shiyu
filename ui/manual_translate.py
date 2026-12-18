"""手动翻译窗口：显示输入和译文，支持分别朗读。"""

from __future__ import annotations

import logging
from core.brand import DISPLAY_NAME

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QHideEvent
from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
)

from ui.manual_translate_style import apply_manual_translate_style, repolish
from ui.manual_translate_view import ManualTranslateUi, build_manual_translate_ui
from ui.glass import action_icon, paint_canvas
from ui.theme import DARK, Theme

logger = logging.getLogger(__name__)


class ManualTranslateWindow(QWidget):
    """手动翻译窗口。纯 UI 组件：通过 translate_requested 信号把文本交给 TranslatorApp。"""

    translate_requested = pyqtSignal(str)
    speak_requested = pyqtSignal(str, str)
    stop_requested = pyqtSignal(str)

    def __init__(self, *, font_size: int = 14) -> None:
        super().__init__()
        self._font_size = font_size
        self._theme = DARK
        self._model = ""
        self._result_text = ""

        self.setWindowTitle(f"{DISPLAY_NAME} · 手动翻译")
        self.setMinimumSize(480, 380)
        self.resize(560, 460)
        self.setObjectName("manualWindow")

        self._build_ui()
        self._apply_style()

    # ---- UI 构建 ----

    def _build_ui(self) -> None:
        self._ui: ManualTranslateUi = build_manual_translate_ui(self)
        self._target_label = self._ui.target_label
        self._input = self._ui.input
        self._count_label = self._ui.count_label
        self._clear_button = self._ui.clear_button
        self._speak_button = self._ui.speak_button
        self._result_speak_button = self._ui.result_speak_button
        self._translate_button = self._ui.translate_button
        self._result_container = self._ui.result_page
        self._result_label = self._ui.result_label
        self._footer_label = self._ui.footer_label
        self._copy_button = self._ui.copy_button
        self._hint_label = self._ui.hint_label

        self._input.installEventFilter(self)
        self._input.textChanged.connect(self._on_input_changed)
        self._clear_button.clicked.connect(self._clear)
        self._speak_button.clicked.connect(self._request_speak)
        self._result_speak_button.clicked.connect(self._request_result_speak)
        self._translate_button.clicked.connect(self._request_translate)
        self._copy_button.clicked.connect(self._copy_result)

    def paintEvent(self, event):
        paint_canvas(self, self._theme)

    def _apply_style(self) -> None:
        for panel in (self._ui.input_surface, self._ui.hero_page, self._ui.result_page):
            panel.set_theme(self._theme)
        self._copy_button.setIcon(action_icon("copy", self._theme.accent))
        self.update()
        apply_manual_translate_style(self, self._font_size, self._theme)

    def _refresh_style(self) -> None:
        """objectName 改变后重新应用样式。"""
        repolish(self._result_label)
        repolish(self._result_container)
        self._ui.input_surface.update()

    # ---- 事件处理 ----

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """拦截输入框的 Ctrl+Enter 快捷键。"""
        if watched is self._input and event.type() in (
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            self._ui.input_surface.update()
        if watched is self._input and event.type() == QEvent.Type.KeyPress:
            key_event = event
            if (
                key_event.key() == Qt.Key.Key_Return
                and key_event.modifiers() & Qt.KeyboardModifier.ControlModifier
            ):
                self._request_translate()
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def _on_input_changed(self) -> None:
        """更新字符计数。"""
        self.stop_requested.emit("source")
        length = len(self._input.toPlainText())
        self._count_label.setText(f"{length} / 5000")
        self._speak_button.setEnabled(bool(self._input.toPlainText().strip()))

    # ---- 公共接口（由 TranslatorApp 调用） ----

    def show_loading(self) -> None:
        """展示加载中状态。"""
        self._result_text = ""
        self._ui.content_stack.setCurrentWidget(self._ui.result_page)
        self._translate_button.setEnabled(False)
        self._translate_button.setText("翻译中…")
        self._result_label.setObjectName("status")
        self._result_label.setText("翻译中…")
        self._footer_label.setText("")
        self._copy_button.setVisible(False)
        self._result_speak_button.hide()
        self.stop_requested.emit("result")
        self._refresh_style()

    def show_result(self, translated: str, model: str) -> None:
        """展示翻译结果。"""
        self._result_text = translated
        self._ui.content_stack.setCurrentWidget(self._ui.result_page)
        self._translate_button.setEnabled(True)
        self._translate_button.setText("翻译")
        self._result_label.setObjectName("result")
        self._result_label.setText(translated)
        self._model = model
        self._footer_label.setText(model)
        self._copy_button.setVisible(True)
        self._result_speak_button.setVisible(bool(translated.strip()))
        self._refresh_style()

    def show_error(self, message: str) -> None:
        """展示错误提示（同时恢复按钮状态）。"""
        self._result_text = ""
        self._ui.content_stack.setCurrentWidget(self._ui.result_page)
        self._translate_button.setEnabled(True)
        self._translate_button.setText("翻译")
        self._result_label.setObjectName("error")
        self._result_label.setText(message)
        self._footer_label.setText("")
        self._copy_button.setVisible(False)
        self._result_speak_button.hide()
        self.stop_requested.emit("result")
        self._refresh_style()

    def show_and_focus(self) -> None:
        """显示窗口并聚焦到输入框。"""
        self.show()
        self.raise_()
        self.activateWindow()
        self._input.setFocus()

    def set_target_language(self, language: str) -> None:
        """更新目标语言标签。"""
        self._target_label.setText(f"原文 → {language}")

    def set_font_size(self, size: int) -> None:
        """热更新字号。"""
        self._font_size = size
        self._apply_style()
        self._refresh_style()

    def apply_theme(self, theme: Theme) -> None:
        """跟随系统主题切换。"""
        self._theme = theme
        self._apply_style()
        self._refresh_style()

    # ---- 内部操作 ----

    def _request_translate(self) -> None:
        """校验输入，发出翻译请求信号。"""
        text = self._input.toPlainText().strip()
        if not text:
            self.show_error("请输入要翻译的文本")
            return
        self.translate_requested.emit(text)

    def _clear(self) -> None:
        """清空输入和结果。"""
        self._input.clear()
        self._result_text = ""
        self._ui.content_stack.setCurrentWidget(self._ui.hero_page)
        self._result_label.setObjectName("result")
        self._result_label.setText("")
        self._footer_label.setText("")
        self._copy_button.setVisible(False)
        self._result_speak_button.hide()
        self.stop_requested.emit("result")
        self._translate_button.setEnabled(True)
        self._translate_button.setText("翻译")
        self._speak_button.setEnabled(False)
        self._refresh_style()
        self._input.setFocus()

    def _copy_result(self) -> None:
        """复制翻译结果到剪贴板。"""
        if not self._result_text:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._result_text)
            self._copy_button.setText("已复制")
            QTimer.singleShot(1200, lambda: self._copy_button.setText("复制"))

    def _request_speak(self) -> None:
        text = self._input.toPlainText().strip()
        if text:
            self.speak_requested.emit("source", text)

    def _request_result_speak(self) -> None:
        if self._result_text.strip():
            self.speak_requested.emit("result", self._result_text)

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802
        self.stop_requested.emit("")
        super().hideEvent(event)

    def set_speech_active(self, side: str | None) -> None:
        self._speak_button.set_active(side == "source")
        self._result_speak_button.set_active(side == "result")
        if side:
            self._footer_label.setText(self._model if self._result_text else "")

    def show_speech_error(self, message: str) -> None:
        self._ui.content_stack.setCurrentWidget(self._ui.result_page)
        self._footer_label.setText(message)
