"""asyncio 运行器：在独立线程里跑一个常驻事件循环，供 Qt 主线程投递协程。"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Coroutine
from concurrent.futures import Future
from typing import Any

logger = logging.getLogger(__name__)


class AsyncRunner:
    """
    常驻 asyncio 事件循环。

    Qt 主线程调用 submit() 把协程投递进来，不阻塞 UI；
    httpx.AsyncClient 的连接池也因此能跨请求复用。
    """

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()

    def start(self) -> None:
        """启动事件循环线程，返回时循环已就绪。"""
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run, name="async-runner", daemon=True
        )
        self._thread.start()
        self._ready.wait(timeout=5)
        logger.info("asyncio 事件循环已启动")

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        loop.call_soon(self._ready.set)
        try:
            loop.run_forever()
        finally:
            # 取消残留任务后再关闭循环
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(
                    asyncio.gather(*pending, return_exceptions=True)
                )
            loop.close()
            logger.info("asyncio 事件循环已关闭")

    def submit(self, coro: Coroutine[Any, Any, Any]) -> Future[Any]:
        """把协程投递到事件循环，返回 concurrent.futures.Future。"""
        if self._loop is None or not self._loop.is_running():
            coro.close()
            raise RuntimeError("事件循环尚未启动")
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def run_sync(self, coro: Coroutine[Any, Any, Any], timeout: float = 5.0) -> Any:
        """同步等待协程完成，用于退出时的清理动作。"""
        return self.submit(coro).result(timeout=timeout)

    def stop(self) -> None:
        """停止事件循环并等待线程退出。"""
        if self._loop is None or self._thread is None:
            return
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)
        self._loop = None
        self._thread = None
