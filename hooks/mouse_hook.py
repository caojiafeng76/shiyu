"""全局鼠标中键监听：在独立线程运行 pynput 监听器，检测到中键按下时回调。"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from threading import Timer

from pynput import mouse

logger = logging.getLogger(__name__)

# 连续触发的最小间隔，避免误双击导致重复请求
_DEBOUNCE_SECONDS = 0.4
_LONG_PRESS_DEFAULT_MS = 500


class MiddleClickHook:
    """
    监听全局鼠标中键。

    pynput 的监听器是阻塞式的，内部自带线程，start() 后立即返回。
    回调运行在监听线程上，必须尽快返回，不能做耗时操作或直接碰 Qt UI。
    """

    def __init__(
        self,
        on_middle_click: Callable[[int, int], None],
        long_press_ms: int = _LONG_PRESS_DEFAULT_MS,
    ) -> None:
        self._callback = on_middle_click
        self._long_press_seconds = long_press_ms / 1000.0
        self._listener: mouse.Listener | None = None
        self._press_timer: Timer | None = None
        self._last_fired = 0.0
        self._paused = False

    def start(self) -> None:
        """启动监听。重复调用无副作用。"""
        if self._listener is not None:
            return
        self._listener = mouse.Listener(on_click=self._on_click)
        self._listener.daemon = True
        self._listener.start()
        logger.info("鼠标中键监听已启动")

    def stop(self) -> None:
        """停止监听并释放钩子。"""
        self._cancel_pending_press()
        if self._listener is None:
            return
        self._listener.stop()
        self._listener = None
        logger.info("鼠标中键监听已停止")

    def set_paused(self, paused: bool) -> None:
        """临时暂停/恢复触发，不销毁底层钩子。"""
        self._paused = paused
        if paused:
            self._cancel_pending_press()
        logger.debug("监听暂停状态：%s", paused)

    def set_long_press_ms(self, ms: int) -> None:
        """运行时更新长按阈值（毫秒），下一次按下中键时生效。"""
        self._long_press_seconds = ms / 1000.0

    @property
    def is_running(self) -> bool:
        return self._listener is not None and self._listener.running

    def _on_click(self, x: int, y: int, button: mouse.Button, pressed: bool) -> None:
        """pynput 回调：中键持续按下达到长按阈值后才触发。"""
        if button != mouse.Button.middle:
            return

        if not pressed:
            self._cancel_pending_press()
            return

        if self._paused:
            return

        self._cancel_pending_press()
        timer = Timer(self._long_press_seconds, self._fire_long_press, args=(x, y))
        timer.daemon = True
        self._press_timer = timer
        timer.start()

    def _cancel_pending_press(self) -> None:
        if self._press_timer is None:
            return
        self._press_timer.cancel()
        self._press_timer = None

    def _fire_long_press(self, x: int, y: int) -> None:
        self._press_timer = None
        if self._paused:
            return

        now = time.monotonic()
        if now - self._last_fired < _DEBOUNCE_SECONDS:
            logger.debug("触发过快，已忽略")
            return
        self._last_fired = now

        try:
            self._callback(x, y)
        except Exception:
            # 回调抛异常会让 pynput 静默终止监听线程，必须吞掉并记录
            logger.exception("中键回调执行失败")
