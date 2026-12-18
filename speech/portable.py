"""Stream mono 16-bit PCM through a bounded miniaudio callback buffer."""

import asyncio
import threading
import time

from speech.doubao import SAMPLE_RATE, SpeechError


class SpeechPlayer:
    def __init__(self):
        self._pcm = bytearray()
        self._lock = threading.Lock()
        self._last_pull = 0.0

    def _frames(self):
        frames = yield b""
        while True:
            size = frames * 2
            with self._lock:
                count = min(size, len(self._pcm) & ~1)
                block = bytes(self._pcm[:count])
                del self._pcm[:count]
                self._last_pull = time.monotonic()
            frames = yield block.ljust(size, b"\0")

    async def _drain(self, limit):
        while len(self._pcm) > limit:
            if time.monotonic() - self._last_pull > 3:
                raise SpeechError("音频设备无响应，请检查播放设备")
            await asyncio.sleep(0.01)

    def _open(self):
        import miniaudio as ma

        return ma.PlaybackDevice(
            output_format=ma.SampleFormat.SIGNED16,
            nchannels=1,
            sample_rate=SAMPLE_RATE,
            buffersize_msec=60,
            backends=[b for b in ma.Backend if b != ma.Backend.NULL],
        )

    async def play(self, stream):
        device = None
        try:
            async for chunk in stream:
                if not chunk:
                    continue
                for offset in range(0, len(chunk), SAMPLE_RATE):
                    await self._drain(SAMPLE_RATE * 2)
                    with self._lock:
                        self._pcm.extend(chunk[offset : offset + SAMPLE_RATE])
                    if device is None:
                        device = self._open()
                        frames = self._frames()
                        next(frames)
                        self._last_pull = time.monotonic()
                        device.start(frames)
            if device is None or len(self._pcm) % 2:
                raise SpeechError("朗读音频数据不完整")
            await self._drain(0)
            await asyncio.sleep(0.09)
        except SpeechError:
            raise
        except Exception as exc:
            raise SpeechError("音频播放失败，请检查默认音频设备") from exc
        finally:
            if device is not None:
                device.close()
