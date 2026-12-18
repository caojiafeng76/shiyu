"""翻译结果浮窗：无边框、跟随光标、不抢焦点。"""

from __future__ import annotations

import logging

import sys

if sys.platform == "win32":
    import win32con
    import win32gui
    from pynput import mouse
from PyQt6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor, QGuiApplication, QMouseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ui.speech_button import SpeechButton
from ui.theme import DARK, Theme

logger = logging.getLogger(__name__)

_CURSOR_OFFSET = 16
_SCREEN_MARGIN = 8

_STYLE = """
#container {
    background-color: %(popup_bg)s;
    border: 1px solid %(popup_border)s;
    border-radius: 10px;
}
#source {
    color: %(popup_source)s;
    font-size: %(small)dpx;
}
#result {
    color: %(popup_result)s;
    font-size: %(base)dpx;
    line-height: 150%%;
}
#status {
    color: %(popup_status)s;
    font-size: %(base)dpx;
}
#error {
    color: %(popup_error)s;
    font-size: %(base)dpx;
}
#footer {
    color: %(popup_footer)s;
    font-size: %(tiny)dpx;
}
QPushButton {
    background-color: transparent;
    color: %(popup_button)s;
    border: none;
    padding: 2px 6px;
    font-size: %(tiny)dpx;
}
QPushButton:hover {
    color: %(popup_button_hover)s;
}
#closeButton {
    background-color: transparent;
    color: %(popup_button)s;
    border: none;
    padding: 0;
    font-size: %(base)dpx;
}
#closeButton:hover { color: %(popup_button_hover)s; }
"""


