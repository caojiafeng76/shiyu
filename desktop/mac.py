"""Cocoa global monitors, Accessibility selection and guarded pasteboard fallback."""

import logging
import time

import AppKit as ak
import ApplicationServices as ax
import Quartz
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QCursor

from desktop import DEFAULT_SHORTCUT, shortcut

logger = logging.getLogger(__name__)
_FLAGS = {
    "Ctrl": ak.NSEventModifierFlagControl,
    "Alt": ak.NSEventModifierFlagOption,
    "Shift": ak.NSEventModifierFlagShift,
}
_MASK = sum(_FLAGS.values()) | ak.NSEventModifierFlagCommand


def request_permissions():
    if not ax.AXIsProcessTrusted():
        ax.AXIsProcessTrustedWithOptions({ax.kAXTrustedCheckOptionPrompt: True})
    if not Quartz.CGPreflightListenEventAccess():
        Quartz.CGRequestListenEventAccess()


class MacHook:
    def __init__(self, fire, config):
        self.fire = fire
        self.config = config
        self.paused = False
        self.monitor = None
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._fire)
        self.set_long_press_ms(int(config.get("hook.long_press_ms", 500)))

    def set_long_press_ms(self, ms):
        self.timer.setInterval(max(1, ms))
        try:
            binding = shortcut(self.config.get("hook.shortcut"))
        except ValueError:
            binding = DEFAULT_SHORTCUT
        *mods, self.key = binding.split("+")
        self.flags = sum(_FLAGS[m] for m in mods)

    def start(self):
        if not ax.AXIsProcessTrusted() or not Quartz.CGPreflightListenEventAccess():
            return False
        mask = (
            ak.NSEventMaskKeyDown
            | ak.NSEventMaskOtherMouseDown
            | ak.NSEventMaskOtherMouseUp
        )
        self.monitor = ak.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            mask, self._event
        )
        return self.monitor is not None

    def _event(self, event):
        if self.paused:
            return
        if event.type() == ak.NSEventTypeKeyDown:
            if (
                not event.isARepeat()
                and event.modifierFlags() & _MASK == self.flags
                and (event.charactersIgnoringModifiers() or "").upper() == self.key
            ):
                self._fire()
        elif event.buttonNumber() == 2:
            if event.type() == ak.NSEventTypeOtherMouseDown:
                if self.timer.interval() == 1:
                    self._fire()
                else:
                    self.timer.start()
            else:
                self.timer.stop()

    def _fire(self):
        pos = QCursor.pos()
        self.fire(pos.x(), pos.y())

    def set_paused(self, value):
        self.paused = value
        self.timer.stop()

    def stop(self):
        self.timer.stop()
        if self.monitor is not None:
            ak.NSEvent.removeMonitor_(self.monitor)
            self.monitor = None


def _attribute(element, name):
    err, result = ax.AXUIElementCopyAttributeValue(element, name, None)
    return None if err else result


def _foreground():
    return ak.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()


def _copy(pid):
    board = ak.NSPasteboard.generalPasteboard()
    count = board.changeCount()
    saved = []
    for item in board.pasteboardItems() or []:
        clone = ak.NSPasteboardItem.alloc().init()
        for kind in item.types():
            data = item.dataForType_(kind)
            if data is None or not clone.setData_forType_(data, kind):
                return ""
        saved.append(clone)
    if count != board.changeCount() or _foreground() != pid:
        return ""
    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, 8, down)
        Quartz.CGEventSetFlags(event, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventPostToPid(pid, event)
    for _ in range(25):
        time.sleep(0.01)
        updated = board.changeCount()
        if _foreground() != pid:
            break
        if updated != count:
            text = board.stringForType_(ak.NSPasteboardTypeString)
            if updated != board.changeCount():
                break
            board.clearContents()
            if saved:
                board.writeObjects_(saved)
            return str(text or "").strip()
    return ""


def capture():
    if not ax.AXIsProcessTrusted():
        return ""
    try:
        pid = _foreground()
        element = _attribute(
            ax.AXUIElementCreateSystemWide(), ax.kAXFocusedUIElementAttribute
        )
        if element is not None:
            if _attribute(element, ax.kAXSubroleAttribute) == "AXSecureTextField":
                return ""
            text = _attribute(element, ax.kAXSelectedTextAttribute)
            if text is not None:
                return str(text).strip() if _foreground() == pid else ""
        return _copy(pid)
    except Exception:
        logger.warning("无法获取当前选区")
        return ""
