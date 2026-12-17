"""Staleness schemas (ADR-0042 redline 12)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class StaleMarkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    object_type: str
    object_id: uuid.UUID
    reason: str | None
    status: str
    detected_at: datetime
    cleared_at: datetime | None
    cleared_by: uuid.UUID | None
    cleared_basis: str | None
    # Filled by the endpoint so a blocked user can see what changed, not just a UUID.
    event_summary: str | None = None

class ClearMarkIn(BaseModel):
    # Human re-check evidence. Required: redline 12 forbids silent one-click clearing.
    basis: str = Field(min_length=1, max_length=2000)

class ExternalChangeEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    change_type: str
    entity_type: str
    entity_id: uuid.UUID | None
    summary: str | None
    occurred_at: datetime