class TranslationPopup(QWidget):
    """
    翻译结果浮窗。

    关键约束：窗口必须带 WS_EX_NOACTIVATE，否则弹出时会抢走前景窗口焦点，
    导致下一次模拟 Ctrl+C 发给了浮窗自己，文本捕获失效。
    """

    _outside_clicked = pyqtSignal(int, int)
    speak_requested = pyqtSignal(str, str)
    stop_requested = pyqtSignal(str)

    def __init__(
        self,
        *,
        width: int = 380,
        font_size: int = 14,
        opacity: float = 0.95,
        auto_close_seconds: int = 8,
    ) -> None:
        super().__init__()
        self._width = width
        self._font_size = font_size
        self._auto_close_ms = max(0, auto_close_seconds) * 1000
        self._result_text = ""
        self._source_text = ""
        self._model = ""
        self._outside_click_listener: mouse.Listener | None = None
        self._drag_offset: QPoint | None = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._theme = DARK
        self.setWindowOpacity(opacity)
        self.setFixedWidth(width)

        self._build_ui()
        self._install_drag_filters()
        self._apply_style()
        self._outside_clicked.connect(self._hide_if_clicked_outside)

        self._close_timer = QTimer(self)
        self._close_timer.setSingleShot(True)
        self._close_timer.timeout.connect(self.hide)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        container = QFrame(self)
        container.setObjectName("container")
        outer.addWidget(container)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 12, 14, 10)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self._source_label = QLabel(container)
        self._source_label.setObjectName("source")
        self._source_label.setWordWrap(True)
        header.addWidget(self._source_label, 1)

        self._speak_button = SpeechButton(container, "朗读原文")
        self._speak_button.clicked.connect(self._speak_source)
        self._speak_button.hide()
        header.addWidget(self._speak_button, 0, Qt.AlignmentFlag.AlignTop)

        self._close_button = QToolButton(container)
        self._close_button.setObjectName("closeButton")
        self._close_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton)
        )
        self._close_button.setFixedSize(24, 24)
        self._close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_button.setAccessibleName("关闭")
        self._close_button.clicked.connect(self.hide)
        header.addWidget(self._close_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self._result_label = QLabel(container)
        self._result_label.setObjectName("result")
        self._result_label.setWordWrap(True)
        self._result_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self._result_label)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        self._footer_label = QLabel(container)
        self._footer_label.setObjectName("footer")
        self._footer_label.setWordWrap(True)
        footer.addWidget(self._footer_label, 1)

        self._copy_button = QPushButton("复制", container)
        self._copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_button.clicked.connect(self._copy_result)
        self._result_speak_button = SpeechButton(container, "朗读译文")
        self._result_speak_button.clicked.connect(self._speak_result)
        self._result_speak_button.hide()
        footer.addWidget(self._result_speak_button)
        footer.addWidget(self._copy_button)
        layout.addLayout(footer)

    def _apply_style(self) -> None:
        theme = self._theme
        self.setStyleSheet(
            _STYLE
            % {
                "popup_bg": theme.popup_bg,
                "popup_border": theme.popup_border,
                "popup_source": theme.popup_source,
                "popup_result": theme.popup_result,
                "popup_status": theme.popup_status,
                "popup_error": theme.popup_error,
                "popup_footer": theme.popup_footer,
                "popup_button": theme.popup_button,
                "popup_button_hover": theme.popup_button_hover,
                "base": self._font_size,
                "small": max(10, self._font_size - 2),
                "tiny": max(9, self._font_size - 4),
            }
        )

    def showEvent(self, event) -> None:  # noqa: N802 (Qt 命名约定)
        """窗口首次创建后打上 NOACTIVATE 标记。"""
        super().showEvent(event)
        self._apply_no_activate()
        self._start_outside_click_listener()

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt 命名约定)
        self._drag_offset = None
        self.stop_requested.emit("")
        self._close_timer.stop()
        self._stop_outside_click_listener()
        super().hideEvent(event)

    def _install_drag_filters(self) -> None:
        self.installEventFilter(self)
        for child in self.findChildren(QWidget):
            child.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if isinstance(event, QMouseEvent):
            if event.type() == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self._drag_offset = (
                        event.globalPosition().toPoint()
                        - self.frameGeometry().topLeft()
                    )
            elif event.type() == QEvent.Type.MouseMove:
                if (
                    self._drag_offset is not None
                    and event.buttons() & Qt.MouseButton.LeftButton
                ):
                    self.move(event.globalPosition().toPoint() - self._drag_offset)
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                if event.button() == Qt.MouseButton.LeftButton:
                    self._drag_offset = None
        return super().eventFilter(watched, event)

    def _start_outside_click_listener(self) -> None:
        if self._outside_click_listener is not None:
            return
        if sys.platform == "darwin" and QGuiApplication.platformName() == "cocoa":
            import AppKit as ak

            def click(_):
                pos = QCursor.pos()
                self._outside_clicked.emit(pos.x(), pos.y())

            self._outside_click_listener = (
                ak.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
                    ak.NSEventMaskLeftMouseDown
                    | ak.NSEventMaskRightMouseDown
                    | ak.NSEventMaskOtherMouseDown,
                    click,
                )
            )
        if sys.platform != "win32":
            return
        self._outside_click_listener = mouse.Listener(on_click=self._on_global_click)
        self._outside_click_listener.daemon = True
        self._outside_click_listener.start()

    def _stop_outside_click_listener(self) -> None:
        if self._outside_click_listener is None:
            return
        if sys.platform == "darwin":
            import AppKit as ak

            ak.NSEvent.removeMonitor_(self._outside_click_listener)
        else:
            self._outside_click_listener.stop()
        self._outside_click_listener = None

    def _on_global_click(
        self, x: int, y: int, button: mouse.Button, pressed: bool
    ) -> None:
        if pressed:
            self._outside_clicked.emit(x, y)

    def _hide_if_clicked_outside(self, x: int, y: int) -> None:
        if self.isVisible() and not self.frameGeometry().contains(QPoint(x, y)):
            self.hide()

    def _apply_no_activate(self) -> None:
        """设置 WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW，防止抢焦点、不进 Alt+Tab。"""
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            win32gui.SetWindowLong(
                hwnd,
                win32con.GWL_EXSTYLE,
                style | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOOLWINDOW,
            )
        except Exception:
            logger.exception("设置 WS_EX_NOACTIVATE 失败")

    # ---- 三种展示状态 ----

    def show_loading(self, source_text: str, anchor: QPoint | None = None) -> None:
        """展示加载中状态。"""
        self._result_text = ""
        self._source_text = source_text
        self._source_label.setText(_truncate(source_text, 90))
        self._result_label.setObjectName("status")
        self._result_label.setText("翻译中…")
        self._footer_label.setText("")
        self._copy_button.setVisible(False)
        self._speak_button.hide()
        self._result_speak_button.hide()
        self.stop_requested.emit("")
        self._refresh_style()
        self._show_at(anchor)
        self._close_timer.stop()

    def show_result(self, source_text: str, translated: str, model: str) -> None:
        """展示翻译结果。"""
        self._result_text = translated
        self._source_text = source_text
        self._source_label.setText(_truncate(source_text, 90))
        self._result_label.setObjectName("result")
        self._result_label.setText(translated)
        self._footer_label.setText(model)
        self._copy_button.setVisible(True)
        self._speak_button.setVisible(bool(source_text.strip()))
        self._model = model
        self._result_speak_button.setVisible(bool(translated.strip()))
        self.stop_requested.emit("")
        self._refresh_style()
        self._resize_to_content()
        if self._auto_close_ms:
            self._close_timer.start(self._auto_close_ms)

    def show_error(self, message: str, anchor: QPoint | None = None) -> None:
        """展示错误提示。"""
        self._result_text = ""
        self._source_text = ""
        self._source_label.setText("")
        self._result_label.setObjectName("error")
        self._result_label.setText(message)
        self._footer_label.setText("")
        self._copy_button.setVisible(False)
        self._speak_button.hide()
        self._result_speak_button.hide()
        self.stop_requested.emit("")
        self._refresh_style()
        if not self.isVisible():
            self._show_at(anchor)
        self._resize_to_content()
        if self._auto_close_ms:
            self._close_timer.start(self._auto_close_ms)

    # ---- 内部工具 ----

    def _refresh_style(self) -> None:
        """objectName 改变后需要重新应用样式表才生效。"""
        self._result_label.style().unpolish(self._result_label)
        self._result_label.style().polish(self._result_label)

    def _resize_to_content(self) -> None:
        # 译文和朗读错误会改变高度，保持最下方的朗读/停止控件在屏幕内。
        self.setFixedWidth(self._width)
        self.adjustSize()
        # QLabel 换行所需的高度会在布局事件后刷新。
        QTimer.singleShot(0, self._fit_to_screen)

    def _fit_to_screen(self) -> None:
        if self.isVisible():
            area = self.screen().availableGeometry()
            height = self.layout().totalHeightForWidth(self._width)
            if height > 0:
                self.resize(
                    self._width, min(height, area.height() - 2 * _SCREEN_MARGIN)
                )
            bottom = area.bottom() - _SCREEN_MARGIN
            if self.frameGeometry().bottom() > bottom:
                self.move(
                    self.x(),
                    max(area.top() + _SCREEN_MARGIN, bottom - self.height() + 1),
                )

    def _show_at(self, anchor: QPoint | None) -> None:
        """在光标（或指定坐标）附近显示，自动避开屏幕边缘。"""
        self.adjustSize()
        pos = anchor if anchor is not None else QCursor.pos()
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        available = screen.availableGeometry()

        x = pos.x() + _CURSOR_OFFSET
        y = pos.y() + _CURSOR_OFFSET
        w = self.width()
        h = max(self.height(), 80)

        # 右侧/下方空间不足时翻转到另一侧
        if x + w + _SCREEN_MARGIN > available.right():
            x = pos.x() - w - _CURSOR_OFFSET
        if y + h + _SCREEN_MARGIN > available.bottom():
            y = pos.y() - h - _CURSOR_OFFSET

        x = max(
            available.left() + _SCREEN_MARGIN,
            min(x, available.right() - w - _SCREEN_MARGIN),
        )
        y = max(
            available.top() + _SCREEN_MARGIN,
            min(y, available.bottom() - h - _SCREEN_MARGIN),
        )

        self.move(x, y)
        self.show()
        self.raise_()

    def _copy_result(self) -> None:
        if not self._result_text:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._result_text)
            self._copy_button.setText("已复制")
            QTimer.singleShot(1200, lambda: self._copy_button.setText("复制"))

    def _speak_source(self) -> None:
        if self._source_text.strip():
            self.speak_requested.emit("source", self._source_text)

    def _speak_result(self) -> None:
        if self._result_text.strip():
            self.speak_requested.emit("result", self._result_text)

    def set_speech_active(self, side: str | None) -> None:
        self._speak_button.set_active(side == "source")
        self._result_speak_button.set_active(side == "result")
        if side:
            self._close_timer.stop()
            self._footer_label.setText(self._model)
        elif self.isVisible() and self._auto_close_ms:
            self._close_timer.start(self._auto_close_ms)

    def show_speech_error(self, message: str) -> None:
        self._footer_label.setText(message)
        self._resize_to_content()
        if self.isVisible() and self._auto_close_ms:
            self._close_timer.start(self._auto_close_ms)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def apply_settings(
        self, *, width: int, font_size: int, opacity: float, auto_close_seconds: int
    ) -> None:
        """设置变更后热更新外观。"""
        self._width = width
        self._font_size = font_size
        self._auto_close_ms = max(0, auto_close_seconds) * 1000
        self.setFixedWidth(width)
        self.setWindowOpacity(opacity)
        self._apply_style()

    def apply_theme(self, theme: Theme) -> None:
        """跟随系统主题切换。"""
        self._theme = theme
        self._apply_style()


def _truncate(text: str, limit: int) -> str:
    single_line = " ".join(text.split())
    return single_line if len(single_line) <= limit else single_line[:limit] + "…"
