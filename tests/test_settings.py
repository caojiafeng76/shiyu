"""设置窗口样式表测试。"""

from __future__ import annotations

from ui.settings import _build_settings_stylesheet
from ui.theme import DARK, LIGHT


def test_dark_stylesheet_contains_dark_tokens() -> None:
    stylesheet = _build_settings_stylesheet(DARK)
    assert DARK.settings_bg in stylesheet
    assert DARK.settings_field_bg in stylesheet
    assert DARK.settings_hint in stylesheet
    assert "#hintLabel" in stylesheet


def test_light_stylesheet_contains_light_tokens() -> None:
    stylesheet = _build_settings_stylesheet(LIGHT)
    assert LIGHT.settings_bg in stylesheet
    assert LIGHT.settings_field_bg in stylesheet


def test_preview_uses_unsaved_options_and_saves_encrypted(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QApplication, QLineEdit

    from core.config import Config
    from speech.doubao import EN_VOICES, ZH_VOICES
    from ui.settings import SettingsWindow

    monkeypatch.setattr("ui.settings.is_autostart_enabled", lambda: False)
    app = QApplication.instance() or QApplication([])
    config = Config(tmp_path / "config.json")
    window = SettingsWindow(config)
    assert window._speech_key.echoMode() == QLineEdit.EchoMode.Password
    window._speech_key.setText("test-voice-key")
    window._voice_combos["zh"].setCurrentIndex(1)
    window._voice_combos["en"].setCurrentIndex(1)
    window._speed_combo.setCurrentIndex(0)
    previews = []
    window.preview_requested.connect(
        lambda side, text, opts: previews.append((side, text, opts))
    )
    window._previews["en"].click()
    window._previews["zh"].click()
    assert not config.path.exists()
    assert [v[0] for v in previews] == ["en", "zh"]
    opts = previews[0][2]
    assert opts.key == "test-voice-key" and opts.rate == "-50%"
    assert opts.en_voice == EN_VOICES["Tim"] and opts.zh_voice == ZH_VOICES["小何"]
    window.set_speech_active("zh")
    assert window._previews["zh"].text() == "停止"
    window._save()
    assert (
        config.speech_options() == opts
        and "test-voice-key" not in config.path.read_text(encoding="utf-8")
    )
    window._speech_key.clear()
    window._save()
    assert not config.speech_options().key
    window.close()
    app.processEvents()
