"""Knowledge schemas (ADR-0005)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field


class KnowledgeCreateIn(BaseModel):
    scope_type: str = Field(default="workspace")
    scope_id: uuid.UUID | None = None
    category: str
    title: str = Field(min_length=1, max_length=240)
    body: str = Field(min_length=1)
    confidence: str = "low"
    expires_at: datetime | None = None


class KnowledgeStatusIn(BaseModel):
    status: str


class KnowledgeUpdateIn(BaseModel):
    """Partial update of user-editable metadata.

    ``status``, provenance and approval identity are deliberately absent: status goes
    through the approval endpoint and provenance is owned by the producing service.
    """

    title: str | None = Field(default=None, min_length=1, max_length=240)
    body: str | None = Field(default=None, min_length=1)
    category: str | None = None
    confidence: str | None = Field(default=None, min_length=1, max_length=16)
    scope_type: str | None = None
    scope_id: uuid.UUID | None = None
    expires_at: datetime | None = None


class KnowledgeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scope_type: str
    scope_id: uuid.UUID | None
    category: str
    title: str
    body: str
    source_type: str
    source_ids: list[str]
    confidence: str
    status: str
    expires_at: datetime | None
    approved_at: datetime | None
    created_at: datetime
    embedding: list[float] | None = Field(default=None, exclude=True)
    embedding_model: str | None = None

    @computed_field
    @property
    def embedding_status(self) -> str:
        from app.domains.knowledge import semantic

        return semantic.status_for(self, self.category)
