"""模拟 Windows 设备归还缓冲区、播放中断和异常清理。"""

import asyncio
import ctypes as ct

import pytest

import speech.player as player
from speech.doubao import SpeechError


class Device:
    def __init__(self):
        self.blocks = []
        self.closed = False
        self.reset = False
        self.released = 0
        self.error = 0

    def waveOutOpen(self, handle, mapper, fmt, *args):
        assert fmt._obj.nSamplesPerSec == 24000 and fmt._obj.wBitsPerSample == 16
        handle._obj.value = 10
        return 0

    def waveOutPrepareHeader(self, *args):
        return 0

    def waveOutWrite(self, device, header, size):
        h = header._obj
        self.blocks.append(ct.string_at(h.lpData, h.dwBufferLength))
        return self.error

    def waveOutUnprepareHeader(self, *args):
        self.released += 1
        return 0

    def waveOutReset(self, *args):
        self.reset = True
        return 0

    def waveOutClose(self, *args):
        self.closed = True
        return 0


@pytest.fixture
def device(monkeypatch):
    fake = Device()
    monkeypatch.setattr(player, "_winmm", lambda: fake)
    return fake


@pytest.mark.anyio
async def test_alignment_and_finish(device):
    output = player.SpeechPlayer()

    async def chunks():
        yield b"abc"
        assert device.blocks == [b"ab"]
        yield b"d"
        for header, buf in output._queue:
            header.dwFlags |= 1

    await output.play(chunks())
    assert device.blocks == [b"ab", b"cd"] and device.closed and not device.reset
    assert device.released == 2


@pytest.mark.anyio
async def test_cancel_before_device_drains(device):
    async def chunks():
        yield bytes(480000)

    task = asyncio.create_task(player.SpeechPlayer().play(chunks()))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert (
        device.reset
        and device.closed
        and 0 < device.released == len(device.blocks) < 100
    )


@pytest.mark.anyio
async def test_device_error(device):
    device.error = 32

    async def chunks():
        yield b"ab"

    with pytest.raises(SpeechError, match="播放失败"):
        await player.SpeechPlayer().play(chunks())
    assert device.reset and device.closed and device.released == 1
