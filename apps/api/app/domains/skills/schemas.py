"""Skill API contracts. Unknown fields (including client-computed hashes) are rejected."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

OutputSchemaName = Literal["content_strategy", "topic_batch", "script", "script_review", "platform_copy"]


class ExampleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: dict[str, Any]
    output: dict[str, Any] | None = None
    note: str | None = Field(default=None, max_length=1000)


class SkillCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_key: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    version: int = Field(ge=1, le=100000)
    title: str = Field(min_length=1, max_length=160)
    instruction: str = Field(min_length=1, max_length=12000)
    output_schema_name: OutputSchemaName
    input_schema: dict[str, Any] = Field(default_factory=dict)
    rubric: dict[str, Any]
    examples: list[ExampleIn] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def _safe_payload(self) -> SkillCreateIn:
        from app.domains.skills.service import validate_declarative_payload

        validate_declarative_payload(self.input_schema, label="input_schema")
        return self


class SkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    skill_key: str
    version: int
    title: str
    output_schema_name: str
    content_sha256: str
    created_at: datetime
    updated_at: datetime


class SkillDetail(SkillOut):
    instruction: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    rubric: dict[str, Any]
    examples: list[dict[str, Any]]


class SkillBindingCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_key: str = Field(min_length=1, max_length=64)
    skill_id: uuid.UUID
    enabled: bool = True


class SkillBindingPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class SkillBindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_key: str
    skill_id: uuid.UUID
    skill_key: str
    skill_version: int
    skill_content_sha256: str
    enabled: bool
    created_at: datetime
    updated_at: datetime


class SkillBundleInstallIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bundle: Literal[
        "starter-creation-skills-v1",
        "platform-specific-creation-skills-v1",
    ]
