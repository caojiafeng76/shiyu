"""豆包语音合成 2.0，按顺序返回单声道 PCM 音频。"""

from __future__ import annotations

import base64
import ipaddress
import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import aclosing
from dataclasses import dataclass, field

import httpx
from langdetect import DetectorFactory, LangDetectException, detect_langs

DetectorFactory.seed = 0

logger = logging.getLogger(__name__)

ENDPOINT = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
SAMPLE_RATE = 24000
ZH_VOICES = {
    "甜美桃子": "zh_female_tianmeitaozi_uranus_bigtts",
    "小何": "zh_female_xiaohe_uranus_bigtts",
    "Vivi": "zh_female_vv_uranus_bigtts",
    "云舟": "zh_male_m191_uranus_bigtts",
}
EN_VOICES = {
    "Dacey": "en_female_dacey_uranus_bigtts",
    "Tim": "en_male_tim_uranus_bigtts",
    "Stokie": "en_female_stokie_uranus_bigtts",
}
DEFAULT_ZH = ZH_VOICES["甜美桃子"]
DEFAULT_EN = EN_VOICES["Dacey"]
RATES = {"-50%": -50, "-25%": -25, "+0%": 0, "+25%": 25, "+50%": 50, "+100%": 100}
_DONE = 20000000


class SpeechError(Exception):
    """可直接显示的提示，不能包含接口返回的原文或密钥。"""


@dataclass(frozen=True, slots=True)
class SpeechOptions:
    key: str = field(repr=False)
    zh_voice: str = DEFAULT_ZH
    en_voice: str = DEFAULT_EN
    rate: str = "+0%"


def split_text(text: str, limit: int = 1024) -> Iterator[str]:
    """按 UTF-8 字节预算分段，优先在句尾或空白处断开，保留原文。"""
    if limit < 4:
        raise ValueError("分段上限过小")
    start = 0
    while start < len(text):
        size = 0
        sentence = space = start
        for pos in range(start, len(text)):
            char = text[pos]
            size += len(char.encode("utf-8"))
            if size > limit:
                break
            if char in "。！？!?\n" or (
                char == "." and text[pos + 1 : pos + 2].isspace()
            ):
                sentence = pos + 1
            if char.isspace() or char in "，,；;":
                space = pos + 1
        else:
            yield text[start:]
            return
        end = sentence if sentence > start else space if space > start else pos
        if not text[start:end].strip():
            end = pos
        yield text[start:end]
        start = end


def _language(text: str) -> str:
    """中英混排统一使用中文音色，其他语种让豆包识别。"""
    if re.search(r"[\u3040-\u30ff\uac00-\ud7af]", text):
        return "auto"
    if re.search(r"[\u3400-\u9fff\uf900-\ufaff]", text):
        return "zh"
    if not re.search("[a-zA-Z]", text):
        return "auto" if any(c.isalpha() for c in text) else "zh"
    # 短英文单词检测误差大，默认美式英文。长句区分法、西等拉丁字母语种。
    non_ascii = any(c.isalpha() and not c.isascii() for c in text)
    if not non_ascii and len(text.split()) < 2:
        return "en"
    try:
        best = detect_langs(text)[0]
    except LangDetectException:
        return "auto" if non_ascii else "en"
    if best.lang == "en" and best.prob > 0.5:
        return "en"
    return "auto" if non_ascii or best.prob > 0.8 else "en"


def _payload(part: str, language: str, options: SpeechOptions) -> dict:
    params = {
        "text": part,
        "speaker": options.en_voice if language == "en" else options.zh_voice,
        "audio_params": {
            "format": "pcm",
            "sample_rate": SAMPLE_RATE,
            "speech_rate": RATES.get(options.rate, 0),
        },
    }
    if language == "auto":
        params["additions"] = json.dumps({"enable_auto_language_recognition": True})
    return {"req_params": params}


def _failure(status: int, data: dict) -> SpeechError:
    detail = data.get("header") if isinstance(data.get("header"), dict) else data
    code = str(detail.get("code", ""))
    msg = str(detail.get("message", "")).lower()
    logger.warning(
        "豆包朗读失败 HTTP %d，业务码 %s", status, code if code.isdecimal() else "-"
    )
    if (
        any(
            word in msg for word in ("quota", "balance", "insufficient", "额度", "余额")
        )
        or status == 402
    ):
        return SpeechError("豆包额度不足，请检查余额")
    if "speaker" in msg or "resource" in msg or "音色" in msg:
        return SpeechError("请检查豆包 2.0 和音色权限")
    if status in (401, 403) or "auth" in msg or "api key" in msg:
        return SpeechError("豆包 API Key 无效或未授权")
    if status == 429 or "concurren" in msg:
        return SpeechError("豆包请求频繁，请稍后重试")
    if code == "40402003":
        return SpeechError("豆包朗读文本过长")
    return SpeechError("豆包合成失败，请稍后重试")


