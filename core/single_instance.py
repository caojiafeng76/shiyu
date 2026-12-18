"""单实例锁：用命名互斥体防止程序重复启动（多个鼠标钩子会导致重复触发）。"""

from __future__ import annotations

import logging

import sys

if sys.platform == "win32":
    import win32api
    import win32event
    import winerror
else:
    from PyQt6.QtCore import QLockFile
    from desktop.paths import config_dir

logger = logging.getLogger(__name__)

_MUTEX_NAME = "Global\\fanyi-app-single-instance-mutex"


class SingleInstance:
    """基于 Windows 命名互斥体的单实例守卫。"""

    def __init__(self, name: str = _MUTEX_NAME) -> None:
        self._name = name
        self._handle = None

    def acquire(self) -> bool:
        """尝试获取锁。返回 False 表示已有实例在运行。"""
        if sys.platform != "win32":
            config_dir().mkdir(parents=True, exist_ok=True)
            self._handle = QLockFile(str(config_dir() / "instance.lock"))
            self._handle.setStaleLockTime(0)
            return self._handle.tryLock()
        try:
            self._handle = win32event.CreateMutex(None, False, self._name)
        except Exception as exc:
            logger.warning("创建互斥体失败，跳过单实例检查：%s", exc)
            return True

        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            self._close()
            return False
        return True

    def release(self) -> None:
        """释放锁。"""
        self._close()

    def _close(self) -> None:
        if self._handle is not None:
            try:
                if sys.platform == "win32":
                    win32api.CloseHandle(self._handle)
                else:
                    self._handle.unlock()
            except Exception:
                logger.debug("关闭互斥体句柄失败，忽略")
            self._handle = None
