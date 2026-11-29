"""Production plan schemas. plan_json field names follow blueprint §7.12."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ShotIn(BaseModel):
    shot: str = ""
    duration: int = 0
    dialogue: str = ""
    visual: str = ""
    framing: str = ""
    b_roll: str = ""


class PlanJsonIn(BaseModel):
    shoot_mode: str = ""
    estimated_duration: int = 0
    locations: list[str] = Field(default_factory=list)
    props: list[str] = Field(default_factory=list)
    shot_list: list[ShotIn] = Field(default_factory=list)
    b_roll: list[str] = Field(default_factory=list)
    edit_notes: str = ""
    subtitle_notes: str = ""
    cover_idea: str = ""


class PlanStatusIn(BaseModel):
    status: str


class ChecklistToggleIn(BaseModel):
    is_done: bool


class ChecklistItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    details: str | None
    sort_order: int
    is_done: bool
    completed_at: datetime | None


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content_id: uuid.UUID
    version: int
    plan_json: dict[str, Any]
    status: str
    updated_at: datetime


class Readiness(BaseModel):
    ready: bool
    blockers: list[str]
    warnings: list[str]
    shot_count: int
    total_duration: int


class PlanDetailOut(BaseModel):
    plan: PlanOut
    checklist: list[ChecklistItemOut]
    readiness: Readiness
    conflicts: list[str]
    script_duration: int
