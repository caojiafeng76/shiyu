"""核心协调器：串联鼠标钩子 → 文本捕获 → 翻译 → 浮窗展示。"""

from __future__ import annotations

import logging
from core.brand import DISPLAY_NAME
from functools import partial

from PyQt6.QtCore import QObject, QPoint, QTimer, pyqtSignal

import sys
from PyQt6.QtWidgets import QApplication, QPushButton
from desktop import capture_selected_text, create_hook
from core.async_runner import AsyncRunner
from core.config import Config
from core.speech import SpeechController
from core.theme import ThemeWatcher
from translate.base import TranslateError, TranslateResult
from translate.deepseek import DeepSeekProvider
from ui.manual_translate import ManualTranslateWindow
from ui.popup import TranslationPopup
from ui.settings import SettingsWindow
from ui.theme import Theme
from ui.tray import TrayIcon

logger = logging.getLogger(__name__)

# 中键按下后延迟多久再发 Ctrl+C，给前景窗口留出处理中键事件的时间
_CAPTURE_DELAY_MS = 60


class TranslatorApp(QObject):
    """
    应用主控。

    线程边界：
      - 鼠标钩子回调运行在 pynput 线程 → 通过 _middle_clicked 信号切回主线程
      - 翻译请求投递到 AsyncRunner 线程 → 通过 _translated/_failed 信号切回主线程
      - 所有 UI 操作只在主线程发生
    """

    _middle_clicked = pyqtSignal(int, int)
    _translated = pyqtSignal(object)
    _failed = pyqtSignal(str)

    def __init__(self, config: Config) -> None:
        super().__init__()
        self._config = config
        self._enabled = True
        self._in_flight = False

        self._runner = AsyncRunner()
        self._provider = self._build_provider()
        self._speech = SpeechController(self._runner)

        self._popup = TranslationPopup(
            width=int(config.get("popup.width", 380)),
            font_size=int(config.get("popup.font_size", 14)),
            opacity=float(config.get("popup.opacity", 0.95)),
            auto_close_seconds=int(config.get("popup.auto_close_seconds", 8)),
        )
        self._settings_window = SettingsWindow(config)
        self._manual_window = ManualTranslateWindow(
            font_size=int(config.get("popup.font_size", 14)),
        )
        self._manual_window.set_target_language(self._config.target_language)
        self._result_sink: TranslationPopup | ManualTranslateWindow | None = None
        self._tray = TrayIcon()
        self._hook = create_hook(self)
        self._has_tray = self._tray.isSystemTrayAvailable()
        if not self._has_tray:
            menu = QPushButton(f"{DISPLAY_NAME} 菜单 · 设置和退出", self._manual_window)
            menu.setMenu(self._tray.contextMenu())
            self._manual_window.layout().addWidget(menu)
            self._manual_window.installEventFilter(self)

        self._wire_signals()

        # 主题监听必须在信号连接之后创建：其构造时会立即广播当前主题
        self._theme_watcher = ThemeWatcher(self)
        self._theme_watcher.theme_changed.connect(self._apply_theme)
        self._apply_theme(self._theme_watcher.current)

    def eventFilter(self, obj, event):
        if obj is self._manual_window and event.type() == event.Type.Close:
            QApplication.quit()
        return super().eventFilter(obj, event)

    def guide(self, message):
        if not self._settings_window.isVisible():
            self._settings_window.show_and_focus()
        self._settings_window._hint_label.setText(message)

    # ---- 初始化 ----

    def _build_provider(self) -> DeepSeekProvider:
        return DeepSeekProvider(api_key=self._config.api_key, model=self._config.model)

    def _wire_signals(self) -> None:
        self._middle_clicked.connect(self._handle_middle_click)
        self._translated.connect(self._show_result)
        self._failed.connect(self._show_error)

        self._tray.settings_requested.connect(self._settings_window.show_and_focus)
        self._tray.quit_requested.connect(self.shutdown_requested)
        self._tray.toggle_enabled.connect(self._set_enabled)
        self._tray.manual_translate_requested.connect(
            self._manual_window.show_and_focus
        )
        self._settings_window.settings_saved.connect(self._on_settings_saved)
        self._manual_window.translate_requested.connect(self._handle_manual_translate)
        for window in (self._popup, self._manual_window):
            window.speak_requested.connect(partial(self._on_speak, window))
            window.stop_requested.connect(partial(self._speech.stop, window))
        self._settings_window.preview_requested.connect(
            partial(self._speech.toggle, self._settings_window)
        )
        self._settings_window.stop_requested.connect(
            partial(self._speech.stop, self._settings_window)
        )

    shutdown_requested = pyqtSignal()

    def _apply_theme(self, theme: Theme) -> None:
        """系统主题变化时同步所有窗口。"""
        self._popup.apply_theme(theme)
        self._manual_window.apply_theme(theme)
        self._settings_window.apply_theme(theme)

    def start(self) -> None:
        """启动后台线程与托盘。"""
        self._runner.start()
        if self._has_tray:
            self._tray.show()
        else:
            self._manual_window.show_and_focus()
        if self._hook.start() is False and sys.platform == "darwin":
            self.guide("划词需授权辅助功能和输入监控，授权后重启应用。也可先手动翻译。")
        elif not self._config.is_ready():
            self.guide("请填写 DeepSeek API Key。朗读可在豆包朗读页单独配置。")

    # ---- 钩子 → 主线程 ----

    def _on_hook_fired(self, x: int, y: int) -> None:
        """运行在 pynput 线程。只做信号转发，不碰 UI。"""
        self._middle_clicked.emit(x, y)

    def _handle_middle_click(self, x: int, y: int) -> None:
        """主线程处理中键触发。"""
        if not self._enabled:
            return
        if self._in_flight:
            logger.debug("上一次翻译尚未完成，忽略本次触发")
            return
        if not self._config.is_ready():
            self._popup.show_error("未配置 API Key，请在设置中填写", QPoint(x, y))
            return

        # 延迟发 Ctrl+C：中键事件刚发生时前景窗口可能还在处理它（如浏览器的自动滚动）
        QTimer.singleShot(_CAPTURE_DELAY_MS, lambda: self._capture_and_translate(x, y))

    def _handle_manual_translate(self, text: str) -> None:
        """手动翻译窗口提交文本。"""
        if not self._config.is_ready():
            self._manual_window.show_error("未配置 API Key，请在设置中填写")
            return
        if self._in_flight:
            self._manual_window.show_error("上一翻译请求尚未完成，请稍候重试")
            return
        stripped = text.strip()
        if not stripped:
            self._manual_window.show_error("请输入要翻译的文本")
            return

        self._in_flight = True
        self._result_sink = self._manual_window
        self._manual_window.show_loading()
        self._submit_translation(stripped)

    def _on_speak(
        self, view: TranslationPopup | ManualTranslateWindow, side: str, text: str
    ) -> None:
        self._speech.toggle(view, side, text, self._config.speech_options())

    def _capture_and_translate(self, x: int, y: int) -> None:
        if not self._enabled or self._in_flight:
            return
        text = capture_selected_text()
        if not text:
            self._popup.show_error("没有捕获到选中文本", QPoint(x, y))
            return

        self._in_flight = True
        self._popup.show_loading(text, QPoint(x, y))
        self._submit_translation(text)

    # ---- 翻译请求 ----

    def _submit_translation(self, text: str) -> None:
        target = self._config.target_language

        async def task() -> None:
            try:
                result = await self._provider.translate(text, target)
            except TranslateError as exc:
                self._failed.emit(exc.message)
            except Exception:
                logger.exception("翻译过程发生未预期异常")
                self._failed.emit("翻译失败，请查看日志")
            else:
                self._translated.emit(result)

        try:
            self._runner.submit(task())
        except RuntimeError as exc:
            logger.error("翻译任务投递失败：%s", exc)
            self._in_flight = False
            sink, self._result_sink = self._result_sink, None
            if sink is not None:
                sink.show_error("内部错误：事件循环未运行")
            else:
                self._popup.show_error("内部错误：事件循环未运行")

    def _show_result(self, result: object) -> None:
        self._in_flight = False
        sink, self._result_sink = self._result_sink, None
        if sink is self._manual_window:
            if isinstance(result, TranslateResult):
                sink.show_result(result.translated_text, result.model)
        elif isinstance(result, TranslateResult):
            self._popup.show_result(
                result.source_text, result.translated_text, result.model
            )

    def _show_error(self, message: str) -> None:
        self._in_flight = False
        sink, self._result_sink = self._result_sink, None
        if sink is not None:
            sink.show_error(message)
        else:
            self._popup.show_error(message)

    # ---- 设置与状态 ----

    def _set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self._hook.set_paused(not enabled)
        self._tray.set_enabled_state(enabled)
        if not enabled:
            self._popup.hide()

    def _on_settings_saved(self) -> None:
        """设置保存后重建 Provider 并热更新浮窗外观。"""
        old_provider = self._provider
        self._provider = self._build_provider()
        try:
            self._runner.submit(old_provider.close())
        except RuntimeError:
            pass

        self._popup.apply_settings(
            width=int(self._config.get("popup.width", 380)),
            font_size=int(self._config.get("popup.font_size", 14)),
            opacity=float(self._config.get("popup.opacity", 0.95)),
            auto_close_seconds=int(self._config.get("popup.auto_close_seconds", 8)),
        )
        self._hook.set_long_press_ms(int(self._config.get("hook.long_press_ms", 500)))
        self._speech.stop()
        self._manual_window.set_target_language(self._config.target_language)
        self._manual_window.set_font_size(int(self._config.get("popup.font_size", 14)))
        self._tray.notify("设置已保存", "新配置已生效。")

    # ---- 退出清理 ----

    def cleanup(self) -> None:
        """退出前释放钩子、关闭 HTTP 连接、停掉事件循环。"""
        self._theme_watcher.shutdown()
        self._hook.stop()
        self._popup.hide()
        self._manual_window.hide()
        self._speech.stop()
        try:
            self._runner.run_sync(self._provider.close(), timeout=3)
        except Exception:
            logger.debug("关闭 HTTP 客户端时出错，忽略")
        self._runner.stop()
        self._tray.hide()
        logger.info("清理完成")
