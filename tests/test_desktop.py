import asyncio
import json
import sys
from types import SimpleNamespace

import httpx
import pytest
from PyQt6.QtWidgets import QApplication

from core.config import Config
from desktop import credentials, shortcut
from speech.doubao import SpeechOptions
from speech.portable import SpeechPlayer
from translate.deepseek import DeepSeekProvider

APP = QApplication.instance() or QApplication([])


def test_keys():
    assert shortcut("Control+Option+y") == "Ctrl+Alt+Y"
    assert shortcut("shift + Alt + T") == "Alt+Shift+T"
    for bad in [
        "Y",
        "Ctrl+A",
        "Ctrl+Alt+Tab",
        "Ctrl+Ctrl+X",
        "Ctrl+Alt+字",
        "Ctrl+Alt+Y+Z",
    ]:
        with pytest.raises(ValueError):
            shortcut(bad)


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_vault_roundtrip(tmp_path, monkeypatch, platform, fake_vault):
    import core.config as module

    monkeypatch.setattr(module, "sys", SimpleNamespace(platform=platform))
    path = tmp_path / "config.json"
    config = Config(path)
    config.set("api_key", "translation-test")
    config.set_speech_options(SpeechOptions("voice-test"))
    assert config.save()
    contents = path.read_text(encoding="utf-8")
    assert "translation-test" not in contents and "voice-test" not in contents
    config = Config(path)
    assert config.api_key == "translation-test"
    assert config.speech_options().key == "voice-test"
    config.set("api_key", "")
    assert config.save()
    assert Config(path).speech_options().key == "voice-test"
    with monkeypatch.context() as patch:
        patch.setattr(credentials, "backend", lambda: None)
        locked = Config(path)
        assert locked.vault_locked
        with pytest.raises(credentials.CredentialError):
            locked.save()
    config.set_speech_options(SpeechOptions(""))
    assert config.save()
    assert not fake_vault


def test_linux_startup_and_standard_paths(monkeypatch, tmp_path):
    import core.autostart as startup
    import desktop.paths as paths

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    linux = SimpleNamespace(
        platform="linux", executable=str(tmp_path / "My App"), frozen=True
    )
    for module in [startup, paths]:
        monkeypatch.setattr(module, "sys", linux)
    assert paths.log_dir() == tmp_path / "state/fanyi-app"
    assert startup.set_autostart(True)
    assert startup.is_autostart_enabled()
    assert 'My App"' in paths.autostart_file().read_text(encoding="utf-8")
    assert startup.set_autostart(False)
    assert not startup.is_autostart_enabled()


def test_no_tray(monkeypatch, tmp_path):
    from core.app import TranslatorApp, TrayIcon

    monkeypatch.setattr(TrayIcon, "isSystemTrayAvailable", lambda self: False)
    monkeypatch.setattr(
        "core.app.create_hook",
        lambda app: SimpleNamespace(start=lambda: True, stop=lambda: None),
    )
    monkeypatch.setattr("ui.settings.is_autostart_enabled", lambda: False)
    app = TranslatorApp(Config(tmp_path / "config.json"))
    try:
        app.start()
        assert app._manual_window.isVisible()
        assert app._settings_window.isVisible()
        menu = (
            app._manual_window.layout()
            .itemAt(app._manual_window.layout().count() - 1)
            .widget()
        )
        assert menu.menu() is app._tray.contextMenu()
    finally:
        app._settings_window.hide()
        app.cleanup()


def test_pcm_chunks_and_underrun():
    player = SpeechPlayer()
    frames = player._frames()
    next(frames)
    player._pcm.extend(b"abc")
    assert frames.send(2) == b"ab\x00\x00"
    player._pcm.extend(b"def")
    assert frames.send(2) == b"cdef"


def test_pcm_cancel(monkeypatch):
    async def exercise():
        player = SpeechPlayer()
        closed = []
        device = SimpleNamespace(
            start=lambda frames: None, close=lambda: closed.append(True)
        )
        monkeypatch.setattr(player, "_open", lambda: device)

        async def stream():
            yield bytes(240000)

        task = asyncio.create_task(player.play(stream()))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert closed and len(player._pcm) <= 72000

    asyncio.run(exercise())


