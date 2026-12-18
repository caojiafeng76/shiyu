"""设置窗口：API Key、模型、目标语言、浮窗外观、开机自启。"""

from __future__ import annotations

import logging
from core.brand import DISPLAY_NAME
from copy import deepcopy

import sys
import subprocess
from desktop.credentials import CredentialError
from desktop import shortcut
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QHideEvent, QPainter, QPen
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.autostart import is_autostart_enabled, set_autostart
from core.config import Config
from speech.doubao import EN_VOICES, ZH_VOICES, SpeechOptions
from ui.glass import GlassPanel, controls, paint_canvas
from ui.theme import DARK, Theme

logger = logging.getLogger(__name__)

_MODELS = ["deepseek-chat", "deepseek-reasoner"]
_LANGUAGES = ["简体中文", "繁體中文", "English", "日本語", "한국어"]
_LONG_PRESS_OPTIONS = [("200 ms", 200), ("300 ms", 300), ("500 ms", 500)]
_SPEED_OPTIONS = [
    ("0.5x（很慢）", "-50%"),
    ("0.75x（较慢）", "-25%"),
    ("1.0x（正常）", "+0%"),
    ("1.25x（较快）", "+25%"),
    ("1.5x（很快）", "+50%"),
    ("2.0x（极快）", "+100%"),
]


def _build_settings_stylesheet(theme: Theme) -> str:
    """生成设置窗口样式表。"""
    t = theme
    return (
        controls(t)
        + f"""
    QLabel,QCheckBox {{color:{t.ink};font-size:13px;background:transparent;}}
    QTabWidget::pane {{border: none; background:transparent;}}
    QTabBar::tab {{
        color: {t.ink}; background:{t.glass}; padding:8px 18px;
        border-radius:12px; margin: 0 3px 6px 3px; font-size:13px;
    }}
    QTabBar::tab:selected {{color:{t.on_accent};background:{t.accent};font-weight:600;}}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background:{t.field};color:{t.ink};border:1px solid {t.line};
        border-radius:8px;padding:5px 9px;font-size:13px;
        selection-background-color:{t.selection}; selection-color:{t.ink};
    }}
    QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus {{
        border:1px solid {t.accent};
    }}
    QComboBox::drop-down {{border: none;width: 24px;}}
    QSpinBox::up-button, QDoubleSpinBox::up-button,
    QSpinBox::down-button, QDoubleSpinBox::down-button {{border:none;width:20px;}}
    QComboBox QAbstractItemView {{
        background:{t.menu};color:{t.ink};
        selection-background-color:{t.accent};selection-color:{t.on_accent};
    }}
    #hintLabel {{color:{t.muted};font-size:12px;}}
    #message {{color:{t.danger};font-size:12px;}}
    """
    )


