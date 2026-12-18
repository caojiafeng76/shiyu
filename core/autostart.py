"""开机自启：读写注册表 HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run。"""

from __future__ import annotations

import logging
from core.brand import DISPLAY_NAME
import sys
from desktop.paths import autostart_file

if sys.platform == "win32":
    import winreg
from pathlib import Path

logger = logging.getLogger(__name__)

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APP_NAME = "Shiyu"


def _launch_command() -> str:
    """
    构造启动命令。

    打包成 exe 后 sys.frozen 为 True，直接用 exe 路径；
    开发环境用 pythonw.exe（无控制台窗口）加脚本路径。
    """
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'

    main_script = Path(__file__).resolve().parent.parent / "main.py"
    interpreter = Path(sys.executable)
    pythonw = interpreter.with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else interpreter
    return f'"{exe}" "{main_script}"'


def is_autostart_enabled() -> bool:
    if sys.platform == "linux":
        return autostart_file().is_file()
    if sys.platform == "darwin":
        import ServiceManagement as sm

        return sm.SMAppService.mainAppService().status() in (
            sm.SMAppServiceStatusEnabled,
            sm.SMAppServiceStatusRequiresApproval,
        )
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ
        ) as key:
            value, _ = winreg.QueryValueEx(key, _APP_NAME)
            return bool(value)
    except FileNotFoundError:
        return False
    except OSError as exc:
        logger.warning("读取自启注册表失败：%s", exc)
        return False


def set_autostart(enabled: bool) -> bool:
    if sys.platform == "darwin":
        import ServiceManagement as sm

        service = sm.SMAppService.mainAppService()
        try:
            ok, _ = (
                service.registerAndReturnError_(None)
                if enabled
                else service.unregisterAndReturnError_(None)
            )
            return bool(ok)
        except Exception:
            return False
    if sys.platform == "linux":
        file = autostart_file()
        try:
            if enabled:
                file.parent.mkdir(parents=True, exist_ok=True)
                cmd = _launch_command().replace("%", "%%")
                file.write_text(
                    f"""[Desktop Entry]
Name={DISPLAY_NAME}
Type=Application
Exec={cmd}
Terminal=false
""",
                    encoding="utf-8",
                )
            else:
                file.unlink(missing_ok=True)
            return True
        except OSError:
            return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, _APP_NAME, 0, winreg.REG_SZ, _launch_command())
                logger.info("已启用开机自启")
            else:
                try:
                    winreg.DeleteValue(key, _APP_NAME)
                    logger.info("已关闭开机自启")
                except FileNotFoundError:
                    pass
        return True
    except OSError as exc:
        logger.error("设置开机自启失败：%s", exc)
        return False
