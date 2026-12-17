"""One shape for every connector answer.

CGOS never fabricates data. A connector either returns a value it really fetched, or it
returns a failure that names what went wrong. There is no "probably" state and no default
value standing in for a missing reading — an Agent that cannot get the weather must say
it could not, not guess a temperature.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

# Stable, small set so callers can branch without parsing prose.
ERROR_KINDS = (
    "blocked",  # guard refused (kill switch / disabled / breaker)
    "bad_request",  # the caller's parameters cannot be satisfied
    "unavailable",  # network, timeout, provider error
    "invalid_response",  # provider answered, but not with data we can trust
)

@dataclass(frozen=True)
class ConnectorResult:
    connector: str
    ok: bool
    error_kind: str | None = None
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    source_url: str | None = None
    fetched_at: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

def success(connector: str, *, data: dict[str, Any], source_url: str, fetched_at: datetime | None = None) -> ConnectorResult:
    moment = fetched_at or datetime.now(UTC)
    return ConnectorResult(
        connector=connector,
        ok=True,
        data=data,
        source_url=source_url,
        fetched_at=moment.isoformat(),
    )

def failure(connector: str, *, error_kind: str, message: str) -> ConnectorResult:
    if error_kind not in ERROR_KINDS:
        raise ValueError(f"未知的 error_kind：{error_kind}")
    return ConnectorResult(connector=connector, ok=False, error_kind=error_kind, message=message)
