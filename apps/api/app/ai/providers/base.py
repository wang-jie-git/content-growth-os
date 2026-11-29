"""AI provider adapter interface. Business code never imports a vendor SDK."""

from __future__ import annotations

from abc import ABC, abstractmethod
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


class ProviderError_(Exception):
    """Raised by adapters; carries a machine-readable code for task records."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class AIProvider(ABC):
    name: str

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
    ) -> ProviderResult:
        """Ask for a JSON object conforming to ``json_schema``."""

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
    ) -> ProviderResult: ...
