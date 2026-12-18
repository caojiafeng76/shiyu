import os
import sys
from pathlib import Path


def _xdg(key, fallback):
    path = Path(os.getenv(key, ""))
    return path if path.is_absolute() else Path.home() / fallback


def config_dir():
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Fanyi"
    return _xdg("XDG_CONFIG_HOME", ".config") / "fanyi-app"


def autostart_file():
    return config_dir().parent / "autostart/fanyi-app.desktop"


def log_dir():
    if sys.platform == "darwin":
        return Path.home() / "Library/Logs/Fanyi"
    if sys.platform == "win32":
        return Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "fanyi-app"
    return _xdg("XDG_STATE_HOME", ".local/state") / "fanyi-app"
