"""在空白配置下记录双主题界面，所有文字和翻译结果均为样例。"""

import argparse
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtWidgets import QApplication, QTabWidget

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui.theme import THEMES
from ui.manual_translate import ManualTranslateWindow
from ui.settings import SettingsWindow
from ui.popup import TranslationPopup
from core.config import Config


def capture(folder, states):
    folder.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    manual = ManualTranslateWindow()
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch("ui.settings.is_autostart_enabled", return_value=False),
        patch.object(TranslationPopup, "_start_outside_click_listener"),
    ):
        settings = SettingsWindow(Config(Path(tmp) / "blank.json"))
        popup = TranslationPopup(auto_close_seconds=0)
        for theme in THEMES.values():

            def save(window, state):
                app.processEvents()
                if "all" in states or state in states:
                    path = folder / f"{theme.name}-{state}.png"
                    if not window.grab().save(str(path)):
                        raise RuntimeError(path)

            for w in (manual, settings, popup):
                w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
                w.apply_theme(theme)
            manual.show()
            manual.activateWindow()
            manual._clear()
            manual._translate_button.setFocus()
            save(manual, "default")
            source = "The tide is coming in. Let's head back before sunset."
            result = "涨潮了，我们赶在日落前回去吧。"
            manual._input.setFocus()
            manual._input.setPlainText(source)
            save(manual, "focus")
            manual.show_loading()
            save(manual, "loading")
            manual.show_result(result, "deepseek-chat")
            save(manual, "result")
            manual.set_speech_active("result")
            save(manual, "speaking")
            manual.set_speech_active(None)
            manual.show_error("网络连接超时，请稍后重试")
            save(manual, "error")
            manual.hide()
            settings.show()
            for index, state in enumerate(("settings", "voice")):
                settings.findChild(QTabWidget).setCurrentIndex(index)
                save(settings, state)
            settings.hide()
            popup.show_loading(source, QPoint(40, 40))
            popup.show_result(source, result, "deepseek-chat")
            save(popup, "popup")
            popup.hide()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--states", default=["all"], nargs="+")
    args = parser.parse_args()
    capture(args.output_dir, args.states)
