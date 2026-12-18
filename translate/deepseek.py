"""DeepSeek 翻译实现：调用 /chat/completions 接口。"""

from __future__ import annotations

import logging

import httpx

from translate.base import TranslateError, TranslateProvider, TranslateResult

logger = logging.getLogger(__name__)

API_URL = "https://api.deepseek.com/chat/completions"
TIMEOUT_SECONDS = 15.0
MAX_TEXT_LENGTH = 5000

SYSTEM_PROMPT_TEMPLATE = (
    "你是专业翻译，将用户输入翻译成{target_language}，只返回译文，不加解释、不加引号。"
    "若输入已是{target_language}，则翻译成英文。"
)


class DeepSeekProvider(TranslateProvider):
    """DeepSeek Chat API 翻译 Provider。"""

    def __init__(self, api_key: str, model: str = "deepseek-chat") -> None:
        self._api_key = api_key
        self._model = model
        self._client: httpx.AsyncClient | None = None

    @property
    def name(self) -> str:
        return f"DeepSeek({self._model})"

    def _get_client(self) -> httpx.AsyncClient:
        """惰性创建客户端，复用连接池。"""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=TIMEOUT_SECONDS)
        return self._client

    async def translate(self, text: str, target_language: str) -> TranslateResult:
        stripped = text.strip()
        if not stripped:
            raise TranslateError("没有捕获到文本")
        if not self._api_key.strip():
            raise TranslateError("未配置 API Key，请在设置中填写")
        if len(stripped) > MAX_TEXT_LENGTH:
            raise TranslateError(
                f"文本过长（{len(stripped)} 字），最多 {MAX_TEXT_LENGTH} 字"
            )

        payload = {
            "model": self._model,
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT_TEMPLATE.format(
                        target_language=target_language
                    ),
                },
                {"role": "user", "content": stripped},
            ],
            "stream": False,
            "temperature": 1.3,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            response = await self._get_client().post(
                API_URL, json=payload, headers=headers
            )
        except httpx.TimeoutException as exc:
            logger.warning("DeepSeek 请求超时：%s", exc)
            raise TranslateError("请求超时，请检查网络", retryable=True) from exc
        except httpx.HTTPError as exc:
            logger.warning("DeepSeek 网络错误：%s", exc)
            raise TranslateError("网络连接失败", retryable=True) from exc

        self._raise_for_status(response)

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError) as exc:
            logger.error("DeepSeek 响应解析失败：%s", response.text[:200])
            raise TranslateError("接口返回格式异常") from exc

        return TranslateResult(
            source_text=stripped,
            translated_text=content.strip(),
            model=self._model,
        )

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        """按 DeepSeek 文档将 HTTP 状态码映射为可读中文提示。"""
        if response.is_success:
            return

        messages = {
            400: "请求格式错误",
            401: "API Key 无效，请检查设置",
            402: "账户余额不足，请前往 DeepSeek 充值",
            422: "请求参数错误",
            429: "请求过于频繁，请稍后再试",
            500: "DeepSeek 服务器故障，请稍后再试",
            503: "DeepSeek 服务器繁忙，请稍后再试",
        }
        code = response.status_code
        message = messages.get(code, f"接口返回错误（HTTP {code}）")
        retryable = code in (429, 500, 503)
        logger.warning("DeepSeek HTTP %s：%s", code, response.text[:200])
        raise TranslateError(message, retryable=retryable)

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
