"""用真实后台循环验证窗口切换和请求取消，不联网。"""

import asyncio
from threading import Event

from PyQt6.QtWidgets import QApplication

import core.speech as coordinator
from core.async_runner import AsyncRunner
from speech.doubao import SpeechOptions
from ui.manual_translate import ManualTranslateWindow
from ui.popup import TranslationPopup

_APP = QApplication.instance() or QApplication([])


def test_toggle_cancel_and_stale_completion(monkeypatch):
    runner = AsyncRunner()
    runner.start()
    controller = coordinator.SpeechController(runner)
    window = ManualTranslateWindow()
    window._input.setPlainText("test")
    popup = TranslationPopup()
    popup.show_result("Hello", "你好", "model")
    started, closed, second, stopped = Event(), Event(), Event(), Event()
    opts = SpeechOptions("fixture")

    async def stream(text, options):
        try:
            if text == "first":
                started.set()
            else:
                assert closed.is_set()
                second.set()
            await asyncio.sleep(30)
            yield b""
        finally:
            (closed if text == "first" else stopped).set()

    monkeypatch.setattr(controller._service, "stream", stream)
    try:
        controller.toggle(window, "source", "first", opts)
        assert started.wait(2)
        old = controller._generation
        controller.toggle(popup, "result", "second", opts)
        assert second.wait(2)
        assert not window._speak_button.active
        controller._finish(old, "迟到的错误")
        controller.stop(window)
        assert popup._result_speak_button.active
        assert popup._footer_label.text() == "model"
        controller.toggle(popup, "result", "second", opts)
        assert stopped.wait(2)
        assert not popup._result_speak_button.active
        assert controller._future is None
    finally:
        controller.stop()
        runner.stop()
        window.close()
        popup.close()


def test_missing_key_is_local():
    controller = coordinator.SpeechController(AsyncRunner())
    window = ManualTranslateWindow()
    controller.toggle(window, "source", "Hello", SpeechOptions(""))
    assert "豆包" in window._footer_label.text()
    assert not window._speak_button.active
    assert controller._future is None