@pytest.mark.skipif(sys.platform == "win32", reason="miniaudio backend")
def test_miniaudio_native_null(monkeypatch):
    import miniaudio as ma

    player = SpeechPlayer()
    monkeypatch.setattr(
        player,
        "_open",
        lambda: ma.PlaybackDevice(
            nchannels=1, sample_rate=24000, backends=[ma.Backend.NULL]
        ),
    )

    async def stream():
        yield bytes(4800)

    asyncio.run(player.play(stream()))
    assert not player._pcm


@pytest.mark.parametrize("source,expected", [("hello", "你好"), ("你好", "Hello")])
def test_translation(source, expected):
    def mock(request):
        assert json.loads(request.content)["messages"][-1]["content"] == source
        return httpx.Response(
            200, json={"choices": [{"message": {"content": expected}}]}
        )

    async def run():
        provider = DeepSeekProvider("fixture")
        provider._client = httpx.AsyncClient(transport=httpx.MockTransport(mock))
        try:
            result = await provider.translate(source, "简体中文")
            assert result.translated_text == expected
        finally:
            await provider.close()

    asyncio.run(run())


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS")
def test_mac_denied_and_shortcut(monkeypatch, tmp_path):
    from desktop import mac

    calls = []
    monkeypatch.setattr(mac.ax, "AXIsProcessTrusted", lambda: False)
    hook = mac.MacHook(lambda *args: calls.append(args), Config(tmp_path / "a.json"))
    assert not hook.start()
    assert not mac.capture()
    event = SimpleNamespace(
        type=lambda: mac.ak.NSEventTypeKeyDown,
        modifierFlags=lambda: hook.flags,
        isARepeat=lambda: False,
        charactersIgnoringModifiers=lambda: "y",
    )
    hook._event(event)
    hook.set_paused(True)
    hook._event(event)
    assert len(calls) == 1


@pytest.mark.skipif(sys.platform != "linux", reason="GNOME")
def test_shell_stale_requests(tmp_path, monkeypatch):
    from desktop.gnome import ShellBridge

    app = SimpleNamespace(
        _config=Config(tmp_path / "config.json"),
        _speech=SimpleNamespace(stop=lambda view: None),
    )
    bridge = ShellBridge(app)
    replies = []
    monkeypatch.setattr(bridge, "send", lambda kind, **kwargs: replies.append(kind))
    bridge._handle({"cmd": "translate", "text": ""})
    assert replies == ["error"]
    old = bridge.active
    bridge._handle({"cmd": "translate", "text": "Hello"})
    bridge._finish(old, "stale", "")
    bridge._handle({"cmd": "close", "id": old})
    assert bridge.text == {"source": "Hello"}
    bridge._handle({"cmd": "close", "id": bridge.active})
    assert not bridge.active


@pytest.mark.parametrize(
    "platform,folder",
    [("darwin", "Library/Application Support/Fanyi"), ("linux", ".config/fanyi-app")],
)
def test_upgrade_preserves_vault_identity(
    tmp_path, monkeypatch, platform, folder, fake_vault
):
    from pathlib import Path
    import desktop.paths as paths
    import core.config as module

    for m in (paths, module):
        monkeypatch.setattr(m, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    old = tmp_path / folder / "config.json"
    old.parent.mkdir(parents=True)
    old.write_text('{"has_credentials":true,"popup":{"width":440}}')
    fake_vault["io.github.caojiafeng76.Fanyi", str(old.resolve())] = json.dumps(
        {"deepseek": "test-a", "doubao": "test-b"}
    )
    assert paths.config_dir() == old.parent
    config = Config(paths.config_dir() / "config.json")
    assert config.get("popup.width") == 440
    assert config.api_key == "test-a" and config.speech_options().key == "test-b"
