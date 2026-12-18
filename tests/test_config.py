from __future__ import annotations

import sys
import pytest
from pathlib import Path

import core.config as config_module


def test_frozen_runtime_directory_uses_executable_parent(
    monkeypatch, tmp_path: Path
) -> None:
    executable = tmp_path / "fanyi.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    runtime_dir = config_module._runtime_dir()

    assert runtime_dir == tmp_path


def test_config_round_trip_persists_api_key(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    config = config_module.Config(config_path)

    config.set("api_key", "test-key")
    assert config.save()

    reloaded = config_module.Config(config_path)

    assert reloaded.api_key == "test-key"


def test_default_config_uses_current_config_path(monkeypatch, tmp_path: Path) -> None:
    expected_path = tmp_path / "config.json"
    monkeypatch.setattr(config_module, "CONFIG_PATH", expected_path)

    config = config_module.Config()

    assert config.path == expected_path


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 only")
def test_dpapi_round_trip_and_legacy_rate(tmp_path):
    from speech.doubao import DEFAULT_EN, DEFAULT_ZH, SpeechOptions

    path = tmp_path / "config.json"
    path.write_text(
        '{"api_key":"translator","speech":{"voice":"en-US-JennyNeural","rate":"+25%"}}'
    )
    config = config_module.Config(path)
    assert config.speech_options() == SpeechOptions("", DEFAULT_ZH, DEFAULT_EN, "+25%")
    config.set_speech_options(SpeechOptions("private-test-value", rate="-25%"))
    assert config.save()
    raw = path.read_text(encoding="utf-8")
    assert "private-test-value" not in raw and "Jenny" not in raw
    reloaded = config_module.Config(path)
    assert reloaded.api_key == "translator"
    assert reloaded.speech_options() == SpeechOptions("private-test-value", rate="-25%")
    reloaded.set("speech.key_dpapi", "bm90YXZhbGlkYmxvYg==")
    assert not reloaded.speech_options().key
    assert config_module.Config(tmp_path / "other.json").speech_options().key == ""


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 only")
def test_installed_config_inherits_then_uses_appdata(monkeypatch, tmp_path):
    legacy = tmp_path / "ProgramFiles" / "fanyi-app" / "config.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text('{"api_key":"old"}')
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("ProgramFiles", str(legacy.parent.parent))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(config_module, "CONFIG_PATH", legacy)
    cfg = config_module.Config()
    assert cfg.api_key == "old"
    cfg.set("api_key", "changed")
    assert cfg.save()
    assert config_module.Config().api_key == "changed"
    assert config_module.Config(legacy).api_key == "old"
