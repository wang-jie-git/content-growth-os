"""Structured JSON logging with secret redaction."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

_REDACT_KEYS = re.compile(
    r"(password|passwd|secret|token|authorization|api[_-]?key|refresh_token|access_token)",
    re.IGNORECASE,
)
_BEARER = re.compile(r"(sk-[A-Za-z0-9_\-]{4})[A-Za-z0-9_\-]+")


def redact(value: Any) -> Any:
    """Recursively redact secrets from dict/list payloads before logging or persisting."""
    if isinstance(value, dict):
        return {k: ("***" if _REDACT_KEYS.search(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return _BEARER.sub(r"\1***", value)
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key in ("request_id", "user_id", "workspace_id", "task_id", "path", "status_code"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
            if get_settings_is_prod():
                payload.pop("exc")
        return json.dumps(redact(payload), ensure_ascii=False)


def get_settings_is_prod() -> bool:
    from app.core.config import get_settings

    return get_settings().app_env == "prod"


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    logging.getLogger("uvicorn.access").propagate = False