def _chevron(widget, offset, direction):
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(widget.width() - 13, widget.height() // 2 + offset)
    painter.setPen(
        QPen(
            widget.palette().text().color(),
            1.5,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
        )
    )
    painter.drawLine(-3, -direction, 0, 2 * direction)
    painter.drawLine(0, 2 * direction, 3, -direction)
    painter.end()


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        _chevron(self, 0, 1)


class SpinArrows:
    def paintEvent(self, event):
        super().paintEvent(event)
        _chevron(self, -5, -1)
        _chevron(self, 5, 1)


class IntegerField(SpinArrows, QSpinBox):
    pass


class DecimalField(SpinArrows, QDoubleSpinBox):
    pass


class SettingsWindow(QWidget):
    """设置界面。保存后发出 settings_saved 信号。"""

    settings_saved = pyqtSignal()
    preview_requested = pyqtSignal(str, str, object)
    stop_requested = pyqtSignal()

    def __init__(self, config: Config) -> None:
        super().__init__()
        self._config = config
        self._theme = DARK

        self.setWindowTitle(f"{DISPLAY_NAME} · 设置")
        self.setMinimumWidth(440)
        self._build_ui()
        self._apply_style()
        self._load_values()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 16, 14, 16)
        layout.setSpacing(7)

        tabs = QTabWidget(self)
        general = GlassPanel(tabs, "general")
        voice = GlassPanel(tabs, "voice")
        self._panels = (general, voice)
        tabs.addTab(general, "翻译与外观")
        tabs.addTab(voice, "豆包朗读")
        tabs.currentChanged.connect(lambda: self.stop_requested.emit())
        layout.addWidget(tabs)
        form = QFormLayout(general)
        form.setContentsMargins(19, 19, 19, 20)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self._api_key_input = QLineEdit(self)
        self._api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_input.setPlaceholderText("sk-...")
        form.addRow("DeepSeek API Key", self._api_key_input)

        self._model_combo = Choice(self)
        self._model_combo.addItems(_MODELS)
        form.addRow("模型", self._model_combo)

        self._language_combo = Choice(self)
        self._language_combo.addItems(_LANGUAGES)
        self._language_combo.setEditable(True)
        form.addRow("目标语言", self._language_combo)

        self._long_press_combo = Choice(self)
        for label, ms in _LONG_PRESS_OPTIONS:
            self._long_press_combo.addItem(label, ms)
        if sys.platform != "linux":
            form.addRow("中键长按时长", self._long_press_combo)
        else:
            self._long_press_combo.hide()
        if sys.platform != "win32":
            self._shortcut = QLineEdit(self)
            self._shortcut.setToolTip(
                "Ctrl、Alt、Shift 至少两个，加一个英文字母。Mac 上对应 Control、Option、Shift。"
            )
            form.addRow("划词快捷键", self._shortcut)
            guide = QPushButton(
                "授权辅助功能和输入监控"
                if sys.platform == "darwin"
                else "启用 GNOME 扩展"
            )
            guide.clicked.connect(self._setup_desktop)
            form.addRow("", guide)

        speech_form = QFormLayout(voice)
        speech_form.setContentsMargins(19, 19, 19, 20)
        speech_form.setSpacing(12)
        self._speech_key = QLineEdit(voice)
        self._speech_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._speech_key.setPlaceholderText("火山引擎豆包语音 API Key")
        speech_form.addRow("语音 API Key", self._speech_key)
        self._voice_combos: dict[str, QComboBox] = {}
        self._previews: dict[str, QPushButton] = {}
        for lang, label, voices in (
            ("zh", "中文", ZH_VOICES),
            ("en", "英文", EN_VOICES),
        ):
            row = QHBoxLayout()
            combo = Choice(voice)
            for name, speaker in voices.items():
                combo.addItem(name, speaker)
            row.addWidget(combo, 1)
            preview = QPushButton("试听", voice)
            preview.setAccessibleName("试听" + label)
            preview.clicked.connect(lambda _, code=lang: self._preview(code))
            row.addWidget(preview)
            self._voice_combos[lang] = combo
            self._previews[lang] = preview
            speech_form.addRow(label + "音色", row)
        self._speed_combo = Choice(voice)
        for label, rate in _SPEED_OPTIONS:
            self._speed_combo.addItem(label, rate)
        speech_form.addRow("朗读速度", self._speed_combo)
        info = QLabel(
            "请开通豆包语音合成 2.0。试听使用当前填写的设置。朗读和试听会将文本发送至火山引擎，可能消耗额度。",
            voice,
        )
        info.setWordWrap(True)
        info.setObjectName("hintLabel")
        speech_form.addRow(info)

        self._width_spin = IntegerField(self)
        self._width_spin.setRange(240, 900)
        self._width_spin.setSingleStep(20)
        self._width_spin.setSuffix(" px")
        form.addRow("浮窗宽度", self._width_spin)

        self._font_spin = IntegerField(self)
        self._font_spin.setRange(10, 28)
        self._font_spin.setSuffix(" px")
        form.addRow("字号", self._font_spin)

        self._opacity_spin = DecimalField(self)
        self._opacity_spin.setRange(0.5, 1.0)
        self._opacity_spin.setSingleStep(0.05)
        self._opacity_spin.setDecimals(2)
        form.addRow("不透明度", self._opacity_spin)

        self._auto_close_spin = IntegerField(self)
        self._auto_close_spin.setRange(0, 60)
        self._auto_close_spin.setSuffix(" 秒（0 表示不自动关闭）")
        form.addRow("自动关闭", self._auto_close_spin)

        self._autostart_check = QCheckBox("开机自动启动", self)
        form.addRow("", self._autostart_check)

        self._hint_label = QLabel(self)
        self._hint_label.setObjectName("message")
        self._hint_label.setWordWrap(True)

        layout.addWidget(self._hint_label)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("取消", self)
        cancel.clicked.connect(self.close)
        buttons.addWidget(cancel)
        save = QPushButton("保存", self)
        save.setDefault(True)
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _load_values(self) -> None:
        cfg = self._config
        if sys.platform != "win32":
            self._shortcut.setText(
                cfg.get("hook.shortcut")
                .replace("Ctrl", "Control")
                .replace("Alt", "Option")
                if sys.platform == "darwin"
                else cfg.get("hook.shortcut")
            )
        self._api_key_input.setText(cfg.api_key)
        self._model_combo.setCurrentText(cfg.model)
        self._language_combo.setCurrentText(cfg.target_language)
        self._width_spin.setValue(int(cfg.get("popup.width", 380)))
        self._font_spin.setValue(int(cfg.get("popup.font_size", 14)))
        self._opacity_spin.setValue(float(cfg.get("popup.opacity", 0.95)))
        self._auto_close_spin.setValue(int(cfg.get("popup.auto_close_seconds", 8)))
        ms = int(cfg.get("hook.long_press_ms", 500))
        index = self._long_press_combo.findData(ms)
        if index < 0:
            index = self._long_press_combo.findData(500)
        self._long_press_combo.setCurrentIndex(index)
        self._hint_label.clear()
        if cfg.vault_locked:
            self._hint_label.setText("请解锁系统凭证库并重新打开设置。")
        opts = cfg.speech_options()
        self._speech_key.setText(opts.key)
        if cfg.get("speech.key_dpapi") and not opts.key:
            self.show_speech_error("无法解密豆包密钥，请重新填写。")
        for lang, voice in (("zh", opts.zh_voice), ("en", opts.en_voice)):
            combo = self._voice_combos[lang]
            combo.setCurrentIndex(combo.findData(voice))
        rate = opts.rate
        speed_index = self._speed_combo.findData(rate)
        if speed_index < 0:
            speed_index = self._speed_combo.findData("+0%")
        self._speed_combo.setCurrentIndex(speed_index)
        # 以注册表实际状态为准，避免配置与系统不一致
        self._autostart_check.setChecked(is_autostart_enabled())

    def _options(self) -> SpeechOptions:
        return SpeechOptions(
            self._speech_key.text().strip(),
            self._voice_combos["zh"].currentData(),
            self._voice_combos["en"].currentData(),
            self._speed_combo.currentData(),
        )

    def _preview(self, lang: str) -> None:
        self._hint_label.clear()
        text = (
            "你好，欢迎使用豆包语音朗读。"
            if lang == "zh"
            else "Hello. This is a preview of the English voice."
        )
        self.preview_requested.emit(lang, text, self._options())

    def set_speech_active(self, side: str | None) -> None:
        for lang, preview in self._previews.items():
            preview.setText("停止" if lang == side else "试听")
            preview.setAccessibleName(
                ("停止试听" if lang == side else "试听")
                + ("中文" if lang == "zh" else "英文")
            )

    def show_speech_error(self, message: str) -> None:
        self._hint_label.setText(message)

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802
        self.stop_requested.emit()
        super().hideEvent(event)

    def _setup_desktop(self):
        if sys.platform == "darwin":
            from desktop.mac import request_permissions

            request_permissions()
            self._hint_label.setText(
                f"请在系统设置的隐私与安全性中允许辅助功能和输入监控，然后重启 {DISPLAY_NAME}。"
            )
        else:
            try:
                subprocess.run(
                    ["gnome-extensions", "enable", "fanyi@caojiafeng76.github.io"],
                    check=True,
                    timeout=4,
                )
                self._hint_label.setText(
                    "已请求启用扩展。快捷键无效时请注销并重新登录。"
                )
            except (OSError, subprocess.SubprocessError):
                self._hint_label.setText(
                    "请确认已安装 DEB，注销并重新登录 GNOME 后再启用扩展。"
                )

    def _save(self) -> None:
        cfg = deepcopy(self._config)
        if sys.platform != "win32":
            try:
                cfg.set("hook.shortcut", shortcut(self._shortcut.text()))
            except ValueError:
                self._hint_label.setText(
                    "请使用 Ctrl、Alt、Shift 中至少两个和一个英文字母，例如 Ctrl+Alt+Y。"
                )
                return
        try:
            cfg.set_speech_options(
                self._options(),
                update_key=self._speech_key.isModified()
                or self._speech_key.text().strip() != self._config.speech_options().key,
            )
        except CredentialError:
            logger.error("DPAPI 加密失败")
            self._hint_label.setText("豆包密钥加密失败，设置未保存。")
            return
        cfg.set("api_key", self._api_key_input.text().strip())
        cfg.set("model", self._model_combo.currentText().strip())
        cfg.set("target_language", self._language_combo.currentText().strip())
        cfg.set("popup.width", self._width_spin.value())
        cfg.set("popup.font_size", self._font_spin.value())
        cfg.set("popup.opacity", round(self._opacity_spin.value(), 2))
        cfg.set("popup.auto_close_seconds", self._auto_close_spin.value())
        cfg.set("hook.long_press_ms", int(self._long_press_combo.currentData()))

        want_autostart = self._autostart_check.isChecked()
        cfg.set("autostart", want_autostart)
        if want_autostart != is_autostart_enabled():
            if not set_autostart(want_autostart):
                self._hint_label.setText("开机自启设置失败，请检查系统登录项权限。")
                return

        try:
            saved = cfg.save()
        except CredentialError:
            self._hint_label.setText("无法访问系统凭证库，请先解锁，设置未保存。")
            return
        if not saved:
            self._hint_label.setText("配置保存失败，请检查文件权限。")
            return

        self._config.load()
        self.settings_saved.emit()
        self.close()

    def show_and_focus(self) -> None:
        """从托盘菜单唤起时，确保窗口置前。"""
        if self._config.vault_locked:
            self._config.load()
        self._load_values()
        self.show()
        self.raise_()
        self.activateWindow()

    def paintEvent(self, event):
        paint_canvas(self, self._theme)

    def _apply_style(self) -> None:
        for panel in self._panels:
            panel.set_theme(self._theme)
        self.update()
        self.setStyleSheet(_build_settings_stylesheet(self._theme))

    def apply_theme(self, theme: Theme) -> None:
        """跟随系统主题切换。"""
        self._theme = theme
        self._apply_style()
