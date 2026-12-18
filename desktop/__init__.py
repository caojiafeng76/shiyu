"""Select native adapters without importing other platforms' bindings."""

import sys

DEFAULT_SHORTCUT = "Ctrl+Alt+Y"


def shortcut(value):
    parts = (
        str(value)
        .replace(" ", "")
        .lower()
        .replace("control", "ctrl")
        .replace("option", "alt")
        .split("+")
    )
    mods = parts[:-1]
    if (
        len(parts[-1]) != 1
        or not parts[-1].isascii()
        or not parts[-1].isalpha()
        or len(mods) < 2
        or len(mods) != len(set(mods))
        or not set(mods) <= {"ctrl", "shift", "alt"}
    ):
        raise ValueError
    return "+".join(
        [m for m in ("Ctrl", "Alt", "Shift") if m.lower() in mods] + [parts[-1].upper()]
    )


def create_hook(app):
    if sys.platform == "linux":
        from desktop.gnome import ShellBridge

        return ShellBridge(app)
    if sys.platform == "darwin":
        from desktop.mac import MacHook

        return MacHook(app._on_hook_fired, app._config)
    from hooks.mouse_hook import MiddleClickHook

    return MiddleClickHook(
        app._on_hook_fired,
        long_press_ms=int(app._config.get("hook.long_press_ms", 500)),
    )


def capture_selected_text():
    if sys.platform == "darwin":
        from desktop.mac import capture

        return capture()
    if sys.platform == "win32":
        from capture.text_capture import capture_selected_text as capture

        return capture()
    return ""
