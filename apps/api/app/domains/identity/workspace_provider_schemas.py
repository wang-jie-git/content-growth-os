"""API schemas for workspace-owned provider connections (ADR-0036)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MODEL_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:/+@-]{0,119}$"


class WorkspaceProviderConnectionIn(BaseModel):
    """Write payload. An empty ``api_key`` means "keep the existing encrypted key"."""

    model_config = ConfigDict(extra="forbid")

    provider: Literal["openai_compatible"] = "openai_compatible"
    base_url: str = Field(..., min_length=8, max_length=512)
    api_key: str = Field(default="", max_length=1024)
    default_model: str = Field(..., min_length=1, max_length=120, pattern=MODEL_PATTERN)
    fast_model: str = Field(..., min_length=1, max_length=120, pattern=MODEL_PATTERN)
    enabled: bool = False


class WorkspaceProviderConnectionOut(BaseModel):
    """Read payload. Secrets are never returned, not even masked."""

    provider: str
    base_url: str
    has_api_key: bool
    default_model: str
    fast_model: str
    enabled: bool
    source: Literal["deployment", "workspace"]
    can_edit: bool