async def _audio(response: httpx.Response) -> AsyncIterator[bytes]:
    if not response.is_success:
        await response.aread()
        try:
            error = response.json()
        except ValueError:
            error = {}
        raise _failure(response.status_code, error if isinstance(error, dict) else {})

    # HTTP 分块与 JSON 边界无关，一个网络包可能包含半个或多个对象。
    decoder = json.JSONDecoder()
    buf = ""
    received = False
    async for chunk in response.aiter_text():
        buf = (buf + chunk).lstrip()
        while buf:
            try:
                obj, end = decoder.raw_decode(buf)
            except json.JSONDecodeError:
                if len(buf) > 8 * 1024 * 1024:
                    raise SpeechError("豆包响应格式异常") from None
                break
            buf = buf[end:].lstrip()
            if not isinstance(obj, dict):
                raise SpeechError("豆包响应格式异常")
            code = obj.get("code", 0)
            if code not in (0, _DONE):
                raise _failure(response.status_code, obj)
            if obj.get("data"):
                try:
                    pcm = base64.b64decode(obj["data"], validate=True)
                except (ValueError, TypeError):
                    raise SpeechError("豆包音频数据损坏") from None
                received = True
                yield pcm
            if code == _DONE:
                if not received:
                    raise SpeechError("豆包未返回音频")
                return
    raise SpeechError("豆包语音流中断，请重试")


class DoubaoTtsService:
    """每次朗读复用一个连接池，取消任务时释放响应和连接。"""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._route: tuple[str, float] | None = None

    async def _connect(
        self, client: httpx.AsyncClient, headers: dict[str, str], body: dict
    ) -> httpx.Response:
        """仅在连接建立失败时切换解析，发送请求后绝不重试计费操作。"""
        url = httpx.URL(ENDPOINT)
        host = url.host

        async def send(ip: str | None = None) -> httpx.Response:
            request = client.build_request(
                "POST",
                url.copy_with(host=ip) if ip else url,
                headers={**headers, "Host": host},
                json=body,
                extensions={"sni_hostname": host},
            )
            return await client.send(request, stream=True)

        if self._route and self._route[1] > time.monotonic():
            try:
                return await send(self._route[0])
            except (httpx.ConnectError, httpx.ConnectTimeout):
                self._route = None
        try:
            return await send()
        except (httpx.ConnectError, httpx.ConnectTimeout) as original:
            # 部分代理的本地 DNS 返回不可达的 CDN 节点。仅查询固定域名，
            # 不携带语音请求头、凭证或文本，备用地址仍按原域名校验证书。
            logger.info("豆包语音连接失败，尝试备用域名解析")
            try:
                dns = await client.get(
                    "https://dns.alidns.com/resolve",
                    params={"name": host, "type": "A"},
                    timeout=4,
                )
                dns.raise_for_status()
                records = dns.json().get("Answer", [])
                ips = [
                    (str(ip), max(1, min(300, int(rec.get("TTL", 10)))))
                    for rec in records
                    if rec.get("type") == 1
                    and (ip := ipaddress.IPv4Address(rec["data"])).is_global
                    and not ip.is_multicast
                ]
            except (httpx.HTTPError, AttributeError, KeyError, TypeError, ValueError):
                raise original from None
            for ip, ttl in ips[:2]:
                try:
                    response = await send(ip)
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    continue
                self._route = (ip, time.monotonic() + ttl)
                return response
            raise original

    async def stream(self, text: str, options: SpeechOptions) -> AsyncIterator[bytes]:
        text = text.strip()
        if not text:
            raise SpeechError("没有可朗读的文本")
        key = options.key.strip()
        if not key:
            raise SpeechError("请在设置中填写豆包语音 API Key")
        if not key.isascii() or not key.isprintable() or " " in key:
            raise SpeechError("豆包 API Key 格式错误")
        language = _language(text)
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=httpx.Timeout(30, connect=3)
            ) as client:
                for part in split_text(text):
                    if not part.strip():
                        continue
                    headers = {
                        "X-Api-Key": key,
                        "X-Api-Resource-Id": "seed-tts-2.0",
                        "X-Api-Request-Id": str(uuid.uuid4()),
                    }
                    response = await self._connect(
                        client, headers, _payload(part, language, options)
                    )
                    async with aclosing(response):
                        async for pcm in _audio(response):
                            yield pcm
        except httpx.TimeoutException:
            raise SpeechError("豆包合成超时，请检查网络") from None
        except httpx.HTTPError:
            raise SpeechError("豆包网络连接失败，请重试") from None
