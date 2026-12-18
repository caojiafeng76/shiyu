"""翻译 Provider 抽象层：定义统一接口与结果类型。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class TranslateError(Exception):
    """翻译失败，message 为可直接展示给用户的中文提示。"""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.retryable = retryable


@dataclass(frozen=True)
class TranslateResult:
    """翻译结果。"""

    source_text: str
    translated_text: str
    model: str


class TranslateProvider(ABC):
    """翻译服务抽象基类。"""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider 名称，用于日志与 UI 展示。"""

    @abstractmethod
    async def translate(self, text: str, target_language: str) -> TranslateResult:
        """将 text 翻译为 target_language，失败时抛出 TranslateError。"""

    async def close(self) -> None:
        """释放底层连接资源，默认无操作。"""
