"""剪贴板文本捕获：模拟 Ctrl+C 抓取前景窗口的选中文本，随后还原剪贴板。"""

from __future__ import annotations

import ctypes
import logging
import time
from ctypes import wintypes

import pywintypes
import win32clipboard
import win32con

logger = logging.getLogger(__name__)

# 打开剪贴板的重试参数（剪贴板可能被其他进程独占）
_CLIPBOARD_RETRY = 8
_CLIPBOARD_RETRY_DELAY = 0.02

# 等待目标应用响应 Ctrl+C 的轮询参数
_COPY_POLL_TIMEOUT = 0.35
_COPY_POLL_INTERVAL = 0.015

_VK_CONTROL = 0x11
_VK_C = 0x43
_KEYEVENTF_KEYUP = 0x0002
_INPUT_KEYBOARD = 1
_ULONG_PTR = (
    ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong
)

_user32 = ctypes.WinDLL("user32", use_last_error=True)


class _KeyBdInput(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _HardwareInput(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [
        ("mi", _MouseInput),
        ("ki", _KeyBdInput),
        ("hi", _HardwareInput),
    ]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _InputUnion)]


def _make_key_input(vk: int, *, key_up: bool) -> _Input:
    """构造一个键盘 INPUT 结构体。"""
    return _Input(
        type=_INPUT_KEYBOARD,
        union=_InputUnion(
            ki=_KeyBdInput(
                wVk=vk,
                wScan=0,
                dwFlags=_KEYEVENTF_KEYUP if key_up else 0,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )


def _send_ctrl_c() -> bool:
    """向前景窗口发送 Ctrl+C。用 SendInput 而非已废弃的 keybd_event。"""
    events = [
        _make_key_input(_VK_CONTROL, key_up=False),
        _make_key_input(_VK_C, key_up=False),
        _make_key_input(_VK_C, key_up=True),
        _make_key_input(_VK_CONTROL, key_up=True),
    ]
    array = (_Input * len(events))(*events)
    sent = _user32.SendInput(len(events), array, ctypes.sizeof(_Input))
    if sent != len(events):
        logger.warning(
            "SendInput 发送不完整：%s/%s，err=%s",
            sent,
            len(events),
            ctypes.get_last_error(),
        )
        return False
    return True


def _open_clipboard() -> bool:
    """带重试地打开剪贴板。"""
    for _ in range(_CLIPBOARD_RETRY):
        try:
            win32clipboard.OpenClipboard()
            return True
        except pywintypes.error:
            time.sleep(_CLIPBOARD_RETRY_DELAY)
    logger.warning("剪贴板打开失败，可能被其他进程占用")
    return False


def _read_clipboard_text() -> str | None:
    """读取剪贴板中的 Unicode 文本，无文本或失败时返回 None。"""
    if not _open_clipboard():
        return None
    try:
        if not win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return None
        data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        return data if isinstance(data, str) else None
    except pywintypes.error as exc:
        logger.warning("剪贴板读取失败：%s", exc)
        return None
    finally:
        win32clipboard.CloseClipboard()


def _write_clipboard_text(text: str) -> None:
    """将文本写回剪贴板。"""
    if not _open_clipboard():
        return
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    except pywintypes.error as exc:
        logger.warning("剪贴板写入失败：%s", exc)
    finally:
        win32clipboard.CloseClipboard()


def _clear_clipboard() -> None:
    if not _open_clipboard():
        return
    try:
        win32clipboard.EmptyClipboard()
    except pywintypes.error as exc:
        logger.warning("剪贴板清空失败：%s", exc)
    finally:
        win32clipboard.CloseClipboard()


def _sequence_number() -> int:
    """剪贴板序列号，内容变化时递增。比对比文本更可靠。"""
    return win32clipboard.GetClipboardSequenceNumber()


def _release_stuck_modifiers() -> None:
    """释放可能被按住的修饰键，避免 Ctrl+C 变成 Ctrl+Shift+C 之类的组合。"""
    for vk in (win32con.VK_SHIFT, win32con.VK_MENU, win32con.VK_LWIN, win32con.VK_RWIN):
        if _user32.GetAsyncKeyState(vk) & 0x8000:
            array = (_Input * 1)(_make_key_input(vk, key_up=True))
            _user32.SendInput(1, array, ctypes.sizeof(_Input))


def capture_selected_text() -> str | None:
    """
    捕获前景窗口当前选中的文本。

    流程：记录剪贴板序列号 → 备份原内容 → 发送 Ctrl+C → 轮询等待序列号变化
    → 读取新内容 → 还原原内容。

    返回捕获到的文本；未选中文本、应用不响应 Ctrl+C 或捕获失败时返回 None。
    """
    original = _read_clipboard_text()
    seq_before = _sequence_number()

    _release_stuck_modifiers()
    if not _send_ctrl_c():
        return None

    # 轮询等待目标应用把选中内容写进剪贴板
    captured: str | None = None
    deadline = time.monotonic() + _COPY_POLL_TIMEOUT
    while time.monotonic() < deadline:
        time.sleep(_COPY_POLL_INTERVAL)
        if _sequence_number() != seq_before:
            captured = _read_clipboard_text()
            break

    if captured is None:
        logger.debug("未捕获到文本：应用未响应 Ctrl+C 或没有选中内容")

    # 还原用户原本的剪贴板内容
    if captured is not None:
        if original is None:
            _clear_clipboard()
        else:
            _write_clipboard_text(original)

    if captured is None:
        return None
    cleaned = _normalize(captured)
    return cleaned or None


def _normalize(text: str) -> str:
    """清理 PDF/网页复制常见的多余换行与空白，合并成连贯段落。"""
    lines = [line.strip() for line in text.splitlines()]
    parts: list[str] = []
    for line in lines:
        if not line:
            continue
        # 上一行以连字符结尾说明是断词，直接拼接
        if parts and parts[-1].endswith("-"):
            parts[-1] = parts[-1][:-1] + line
        elif parts:
            parts.append(line)
        else:
            parts.append(line)
    return " ".join(parts).strip()
