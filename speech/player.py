"""通过 Windows waveOut 播放 16 位小端 PCM，所有调用都在 asyncio 线程。"""

from __future__ import annotations

import asyncio
import ctypes as ct
import logging
from collections import deque
from collections.abc import AsyncIterator
from ctypes import wintypes as wt

from speech.doubao import SAMPLE_RATE, SpeechError

logger = logging.getLogger(__name__)
_WAVE_MAPPER = 0xFFFFFFFF
_WHDR_DONE = 1
_BLOCK = SAMPLE_RATE * 2 // 10  # 每块最多 100 ms
_BUFFER = _BLOCK * 20


class _Format(ct.Structure):
    _pack_ = 1
    _fields_ = [
        ("wFormatTag", wt.WORD),
        ("nChannels", wt.WORD),
        ("nSamplesPerSec", wt.DWORD),
        ("nAvgBytesPerSec", wt.DWORD),
        ("nBlockAlign", wt.WORD),
        ("wBitsPerSample", wt.WORD),
        ("cbSize", wt.WORD),
    ]


class _Header(ct.Structure):
    _fields_ = [
        ("lpData", ct.c_void_p),
        ("dwBufferLength", wt.DWORD),
        ("dwBytesRecorded", wt.DWORD),
        ("dwUser", ct.c_size_t),
        ("dwFlags", wt.DWORD),
        ("dwLoops", wt.DWORD),
        ("lpNext", ct.c_void_p),
        ("reserved", ct.c_size_t),
    ]


def _winmm() -> ct.WinDLL:
    lib = ct.WinDLL("winmm.dll")
    lib.waveOutOpen.argtypes = [
        ct.POINTER(wt.HANDLE),
        wt.UINT,
        ct.POINTER(_Format),
        ct.c_size_t,
        ct.c_size_t,
        wt.DWORD,
    ]
    for name in ("waveOutPrepareHeader", "waveOutWrite", "waveOutUnprepareHeader"):
        getattr(lib, name).argtypes = [wt.HANDLE, ct.POINTER(_Header), wt.UINT]
    lib.waveOutReset.argtypes = lib.waveOutClose.argtypes = [wt.HANDLE]
    return lib


def _check(code: int) -> None:
    if code:
        logger.warning("waveOut 错误码 %d", code)
        raise SpeechError("播放失败，请检查声音输出设备")


class SpeechPlayer:
    """只在首段音频到达后打开设备，保留每个缓冲区直到驱动归还。"""

    def __init__(self) -> None:
        self._lib = _winmm()
        self._device = wt.HANDLE()
        self._queue: deque[tuple[_Header, ct.Array]] = deque()
        self._queued = 0

    def _write(self, pcm: bytes) -> None:
        if not self._device:
            fmt = _Format(1, 1, SAMPLE_RATE, SAMPLE_RATE * 2, 2, 16, 0)
            _check(
                self._lib.waveOutOpen(
                    ct.byref(self._device), _WAVE_MAPPER, ct.byref(fmt), 0, 0, 0
                )
            )
        buf = ct.create_string_buffer(pcm)
        header = _Header(ct.addressof(buf), len(pcm))
        _check(
            self._lib.waveOutPrepareHeader(
                self._device, ct.byref(header), ct.sizeof(header)
            )
        )
        self._queue.append((header, buf))
        self._queued += len(pcm)
        _check(
            self._lib.waveOutWrite(self._device, ct.byref(header), ct.sizeof(header))
        )

    def _release(self, *, reset: bool = False) -> None:
        while self._queue:
            header, _ = self._queue[0]
            if not reset and not header.dwFlags & _WHDR_DONE:
                return
            _check(
                self._lib.waveOutUnprepareHeader(
                    self._device, ct.byref(header), ct.sizeof(header)
                )
            )
            self._queue.popleft()
            self._queued -= header.dwBufferLength

    async def _drain(self, limit: int) -> None:
        deadline = asyncio.get_running_loop().time() + 8
        self._release()
        while self._queued >= limit:
            if asyncio.get_running_loop().time() >= deadline:
                raise SpeechError("音频设备没有响应")
            await asyncio.sleep(0.01)
            self._release()

    async def play(self, stream: AsyncIterator[bytes]) -> None:
        carry = b""
        try:
            async for chunk in stream:
                block = carry + chunk
                end = len(block) & ~1
                carry = block[end:]
                for i in range(0, end, _BLOCK):
                    await self._drain(_BUFFER)
                    self._write(block[i : min(i + _BLOCK, end)])
            if carry:
                raise SpeechError("音频数据不完整")
            await self._drain(1)
        finally:
            if self._device:
                try:
                    if self._queue:
                        _check(self._lib.waveOutReset(self._device))
                        self._release(reset=True)
                finally:
                    _check(self._lib.waveOutClose(self._device))
                    self._device = wt.HANDLE()
