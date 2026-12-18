"""Brand Center endpoints (blueprint §8 'Brands')."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, status

from app.api.envelopes import AiTaskAccepted, Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.domains.ai_runtime import service as ai_service
from app.domains.brands import dna as dna_logic
from app.domains.brands import service
from app.domains.brands.schemas import (
    ApproveRequest,
    BrandCreate,
    BrandDetailOut,
    BrandListItem,
    BrandOut,
    BrandPatch,
    Completeness,
    ContextPreviewOut,
    DiffItem,
    GenerateDnaIn,
    InterviewAnswerIn,
    InterviewOut,
    ProfileOut,
    ProfileUpdate,
)

router = APIRouter(prefix="/workspaces/{workspace_id}/brands", tags=["brands"])


@router.get("", response_model=Page[BrandListItem])
def list_brands(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    include_archived: bool = False,
) -> Page[BrandListItem]:
    brands = service.list_brands(db, ctx.workspace.id, include_archived, limit=page.limit, offset=page.offset)
    total = service.count_brands(db, ctx.workspace.id, include_archived)
    items: list[BrandListItem] = []
    for b in brands:
        current = service.current_profile(db, b.id)
        latest = service.latest_profile(db, b.id)
        source = current or latest
        items.append(
            BrandListItem(
                **BrandOut.model_validate(b).model_dump(),
                current_version=current.version if current else None,
                latest_version=latest.version if latest else None,
                completeness_score=(source.completeness or {}).get("score") if source else None,
                essential_missing=(source.completeness or {}).get("essential_missing", []) if source else [],
            )
        )
    return Page(items=items, total=total, next_cursor=page.next_cursor(total))


@router.post("", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
def create_brand(payload: BrandCreate, db: DbSession, ctx: WsCtx) -> BrandOut:
    ctx.require("editor")
    brand = service.create_brand(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        name=payload.name,
        description=payload.description,
        industry=payload.industry,
        website=payload.website,
        facts=payload.facts,
    )
    return BrandOut.model_validate(brand)


@router.get("/{brand_id}", response_model=BrandDetailOut)
def get_brand(brand_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> BrandDetailOut:
    brand = service.get_brand(db, ctx.workspace.id, brand_id)
    current = service.current_profile(db, brand.id)
    latest = service.latest_profile(db, brand.id)
    interview = service.get_or_create_interview(db, ctx.workspace.id, brand.id, ctx.user.id)
    comp_source = current or latest
    return BrandDetailOut(
        brand=BrandOut.model_validate(brand),
        current_profile=ProfileOut.model_validate(current) if current else None,
        latest_profile=ProfileOut.model_validate(latest) if latest else None,
        profiles_count=len(service.list_profiles(db, ctx.workspace.id, brand.id)),
        completeness=Completeness(**comp_source.completeness) if comp_source else None,
        interview_progress={
            "answered": len(interview.answers),
            "total": len(interview.questions),
            "status": interview.status,
        },
    )


@router.patch("/{brand_id}", response_model=BrandOut)
def patch_brand(brand_id: uuid.UUID, payload: BrandPatch, db: DbSession, ctx: WsCtx) -> BrandOut:
    ctx.require("editor")
    brand = service.update_brand(
        db, workspace_id=ctx.workspace.id, brand_id=brand_id, user_id=ctx.user.id, patch=payload.model_dump(exclude_unset=True)
    )
    return BrandOut.model_validate(brand)


@router.post("/{brand_id}/archive", response_model=BrandOut)
def archive_brand(brand_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> BrandOut:
    ctx.require("admin")
    return BrandOut.model_validate(
        service.archive_brand(db, workspace_id=ctx.workspace.id, brand_id=brand_id, user_id=ctx.user.id)
    )


# ------------------------------------------------------------------ profiles
@router.get("/{brand_id}/profiles", response_model=Page[ProfileOut])
def list_profiles(brand_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Page[ProfileOut]:
    items = service.list_profiles(db, ctx.workspace.id, brand_id)
    return Page(items=[ProfileOut.model_validate(p) for p in items], total=len(items))


@router.post("/{brand_id}/profiles", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
def create_profile(brand_id: uuid.UUID, payload: ProfileUpdate, db: DbSession, ctx: WsCtx) -> ProfileOut:
    ctx.require("editor")
    profile = service.create_profile(
        db,
        workspace_id=ctx.workspace.id,
        brand_id=brand_id,
        user_id=ctx.user.id,
        profile_json=payload.profile_json,
        source="manual",
    )
    return ProfileOut.model_validate(profile)


@router.patch("/{brand_id}/profiles/{profile_id}", response_model=ProfileOut)
def update_profile(brand_id: uuid.UUID, profile_id: uuid.UUID, payload: ProfileUpdate, db: DbSession, ctx: WsCtx) -> ProfileOut:
    ctx.require("editor")
    profile = service.update_profile_draft(
        db,
        workspace_id=ctx.workspace.id,
        brand_id=brand_id,
        profile_id=profile_id,
        user_id=ctx.user.id,
        profile_json=payload.profile_json,
        expected_revision=payload.expected_revision,
    )
    return ProfileOut.model_validate(profile)


@router.post("/{brand_id}/profiles/{profile_id}/approve", response_model=ProfileOut)
def approve_profile(brand_id: uuid.UUID, profile_id: uuid.UUID, payload: ApproveRequest, db: DbSession, ctx: WsCtx) -> ProfileOut:
    ctx.require("admin")
    profile = service.approve_profile(
        db,
        workspace_id=ctx.workspace.id,
        brand_id=brand_id,
        profile_id=profile_id,
        user_id=ctx.user.id,
        override_reason=payload.override_reason,
    )
    return ProfileOut.model_validate(profile)


@router.post("/{brand_id}/profiles/{profile_id}/restore", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
def restore_profile(brand_id: uuid.UUID, profile_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> ProfileOut:
    ctx.require("editor")
    profile = service.restore_profile(
        db, workspace_id=ctx.workspace.id, brand_id=brand_id, profile_id=profile_id, user_id=ctx.user.id
    )
    return ProfileOut.model_validate(profile)


@router.get("/{brand_id}/profiles/{profile_id}/diff", response_model=Page[DiffItem])
def profile_diff(brand_id: uuid.UUID, profile_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Page[DiffItem]:
    profile = service.get_profile(db, ctx.workspace.id, brand_id, profile_id)
    current = service.current_profile(db, brand_id)
    items = service.summarize_diff(current.profile_json.get("dna") if current else None, profile.profile_json.get("dna", {}))
    return Page(items=[DiffItem(**i) for i in items], total=len(items))


# ----------------------------------------------------------------- interview
@router.get("/{brand_id}/interview", response_model=InterviewOut)
def get_interview(brand_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> InterviewOut:
    interview = service.get_or_create_interview(db, ctx.workspace.id, brand_id, ctx.user.id)
    return InterviewOut(
        id=interview.id,
        status=interview.status,
        questions=interview.questions,
        answers=interview.answers,
        answered=len(interview.answers),
        total=len(interview.questions),
    )


@router.post("/{brand_id}/interview/answers", response_model=InterviewOut)
def answer_interview(brand_id: uuid.UUID, payload: InterviewAnswerIn, db: DbSession, ctx: WsCtx) -> InterviewOut:
    ctx.require("editor")
    interview = service.answer_interview(
        db,
        workspace_id=ctx.workspace.id,
        brand_id=brand_id,
        user_id=ctx.user.id,
        question_key=payload.question_key,
        answer=payload.answer,
    )
    return InterviewOut(
        id=interview.id,
        status=interview.status,
        questions=interview.questions,
        answers=interview.answers,
        answered=len(interview.answers),
        total=len(interview.questions),
    )


# ----------------------------------------------------------------- AI tasks
@router.post("/{brand_id}/generate-dna", response_model=AiTaskAccepted, status_code=status.HTTP_202_ACCEPTED)
def generate_dna(brand_id: uuid.UUID, payload: GenerateDnaIn, db: DbSession, ctx: WsCtx) -> AiTaskAccepted:
    ctx.require("editor")
    brand = service.get_brand(db, ctx.workspace.id, brand_id)
    context = service.brand_context(db, brand)
    if payload.include_current and not context.get("current_dna"):
        context["current_dna"] = None
    instruction_parts = [
        "请基于以下品牌资料起草 Brand DNA 提案。",
        "品牌资料：",
        json.dumps(context, ensure_ascii=False, indent=2),
    ]
    if payload.instruction:
        instruction_parts.append(f"用户补充要求：{payload.instruction}")
    task = ai_service.create_task(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        task_type="brand_dna_generate",
        input_json={"instruction": "\n".join(instruction_parts), "brand_id": str(brand_id)},
        idempotency_key=None,
        subject_type="brand",
        subject_id=brand_id,
    )
    ai_service.dispatch(task)
    db.refresh(task)
    return AiTaskAccepted(
        task_id=str(task.id), status=task.status, poll_url=f"/api/v1/workspaces/{ctx.workspace.id}/ai-tasks/{task.id}"
    )


@router.get("/{brand_id}/context-preview", response_model=ContextPreviewOut)
def context_preview(brand_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> ContextPreviewOut:
    brand = service.get_brand(db, ctx.workspace.id, brand_id)
    return ContextPreviewOut(context=service.brand_context(db, brand))


@router.get("/{brand_id}/readiness")
def readiness(brand_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> dict[str, Any]:
    """Why can/can't this brand DNA version be approved right now."""
    latest = service.latest_profile(db, brand_id)
    if latest is None:
        return {"has_profile": False, "ready": False, "essential_missing": list(dna_logic.ESSENTIAL_KEYS)}
    return {
        "has_profile": True,
        "version": latest.version,
        "status": latest.status,
        "ready": latest.completeness.get("ready", False),
        "essential_missing": latest.completeness.get("essential_missing", []),
    }
