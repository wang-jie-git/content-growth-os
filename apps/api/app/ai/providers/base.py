"""AI provider adapter interface. Business code never imports a vendor SDK."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProviderResult:
    text: str
    parsed: dict[str, Any] | None
    provider: str
    model: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    request_id: str | None = None
    warnings: list[str] = field(default_factory=list)
    fallback_used: bool = False


class TaskCancelled(Exception):
    """Raised when a cancellation request actually terminated the request.

    Only raised by providers that genuinely aborted the HTTP call. Callers must not
    confuse this with "the user asked to cancel but the request kept running".
    """


class ProviderError_(Exception):
    """Raised by adapters; carries a machine-readable code for task records."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class AIProvider(ABC):
    name: str

    # Does this provider actually terminate an in-flight request when cancelled?
    # Declared explicitly so no caller can imply a capability that does not exist.
    cancel_capable: bool = False
    cancel_note: str = "该 Provider 不支持真正中断请求：取消只会阻止结果落库，服务端可能仍产生费用。"

    @property
    @abstractmethod
    def default_model(self) -> str: ...

    @abstractmethod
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
        """Ask for a JSON object conforming to ``json_schema``.

        ``should_cancel`` is polled while the request is in flight. Providers that can
        actually terminate the request (see ``CANCEL_SUPPORT``) must do so and raise
        ``TaskCancelled``; providers that cannot must say so via ``cancel_capability``
        instead of pretending the request stopped.
        """

    @abstractmethod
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
    ) -> ProviderResult: ...
