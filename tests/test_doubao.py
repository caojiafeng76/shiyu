"""不使用真实凭证的豆包协议测试。"""

import asyncio
import json
from builtins import anext
from uuid import UUID

import httpx
import pytest

from speech.doubao import (
    DEFAULT_EN,
    DEFAULT_ZH,
    ENDPOINT,
    DoubaoTtsService,
    SpeechError,
    SpeechOptions,
    split_text,
)

AUDIO = b'{"code":0,"data":"AAE="}'
END = b'{"code":20000000}'


class Chunks(httpx.AsyncByteStream):
    def __init__(self, *parts):
        self.parts = parts
        self.closed = False

    async def __aiter__(self):
        for part in self.parts:
            yield part

    async def aclose(self):
        self.closed = True


def service(handler):
    return DoubaoTtsService(httpx.MockTransport(handler))


@pytest.mark.anyio
@pytest.mark.parametrize(
    "text,speaker,auto",
    [
        ("Hello world!", DEFAULT_EN, False),
        ("中文 mixed", DEFAULT_ZH, False),
        ("你好", DEFAULT_ZH, False),
        ("こんにちは", DEFAULT_ZH, True),
        ("한국어", DEFAULT_ZH, True),
        ("Привет", DEFAULT_ZH, True),
        ("Bonjour le monde", DEFAULT_ZH, True),
        ("Hola mundo", DEFAULT_ZH, True),
    ],
)
async def test_stream_request(text, speaker, auto):
    chunks = Chunks(
        b" \n" + AUDIO[:8], AUDIO[8:] + b'\r\n{"code":0,"sentence":{}}' + AUDIO + END
    )

    def handler(req):
        assert req.method == "POST" and str(req.url) == ENDPOINT
        assert req.headers["X-Api-Key"] == "fixture"
        assert req.headers["X-Api-Resource-Id"] == "seed-tts-2.0"
        UUID(req.headers["X-Api-Request-Id"])
        params = json.loads(req.content)["req_params"]
        assert params["speaker"] == speaker and params["text"] == text
        assert params["audio_params"] == {
            "format": "pcm",
            "sample_rate": 24000,
            "speech_rate": 25,
        }
        assert (
            bool(
                json.loads(params.get("additions", "{}")).get(
                    "enable_auto_language_recognition"
                )
            )
            == auto
        )
        return httpx.Response(200, stream=chunks)

    result = [
        pcm
        async for pcm in service(handler).stream(
            text, SpeechOptions("fixture", rate="+25%")
        )
    ]
    assert result == [b"\x00\x01"] * 2
    assert chunks.closed


@pytest.mark.anyio
async def test_first_frame_before_end_and_cancel():
    class Slow(Chunks):
        async def __aiter__(self):
            yield AUDIO
            await asyncio.sleep(10)
            yield END

    stream = Slow()
    audio = service(lambda _: httpx.Response(200, stream=stream)).stream(
        "Hi", SpeechOptions("fixture")
    )
    assert await asyncio.wait_for(anext(audio), 1) == b"\x00\x01"
    pending = asyncio.create_task(anext(audio))
    await asyncio.sleep(0)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending
    assert stream.closed


@pytest.mark.anyio
async def test_long_text_order_and_length():
    text = "First sentence. " + "我在这里。Hello! " * 250 + "😀" * 600
    assert list(split_text("我。hello友", 8)) == ["我。", "hello友"]
    seen = []
    ids = set()

    def handler(req):
        ids.add(req.headers["X-Api-Request-Id"])
        seen.append(json.loads(req.content)["req_params"]["text"])
        return httpx.Response(200, content=AUDIO + END)

    result = [
        pcm async for pcm in service(handler).stream(text, SpeechOptions("fixture"))
    ]
    assert len(seen) == len(result) == len(ids) > 1
    assert "".join(seen) == text
    assert all(len(part.encode()) <= 1024 for part in seen)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "status,body,error",
    [
        (200, AUDIO + b"{", "中断"),
        (200, AUDIO, "中断"),
        (200, END, "未返回"),
        (200, b'{"data":"!!!"}', "损坏"),
        (401, b"Bad key", "API Key"),
        (403, b'{"header":{"message":"speaker permission"}}', "音色"),
        (200, b'{"code":45000000,"message":"quota secret"}', "额度"),
        (429, b"slow", "频繁"),
        (500, b"oops", "合成失败"),
    ],
)
async def test_errors(status, body, error, caplog):
    api = service(lambda _: httpx.Response(status, content=body))
    with pytest.raises(SpeechError, match=error):
        async for _ in api.stream("personal text", SpeechOptions("secret")):
            pass
    assert "secret" not in caplog.text
    assert "personal text" not in caplog.text


@pytest.mark.anyio
async def test_timeout_and_blank():
    def slow(req):
        raise httpx.ReadTimeout("secret", request=req)

    api = service(slow)
    for text, key, msg in [
        ("hello", "key", "超时"),
        (" ", "key", "文本"),
        ("hi", "", "设置"),
    ]:
        with pytest.raises(SpeechError, match=msg):
            await anext(api.stream(text, SpeechOptions(key)))


@pytest.mark.anyio
async def test_backup_dns_only_on_connect_failure():
    requests = []

    def handler(req):
        requests.append(req.url.host)
        if req.url.host == "openspeech.bytedance.com":
            raise httpx.ConnectError("no route", request=req)
        if req.url.host == "dns.alidns.com":
            assert (
                req.method == "GET"
                and "X-Api-Key" not in req.headers
                and not req.content
            )
            return httpx.Response(
                200,
                json={
                    "Answer": [
                        {"type": 1, "data": "127.0.0.1"},
                        {"type": 1, "data": "1.1.1.1", "TTL": 60},
                    ]
                },
            )
        assert (
            req.headers["Host"]
            == req.extensions["sni_hostname"]
            == "openspeech.bytedance.com"
        )
        return httpx.Response(200, content=AUDIO + END)

    api = service(handler)
    for _ in range(2):
        assert (
            len([pcm async for pcm in api.stream("Hi", SpeechOptions("fixture"))]) == 1
        )
    assert requests == [
        "openspeech.bytedance.com",
        "dns.alidns.com",
        "1.1.1.1",
        "1.1.1.1",
    ]
