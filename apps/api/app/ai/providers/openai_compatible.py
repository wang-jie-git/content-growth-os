"""OpenAI-compatible chat-completions adapter (works with Agnes, OpenAI, DeepSeek, vLLM…)."""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from app.ai.providers.base import AIProvider, ProviderError_, ProviderResult


class OpenAICompatibleProvider(AIProvider):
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

    def _post(self, payload: dict[str, Any], timeout: float) -> ProviderResult:
        url = f"{self._base_url}/chat/completions"
        started = time.perf_counter()
        try:
            resp = httpx.post(
                url,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=timeout,
            )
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
        result = self._post(payload, timeout or self._timeout)
        result.parsed = _extract_json(result.text)
        if result.parsed is None:
            raise ProviderError_("OUTPUT_NOT_JSON", "模型输出不是合法 JSON", retryable=False)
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
        return self._post(payload, timeout or self._timeout)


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
