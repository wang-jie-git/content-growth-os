"""OpenAI-compatible chat-completions adapter (works with Agnes, OpenAI, DeepSeek, vLLM…)."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from typing import Any

import httpx

from app.ai.providers.base import AIProvider, ProviderError_, ProviderResult, TaskCancelled


class OpenAICompatibleProvider(AIProvider):
    # Verified against a local delayed-response server: cancelling the asyncio task
    # resets the socket and the server never completes the response. This is *client*
    # termination only -- Agnes exposes no endpoint telling us it stopped billing.
    cancel_capable = True
    cancel_note = "取消会中断客户端连接；服务端是否停止生成与计费无法由本系统确认（Provider 未提供该接口）。"

    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        default_model: str,
        timeout: float = 120.0,
        max_tokens: int = 4096,
    ) -> None:
        if not api_key:
            raise ProviderError_(
                "PROVIDER_NOT_CONFIGURED",
                "未配置 LLM_API_KEY，无法调用模型。请在服务端 .env 设置后重启。",
            )
        self.name = name
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._default_model = default_model
        self._timeout = timeout
        self._max_tokens = max_tokens

    @property
    def default_model(self) -> str:
        return self._default_model

    def _post(self, payload: dict[str, Any], timeout: float, should_cancel: Callable[[], bool] | None = None) -> ProviderResult:
        """Synchronous entry point; cancellation needs asyncio to abort the socket.

        ``httpx`` 0.29 has no cancel handle on a blocking call: closing the client or
        the pool does not stop an in-flight request (measured), so the abort has to
        happen on the event loop where the transport can actually be torn down.
        """
        try:
            return asyncio.run(self._post_async(payload, timeout, should_cancel))
        except RuntimeError:
            # Already inside a loop (e.g. called from an async endpoint): run in a
            # worker thread so we never nest event loops.
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(lambda: asyncio.run(self._post_async(payload, timeout, should_cancel))).result()

    async def _post_async(
        self, payload: dict[str, Any], timeout: float, should_cancel: Callable[[], bool] | None
    ) -> ProviderResult:
        url = f"{self._base_url}/chat/completions"
        started = time.perf_counter()
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

        async with httpx.AsyncClient(timeout=timeout) as client:
            request = asyncio.create_task(client.post(url, headers=headers, json=payload))
            if should_cancel is not None:
                while not request.done():
                    if should_cancel():
                        request.cancel()
                        try:
                            await request
                        except (asyncio.CancelledError, Exception):
                            pass
                        raise TaskCancelled("已中断模型请求")
                    await asyncio.sleep(0.2)
            try:
                resp = await request
            except asyncio.CancelledError as exc:
                raise TaskCancelled("已中断模型请求") from exc
            except httpx.TimeoutException as exc:
                raise ProviderError_("TIMEOUT", f"模型请求超时（{timeout}s）", retryable=True) from exc
            except httpx.HTTPError as exc:
                raise ProviderError_("PROVIDER_UNREACHABLE", f"模型服务不可达：{exc}", retryable=True) from exc

        latency_ms = int((time.perf_counter() - started) * 1000)
        if resp.status_code == 429:
            raise ProviderError_("RATE_LIMIT", "模型服务限流", retryable=True)
        if resp.status_code >= 500:
            raise ProviderError_("PROVIDER_5XX", f"模型服务错误 {resp.status_code}", retryable=True)
        if resp.status_code >= 400:
            raise ProviderError_("PROVIDER_4XX", f"模型请求被拒绝 {resp.status_code}: {resp.text[:300]}")

        data = resp.json()
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError_("PROVIDER_BAD_RESPONSE", "模型返回结构无法解析") from exc

        usage = data.get("usage") or {}
        result = ProviderResult(
            text=text,
            parsed=None,
            provider=self.name,
            model=data.get("model") or payload.get("model", ""),
            latency_ms=latency_ms,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            request_id=data.get("id"),
        )
        if choice.get("finish_reason") == "length":
            result.warnings.append("输出被 max_tokens 截断")
        return result

    def generate_structured(
        self,
        *,
        system: str,
        user: str,
        json_schema: dict[str, Any],
        model: str | None = None,
        temperature: float = 0.4,
        max_tokens: int | None = None,
        timeout: float | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> ProviderResult:
        payload = {
            "model": model or self._default_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens or self._max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "agent_output", "strict": True, "schema": json_schema},
            },
        }
        result = self._post(payload, timeout or self._timeout, should_cancel)
        result.parsed = _extract_json(result.text)
        if result.parsed is None:
            # An empty body is a transient provider fault: measured on Agnes, the same
            # request succeeds when retried (7 of 8 identical calls returned a full
            # body). Content that is present but not JSON is deterministic, so retrying
            # only burns money.
            empty = not (result.text or "").strip()
            raise ProviderError_(
                "OUTPUT_EMPTY" if empty else "OUTPUT_NOT_JSON",
                "模型返回空内容" if empty else "模型输出不是合法 JSON",
                retryable=empty,
            )
        return result

    def generate_text(
        self,
        *,
        system: str,
        user: str,
        model: str | None = None,
        temperature: float = 0.4,
        max_tokens: int | None = None,
        timeout: float | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> ProviderResult:
        payload = {
            "model": model or self._default_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens or self._max_tokens,
        }
        return self._post(payload, timeout or self._timeout, should_cancel)


def _extract_json(text: str) -> dict[str, Any] | None:
    """Tolerate ```json fences or leading prose around a JSON object."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1]
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]
    try:
        value = json.loads(stripped)
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        start, end = stripped.find("{"), stripped.rfind("}")
        if start != -1 and end > start:
            try:
                value = json.loads(stripped[start : end + 1])
                return value if isinstance(value, dict) else None
            except json.JSONDecodeError:
                return None
        return None
