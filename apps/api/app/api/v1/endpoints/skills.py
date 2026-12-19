"""Versioned Agent Skills (V1.1 Phase 2 backend only).

Skill edits create immutable versions; bindings form a per-Agent allow list. Neither
endpoint can grant tools, alter approval policy, or write business data.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.domains.skills import service
from app.domains.skills.schemas import (
    SkillBindingCreateIn,
    SkillBindingOut,
    SkillBindingPatchIn,
    SkillBundleInstallIn,
    SkillCreateIn,
    SkillDetail,
    SkillOut,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["agent-skills"])


def _binding_out(pair: tuple) -> SkillBindingOut:
    binding, skill = pair
    return SkillBindingOut(
        id=binding.id,
        agent_key=binding.agent_key,
        skill_id=binding.skill_id,
        skill_key=skill.skill_key,
        skill_version=skill.version,
        skill_content_sha256=skill.content_sha256,
        enabled=binding.enabled,
        created_at=binding.created_at,
        updated_at=binding.updated_at,
    )


@router.get("/agent-skill-catalog", response_model=list[dict[str, str]])
def list_catalog(ctx: WsCtx) -> list[dict[str, str]]:
    return service.load_allowed_catalog()


@router.post("/agent-skill-bundles/install", response_model=list[SkillOut], status_code=status.HTTP_201_CREATED)
def install_skill_bundle(payload: SkillBundleInstallIn, db: DbSession, ctx: WsCtx) -> list[SkillOut]:
    ctx.require("admin")
    from app.domains.skills.bundles import install_bundle

    return [
        SkillOut.model_validate(skill)
        for skill in install_bundle(db=db, workspace_id=ctx.workspace.id, user_id=ctx.user.id, bundle=payload.bundle)
    ]


@router.get("/agent-skills", response_model=Page[SkillOut])
def list_skills(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    skill_key: str | None = None,
) -> Page[SkillOut]:
    items, total = service.list_skills(db, ctx.workspace.id, skill_key=skill_key, limit=page.limit, offset=page.offset)
    return Page(items=[SkillOut.model_validate(s) for s in items], total=total, next_cursor=page.next_cursor(total))


@router.post("/agent-skills", response_model=SkillDetail, status_code=status.HTTP_201_CREATED)
def create_skill(payload: SkillCreateIn, db: DbSession, ctx: WsCtx) -> SkillDetail:
    ctx.require("admin")
    return SkillDetail.model_validate(service.create_skill(db, workspace_id=ctx.workspace.id, user_id=ctx.user.id, data=payload))


@router.get("/agent-skills/{skill_id}", response_model=SkillDetail)
def get_skill(skill_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> SkillDetail:
    return SkillDetail.model_validate(service.get_skill(db, ctx.workspace.id, skill_id))


@router.get("/agent-skill-bindings", response_model=Page[SkillBindingOut])
def list_bindings(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    agent_key: str | None = None,
) -> Page[SkillBindingOut]:
    rows, total = service.list_bindings(db, ctx.workspace.id, agent_key=agent_key, limit=page.limit, offset=page.offset)
    return Page(items=[_binding_out(row) for row in rows], total=total, next_cursor=page.next_cursor(total))


@router.post("/agent-skill-bindings", response_model=SkillBindingOut, status_code=status.HTTP_201_CREATED)
def create_binding(payload: SkillBindingCreateIn, db: DbSession, ctx: WsCtx) -> SkillBindingOut:
    ctx.require("admin")
    binding = service.create_binding(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        agent_key=payload.agent_key,
        skill_id=payload.skill_id,
        enabled=payload.enabled,
    )
    return _binding_out((binding, service.get_skill(db, ctx.workspace.id, binding.skill_id)))


@router.patch("/agent-skill-bindings/{binding_id}", response_model=SkillBindingOut)
def patch_binding(
    binding_id: uuid.UUID, payload: SkillBindingPatchIn, db: DbSession, ctx: WsCtx
) -> SkillBindingOut:
    ctx.require("admin")
    binding = service.set_binding_enabled(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        binding_id=binding_id,
        enabled=payload.enabled,
    )
    return _binding_out((binding, service.get_skill(db, ctx.workspace.id, binding.skill_id)))
