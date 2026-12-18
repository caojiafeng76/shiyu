"""系统托盘：图标、右键菜单、气泡提示。"""

from __future__ import annotations

import logging
from core.brand import DISPLAY_NAME
import sys
from pathlib import Path

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

logger = logging.getLogger(__name__)


def _get_icon_path() -> Path:
    """返回图标路径，开发环境和 PyInstaller 打包后均可用。"""
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "assets" / "icon.ico"


_ICON_PATH = _get_icon_path()


def _fallback_icon() -> QIcon:
    """assets/icon.ico 缺失时，程序内绘制一个简单的占位图标。"""
    pixmap = QPixmap(64, 64)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#3b82f6"))
    painter.setPen(QColor("#1d4ed8"))
    painter.drawRoundedRect(4, 4, 56, 56, 14, 14)
    painter.setPen(QColor("#ffffff"))
    font = painter.font()
    font.setPointSize(30)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), 0x0084, "译")  # AlignCenter
    painter.end()
    return QIcon(pixmap)


def load_app_icon() -> QIcon:
    """加载应用图标，缺失时回退到内置绘制。"""
    if _ICON_PATH.exists():
        icon = QIcon(str(_ICON_PATH))
        if not icon.isNull():
            return icon
    return _fallback_icon()


class TrayIcon(QSystemTrayIcon):
    """托盘图标。菜单项通过信号对外暴露。"""

    settings_requested = pyqtSignal()
    quit_requested = pyqtSignal()
    toggle_enabled = pyqtSignal(bool)
    manual_translate_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(load_app_icon())
        self.setToolTip(f"{DISPLAY_NAME} · 划词翻译与朗读")
        self._build_menu()
        self.activated.connect(self._on_activated)

    def _build_menu(self) -> None:
        menu = QMenu()

        self._enabled_action = QAction("启用划词翻译", menu)
        self._enabled_action.setCheckable(True)
        self._enabled_action.setChecked(True)
        self._enabled_action.toggled.connect(self.toggle_enabled.emit)
        menu.addAction(self._enabled_action)

        manual_action = QAction("手动翻译…", menu)
        manual_action.triggered.connect(self.manual_translate_requested.emit)
        menu.addAction(manual_action)

        menu.addSeparator()

        settings_action = QAction("设置…", menu)
        settings_action.triggered.connect(self.settings_requested.emit)
        menu.addAction(settings_action)

        menu.addSeparator()

        quit_action = QAction("退出", menu)
        quit_action.triggered.connect(self.quit_requested.emit)
        menu.addAction(quit_action)

        self.setContextMenu(menu)
        self._menu = menu

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """双击托盘图标打开设置。"""
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.settings_requested.emit()

    def notify(self, title: str, message: str, *, warning: bool = False) -> None:
        """弹出系统气泡提示。"""
        icon = (
            QSystemTrayIcon.MessageIcon.Warning
            if warning
            else QSystemTrayIcon.MessageIcon.Information
        )
        self.showMessage(title, message, icon, 4000)

    def set_enabled_state(self, enabled: bool) -> None:
        """同步菜单勾选状态，不触发 toggled 信号。"""
        self._enabled_action.blockSignals(True)
        self._enabled_action.setChecked(enabled)
        self._enabled_action.blockSignals(False)
