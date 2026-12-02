"""Pydantic request/response schemas for identity & workspaces."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=160)
    workspace_name: str | None = Field(default=None, max_length=160)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ProfilePatch(BaseModel):
    """Only the display name is editable here; changing the login email is out of scope."""

    display_name: str | None = Field(default=None, max_length=160)


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str | None
    is_active: bool
    created_at: datetime


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    timezone: str
    created_at: datetime


class MembershipOut(BaseModel):
    workspace: WorkspaceOut
    role: str


class MeOut(BaseModel):
    user: UserOut
    memberships: list[MembershipOut]


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    timezone: str = Field(default="Asia/Shanghai", max_length=64)


class WorkspacePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    timezone: str | None = Field(default=None, max_length=64)


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_kind: str
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class MessageOut(BaseModel):
    message: str
