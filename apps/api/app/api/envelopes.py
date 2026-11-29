"""Response envelopes (blueprint §9)."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = None
    total: int = 0


class AiTaskAccepted(BaseModel):
    task_id: str
    status: str
    poll_url: str


def page(items: list[Any], total: int | None = None) -> dict[str, Any]:
    return {"items": items, "next_cursor": None, "total": total if total is not None else len(items)}
