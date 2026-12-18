"""配置读写：管理 config.json 的加载、保存与默认值合并。"""

from __future__ import annotations

import base64
import json
import logging
import os
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any, Final

from desktop import credentials
from desktop.paths import config_dir

if sys.platform == "win32":
    import pywintypes
    import win32crypt

from speech.doubao import DEFAULT_EN, DEFAULT_ZH, EN_VOICES, ZH_VOICES, SpeechOptions

logger = logging.getLogger(__name__)


def _runtime_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


ROOT_DIR: Final = _runtime_dir()
CONFIG_PATH: Final = (
    ROOT_DIR if sys.platform == "win32" else config_dir()
) / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "api_key": "",
    "model": "deepseek-chat",
    "target_language": "简体中文",
    "speech": {
        "key_dpapi": "",
        "voice_zh": DEFAULT_ZH,
        "voice_en": DEFAULT_EN,
        "rate": "+0%",
    },
    "popup": {
        "width": 380,
        "font_size": 14,
        "opacity": 0.95,
        "auto_close_seconds": 8,
    },
    "hook": {
        "shortcut": "Ctrl+Alt+Y",
        "long_press_ms": 500,
    },
    "autostart": False,
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """递归合并配置，override 优先，缺失键用 base 补齐。"""
    result = deepcopy(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


class Config:
    """应用配置，支持点号路径读写（如 "popup.width"）。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else CONFIG_PATH
        self._legacy_path: Path | None = None
        # 安装目录对普通用户只读，首次加载继承旧配置。
        if (
            sys.platform == "win32"
            and path is None
            and getattr(sys, "frozen", False)
            and os.getenv("LOCALAPPDATA")
            and any(
                self.path.is_relative_to(Path(root))
                for name in ("ProgramFiles", "ProgramFiles(x86)")
                if (root := os.getenv(name))
            )
        ):
            self._legacy_path = self.path
            self.path = Path(os.environ["LOCALAPPDATA"]) / "fanyi-app" / "config.json"
        self._data: dict[str, Any] = deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        self._read_config()
        self._speech_key = ""
        self.vault_locked = False
        if sys.platform != "win32":
            self._data["api_key"] = ""
            self._data["speech"].pop("key_dpapi", None)
            if self.get("has_credentials"):
                try:
                    self._data["api_key"], self._speech_key = credentials.read(
                        self.path
                    )
                except credentials.CredentialError:
                    self.vault_locked = True
                    logger.warning("系统凭证库无法读取")

    def _read_config(self):
        source = self.path if self.path.exists() else self._legacy_path or self.path
        if not source.exists():
            logger.info("配置文件不存在，使用默认配置：%s", self.path)
            self._data = deepcopy(DEFAULT_CONFIG)
            return

        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.error("配置文件读取失败，使用默认配置：%s", exc)
            self._data = deepcopy(DEFAULT_CONFIG)
            return

        if not isinstance(raw, dict):
            logger.error("配置文件根节点不是对象，使用默认配置")
            self._data = deepcopy(DEFAULT_CONFIG)
            return

        self._data = _deep_merge(DEFAULT_CONFIG, raw)
        if isinstance(self._data["speech"], dict):
            self._data["speech"].pop("voice", None)
        else:
            self._data["speech"] = deepcopy(DEFAULT_CONFIG["speech"])

    def speech_options(self) -> SpeechOptions:
        """返回当前用户的豆包朗读配置。"""
        token = self.get("speech.key_dpapi")
        key = self._speech_key
        if sys.platform == "win32" and token:
            try:
                blob = base64.b64decode(token, validate=True)
                key = win32crypt.CryptUnprotectData(blob, None, None, None, 1)[
                    1
                ].decode()
            except (ValueError, TypeError, pywintypes.error):
                logger.warning("无法解密本地豆包密钥，请重新填写")
        zh, en = self.get("speech.voice_zh"), self.get("speech.voice_en")
        return SpeechOptions(
            key,
            zh if zh in ZH_VOICES.values() else DEFAULT_ZH,
            en if en in EN_VOICES.values() else DEFAULT_EN,
            str(self.get("speech.rate")),
        )

    def set_speech_options(
        self, options: SpeechOptions, *, update_key: bool = True
    ) -> None:
        if update_key and sys.platform != "win32":
            self._speech_key = options.key
        elif update_key:
            token = ""
            if options.key:
                try:
                    blob = win32crypt.CryptProtectData(
                        options.key.encode(), "fanyi-app", None, None, None, 1
                    )
                except pywintypes.error as exc:
                    raise credentials.CredentialError from exc
                token = base64.b64encode(blob).decode("ascii")
            self.set("speech.key_dpapi", token)
        self.set("speech.voice_zh", options.zh_voice)
        self.set("speech.voice_en", options.en_voice)
        self.set("speech.rate", options.rate)

    def save(self) -> bool:
        """写回磁盘，返回是否成功。"""
        tmp = self.path.with_suffix(".json.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            data = deepcopy(self._data)
            if sys.platform != "win32":
                data.pop("api_key", None)
                data["speech"].pop("key_dpapi", None)
                data["has_credentials"] = bool(self.api_key or self._speech_key)
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            if sys.platform != "win32" and (
                data["has_credentials"] or self.get("has_credentials")
            ):
                if self.vault_locked:
                    raise credentials.CredentialError
                credentials.write(self.path, self.api_key, self._speech_key)
            tmp.replace(self.path)
            if sys.platform != "win32":
                self._data["has_credentials"] = data["has_credentials"]
            return True
        except OSError as exc:
            logger.error("配置文件保存失败：%s", exc)
            return False
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                logger.warning("清理临时设置文件失败")

    def get(self, key: str, default: Any = None) -> Any:
        """按点号路径读取，如 get("popup.width")。"""
        node: Any = self._data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key: str, value: Any) -> None:
        """按点号路径写入，中间层级不存在时自动创建。"""
        parts = key.split(".")
        node = self._data
        for part in parts[:-1]:
            if part not in node or not isinstance(node[part], dict):
                node[part] = {}
            node = node[part]
        node[parts[-1]] = value

    @property
    def api_key(self) -> str:
        return str(self.get("api_key", ""))

    @property
    def model(self) -> str:
        return str(self.get("model", "deepseek-chat"))

    @property
    def target_language(self) -> str:
        return str(self.get("target_language", "简体中文"))

    def is_ready(self) -> bool:
        """API Key 是否已配置。"""
        return bool(self.api_key.strip())
