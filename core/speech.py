"""协调所有窗口的朗读，切换时取消旧任务并隔离迟到的回调。"""

from __future__ import annotations

import asyncio
import logging
from concurrent.futures import Future
from contextlib import aclosing
from typing import Protocol

from PyQt6.QtCore import QObject, pyqtSignal

from core.async_runner import AsyncRunner
from speech.doubao import DoubaoTtsService, SpeechError, SpeechOptions
import sys

if sys.platform == "win32":
    from speech.player import SpeechPlayer
else:
    from speech.portable import SpeechPlayer

logger = logging.getLogger(__name__)


class SpeechView(Protocol):
    def set_speech_active(self, side: str | None) -> None: ...
    def show_speech_error(self, message: str) -> None: ...


class SpeechController(QObject):
    _done = pyqtSignal(int, str)

    def __init__(self, runner: AsyncRunner) -> None:
        super().__init__()
        self._runner = runner
        self._service = DoubaoTtsService()
        self._lock = asyncio.Lock()
        self._future: Future | None = None
        self._view: SpeechView | None = None
        self._side = ""
        self._generation = 0
        self._done.connect(self._finish)

    def toggle(
        self, view: SpeechView, side: str, text: str, options: SpeechOptions
    ) -> None:
        same = self._view is view and self._side == side
        self.stop()
        if same or not text.strip():
            return
        if not options.key.strip():
            view.show_speech_error("请在设置中填写豆包语音 API Key")
            return
        self._view, self._side = view, side
        view.set_speech_active(side)
        try:
            self._future = self._runner.submit(
                self._play(self._generation, text, options)
            )
        except RuntimeError:
            self._finish(self._generation, "朗读服务尚未启动")

    async def _play(self, generation: int, text: str, options: SpeechOptions) -> None:
        message = ""
        try:
            async with self._lock:
                async with aclosing(self._service.stream(text, options)) as audio:
                    await SpeechPlayer().play(audio)
        except SpeechError as exc:
            message = str(exc)
        except Exception as exc:
            logger.error("朗读异常 %s", type(exc).__name__)
            message = "朗读失败，请重试"
        self._done.emit(generation, message)

    def stop(self, view: SpeechView | None = None, side: str = "") -> None:
        if (view is not None and view is not self._view) or (
            side and side != self._side
        ):
            return
        self._generation += 1
        if self._future is not None:
            self._future.cancel()
            self._future = None
        current, self._view = self._view, None
        if current is not None:
            current.set_speech_active(None)

    def _finish(self, generation: int, message: str) -> None:
        if generation != self._generation:
            return
        view = self._view
        self.stop()
        if view is not None and message:
            view.show_speech_error(message)
