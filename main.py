"""入口：初始化日志、单实例检查、Qt 应用与托盘。"""

from __future__ import annotations

import logging
from core.brand import DISPLAY_NAME
import sys
from desktop.paths import log_dir

from PyQt6.QtWidgets import QApplication, QMessageBox

from core.app import TranslatorApp
from core.config import Config
from core.single_instance import SingleInstance
from ui.tray import load_app_icon

LOG_PATH = log_dir() / "fanyi-app.log"


def setup_logging() -> None:
    """同时输出到文件与控制台。"""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(LOG_PATH, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    # pynput 的 debug 日志过于啰嗦
    logging.getLogger("pynput").setLevel(logging.WARNING)


def main() -> int:
    setup_logging()
    logger = logging.getLogger(__name__)

    instance = SingleInstance()
    if "--smoke-test" not in sys.argv and not instance.acquire():
        logger.warning("已有实例正在运行，退出")
        # Qt 尚未初始化，用最小化的 app 弹一次提示
        app = QApplication(sys.argv)
        QMessageBox.information(
            None, DISPLAY_NAME, "程序已在运行，请查看窗口或系统菜单。"
        )
        del app
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName(DISPLAY_NAME)
    app.setWindowIcon(load_app_icon())
    # 关闭设置窗口不应退出程序，靠托盘常驻
    app.setQuitOnLastWindowClosed(False)

    if "--smoke-test" in sys.argv:
        import tempfile
        from pathlib import Path
        from langdetect import detect

        with tempfile.TemporaryDirectory() as folder:
            translator = TranslatorApp(Config(Path(folder) / "smoke.json"))
            translator._runner.start()
            translator._manual_window.show_and_focus()
            app.processEvents()
            if sys.platform != "win32":
                import miniaudio
                from desktop.credentials import backend

                backend()
                from speech.portable import SpeechPlayer
                import asyncio

                async def test_stream():
                    yield bytes(4800)

                player = SpeechPlayer()
                player._open = lambda: miniaudio.PlaybackDevice(
                    nchannels=1, sample_rate=24000, backends=[miniaudio.Backend.NULL]
                )
                asyncio.run(player.play(test_stream()))
            assert detect("This text is written in English.") == "en"
            translator.cleanup()

        return 0

    config = Config()
    translator = TranslatorApp(config)
    translator.shutdown_requested.connect(app.quit)
    app.aboutToQuit.connect(translator.cleanup)
    app.aboutToQuit.connect(instance.release)

    translator.start()
    logger.info("%s 已启动", DISPLAY_NAME)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
