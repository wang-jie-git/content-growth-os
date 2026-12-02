"""API schemas for §27.10 five-type memory lifecycle."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field


class MemoryCreateIn(BaseModel):
    memory_type: str
    scope_type: str = "workspace"
    scope_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=1)
    confidence: str = Field(default="medium", min_length=1, max_length=16)
    expires_at: datetime | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)


class MemoryUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    content: str | None = Field(default=None, min_length=1)
    confidence: str | None = Field(default=None, min_length=1, max_length=16)
    scope_type: str | None = None
    scope_id: uuid.UUID | None = None
    expires_at: datetime | None = None
    provenance: dict[str, Any] | None = None


class MemoryStatusIn(BaseModel):
    approval_status: str
    expires_at: datetime | None = None


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    memory_type: str
    scope_type: str
    scope_id: uuid.UUID | None
    title: str
    content: str
    provenance: dict[str, Any]
    confidence: str
    approval_status: str
    reviewed_at: datetime | None
    expires_at: datetime | None
    source_task_id: uuid.UUID | None
    created_at: datetime
    embedding: list[float] | None = Field(default=None, exclude=True)
    embedding_model: str | None = None

    @computed_field
    @property
    def embedding_status(self) -> str:
        from app.domains.knowledge import semantic

        return semantic.status_for(self, self.memory_type)
