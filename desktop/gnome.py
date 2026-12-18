"""Session bus interface. Only the current GNOME Shell owner may issue commands."""

import asyncio
import json
import logging
import uuid

from dbus_next import Message, MessageType, RequestNameReply
from dbus_next.aio import MessageBus
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from desktop import DEFAULT_SHORTCUT, shortcut
from translate.base import TranslateError

NAME = "io.github.caojiafeng76.Fanyi"
PATH = "/io/github/caojiafeng76/Fanyi"
SHELL = "org.gnome.Shell"
logger = logging.getLogger(__name__)


class ShellBridge(QObject):
    command = pyqtSignal(dict)
    result = pyqtSignal(str, str, str)

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.bus = None
        self.owner = None
        self.paused = False
        self.active = ""
        self.task = None
        self.text = {}
        self.command.connect(self._handle)
        self.result.connect(self._finish)

    async def _connect(self):
        self.bus = await MessageBus().connect()
        self.guard = asyncio.Lock()
        self.bus.add_message_handler(self._receive)
        if await self.bus.request_name(NAME) != RequestNameReply.PRIMARY_OWNER:
            raise RuntimeError("D-Bus name occupied")

    def _receive(self, msg):
        if (
            msg.message_type == MessageType.METHOD_CALL
            and msg.path == PATH
            and msg.interface == NAME
            and msg.member == "Command"
        ):
            asyncio.create_task(self._verify(msg))
            return True
        return False

    async def _verify(self, msg):
        async with self.guard:
            reply = await self.bus.call(
                Message(
                    destination="org.freedesktop.DBus",
                    path="/org/freedesktop/DBus",
                    interface="org.freedesktop.DBus",
                    member="GetNameOwner",
                    signature="s",
                    body=[SHELL],
                )
            )
            if reply.message_type != MessageType.METHOD_RETURN or reply.body != [
                msg.sender
            ]:
                self.bus.send(
                    Message.new_error(
                        msg, "org.freedesktop.DBus.Error.AccessDenied", "Shell only"
                    )
                )
                return
            try:
                if msg.signature != "s" or len(msg.body[0]) > 100000:
                    raise ValueError
                data = json.loads(msg.body[0])
                if not isinstance(data, dict):
                    raise ValueError
            except ValueError:
                self.bus.send(
                    Message.new_error(
                        msg, "org.freedesktop.DBus.Error.InvalidArgs", "Bad request"
                    )
                )
                return
            self.owner = msg.sender
            self.command.emit(data)
            self.bus.send(Message.new_method_return(msg))

    async def _emit(self, data):
        if self.bus and self.owner:
            await self.bus.send(
                Message(
                    destination=self.owner,
                    message_type=MessageType.SIGNAL,
                    path=PATH,
                    interface=NAME,
                    member="Update",
                    signature="s",
                    body=[json.dumps(data)],
                )
            )

    def send(self, kind, **fields):
        if self.owner:
            self.app._runner.submit(
                self._emit(dict(kind=kind, id=self.active, **fields))
            )

    def start(self):
        try:
            self.app._runner.run_sync(self._connect(), timeout=4)
        except Exception:
            logger.warning("无法连接 GNOME 会话总线")
        QTimer.singleShot(2500, self._check)

    def _check(self):
        if not self.owner:
            self.app.guide(
                "未连接 GNOME 扩展。请启用扩展或使用手动翻译。首次安装后可能需要注销再登录。"
            )

    def set_long_press_ms(self, ms):
        cfg = self.app._config
        try:
            keys = shortcut(cfg.get("hook.shortcut"))
        except ValueError:
            keys = DEFAULT_SHORTCUT
        *mods, key = keys.split("+")
        binding = "".join("<" + m + ">" for m in mods) + key.lower()
        self.send(
            "settings", binding=binding, popup=cfg.get("popup"), paused=self.paused
        )

    def set_paused(self, value):
        self.paused = value
        if value:
            self._close()
        self.set_long_press_ms(0)

    def _close(self):
        if self.task:
            self.task.cancel()
            self.task = None
        self.app._speech.stop(self)
        self.active = ""
        self.text = {}

    def _handle(self, data):
        cmd = data.get("cmd")
        if cmd == "ready":
            self._close()
            self.set_long_press_ms(0)
        elif cmd == "manual":
            self.app._manual_window.show_and_focus()
        elif cmd == "settings":
            self.app._settings_window.show_and_focus()
        elif cmd == "translate" and not self.paused:
            self._close()
            self.active = uuid.uuid4().hex
            source = data.get("text")
            if not isinstance(source, str) or not source.strip() or len(source) > 32000:
                self.send("error", message="未获取到有效选区，请重新选择或手动翻译")
                return
            self.text["source"] = source.strip()
            self.send("loading", source=self.text["source"])
            if not self.app._config.is_ready():
                self.send("error", message="请在设置中填写 DeepSeek API Key")
                return
            self.task = self.app._runner.submit(
                self._translate(self.active, self.text["source"])
            )
        elif cmd == "disconnect":
            self._close()
            self.owner = None
        elif self.active and data.get("id") == self.active:
            if cmd == "close":
                self._close()
            elif cmd in self.text:
                self.app._speech.toggle(
                    self, cmd, self.text[cmd], self.app._config.speech_options()
                )

    async def _translate(self, token, text):
        try:
            result = await self.app._provider.translate(
                text, self.app._config.target_language
            )
        except TranslateError as exc:
            self.result.emit(token, "", exc.message)
        except Exception:
            self.result.emit(token, "", "翻译失败，请重试")
        else:
            self.result.emit(token, result.translated_text, "")

    def _finish(self, token, text, error):
        if token != self.active:
            return
        if error:
            self.send("error", message=error)
        else:
            self.text["result"] = text
            self.send("result", result=text)

    def set_speech_active(self, side):
        self.send("speech", side=side)

    def show_speech_error(self, message):
        self.send("error", message=message)

    async def _disconnect(self):
        if self.bus:
            self.bus.disconnect()

    def stop(self):
        self._close()
        self.app._runner.run_sync(self._disconnect())
