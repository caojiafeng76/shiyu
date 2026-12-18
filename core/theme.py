"""系统主题检测与监听：跟随系统深浅色。"""

from __future__ import annotations

import logging
import sys

if sys.platform == "win32":
    import winreg
    from ctypes import wintypes
    import win32con
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtCore import Qt
from PyQt6.QtCore import (
    QAbstractNativeEventFilter,
    QCoreApplication,
    QObject,
    QTimer,
    pyqtSignal,
)

from ui.theme import theme_for_mode

logger = logging.getLogger(__name__)

_THEME_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_APPS_LIGHT = "AppsUseLightTheme"
_POLL_INTERVAL_MS = 30_000


def is_dark_mode() -> bool:
    """读取系统应用主题，返回是否为深色。读取失败时回退浅色。"""
    if sys.platform != "win32":
        return (
            bool(QGuiApplication.instance())
            and QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        )
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _THEME_KEY) as key:
            value, _ = winreg.QueryValueEx(key, _APPS_LIGHT)
            return int(value) == 0
    except OSError:
        logger.debug("读取系统主题注册表失败，回退浅色模式")
        return False


class _ThemeFilter(QAbstractNativeEventFilter):
    """拦截 Windows 的 WM_SETTINGCHANGE 广播，转发给 watcher。"""

    def __init__(self, watcher: ThemeWatcher) -> None:
        super().__init__()
        self._watcher = watcher

    def nativeEventFilter(self, eventType, message) -> tuple[bool, int]:  # noqa: N802
        try:
            if eventType == b"windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == win32con.WM_SETTINGCHANGE:
                    self._watcher._refresh()
        except Exception:
            logger.exception("处理 WM_SETTINGCHANGE 时出错")
        return False, 0


class ThemeWatcher(QObject):
    """监听系统主题变化，变化时发出 theme_changed 信号（携带 Theme 实例）。"""

    theme_changed = pyqtSignal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._current = theme_for_mode(is_dark_mode())
        self._filter = _ThemeFilter(self)
        app = QCoreApplication.instance()
        if app is not None and sys.platform != "win32":
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._refresh)
        elif app is not None:
            app.installNativeEventFilter(self._filter)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(_POLL_INTERVAL_MS)
        self._poll_timer.timeout.connect(self._refresh)
        self._poll_timer.start()
        # 启动即广播当前主题，保证各窗口初始主题正确
        self.theme_changed.emit(self._current)

    @property
    def current(self):
        return self._current

    def _refresh(self) -> None:
        theme = theme_for_mode(is_dark_mode())
        if theme is not self._current:
            self._current = theme
            self.theme_changed.emit(theme)

    def shutdown(self) -> None:
        """移除原生事件过滤器并停止轮询。"""
        self._poll_timer.stop()
        app = QCoreApplication.instance()
        if app is not None and sys.platform != "win32":
            QGuiApplication.styleHints().colorSchemeChanged.disconnect(self._refresh)
        elif app is not None:
            app.removeNativeEventFilter(self._filter)
