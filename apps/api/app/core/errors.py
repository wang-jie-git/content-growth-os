"""Typed application errors and the single error-response shape.

Contract (blueprint §8):
    {"error": {"code": "...", "message": "...", "details": {}}}
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status_code: int = 400
    code: str = "APP_ERROR"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_payload(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "details": self.details}}


class ValidationFailed(AppError):
    status_code = 422
    code = "VALIDATION_ERROR"


class Unauthorized(AppError):
    status_code = 401
    code = "UNAUTHORIZED"


class Forbidden(AppError):
    status_code = 403
    code = "FORBIDDEN"


class NotFound(AppError):
    status_code = 404
    code = "NOT_FOUND"


class Conflict(AppError):
    status_code = 409
    code = "CONFLICT"


class InvalidStateTransition(AppError):
    status_code = 409
    code = "INVALID_STATE_TRANSITION"


class RateLimited(AppError):
    status_code = 429
    code = "RATE_LIMITED"


class BudgetExceeded(AppError):
    status_code = 409
    code = "AI_BUDGET_EXCEEDED"


class RegressionBlocked(AppError):
    status_code = 409
    code = "AGENT_REGRESSION_BLOCKED"


class AgentToolDenied(AppError):
    status_code = 403
    code = "AGENT_TOOL_DENIED"


class ProviderError(AppError):
    status_code = 502
    code = "PROVIDER_ERROR"


class NotImplementedYet(AppError):
    status_code = 501
    code = "NOT_IMPLEMENTED"
