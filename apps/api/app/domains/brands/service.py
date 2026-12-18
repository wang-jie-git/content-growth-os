"""Brand Center service: CRUD, versioned DNA, approval, restore, interview.

Invariants enforced here (not in routes):
- AI output never becomes canonical without human approval.
- Approval supersedes the previous approved version atomically (single approved row).
- Restore is non-destructive: it creates a new draft version.
- Everything is workspace-scoped; lookups outside the workspace look like "not found".
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains import audit
from app.domains.brands import dna as dna_logic
from app.domains.brands.models import Brand, BrandInterview, BrandProfile

INTERVIEW_QUESTIONS: list[dict[str, str]] = [
    {"key": "business", "label": "现在这门生意具体在做什么？", "hint": "门店 / 线上 / 批发 / 定制？主营品类是什么？"},
    {"key": "customer", "label": "最常来的顾客是谁？", "hint": "年龄、职业、身高体型、消费习惯，越具体越好"},
    {"key": "pain", "label": "她们最常抱怨、最犹豫的是什么？", "hint": "原话最好，比如「试了十件没一件合适」"},
    {"key": "different", "label": "顾客为什么选你而不是别家？", "hint": "是搭配能力、版型、服务，还是别的？"},
    {"key": "proof", "label": "有什么真实可查的凭据？", "hint": "经营年限、回头客比例、媒体、合作方；没有就跳过"},
    {"key": "goal", "label": "接下来 6–12 个月最想达成的目标？", "hint": "例如「让到店客单价提升 30%」"},
    {"key": "voice", "label": "你希望账号说话是什么调子？", "hint": "专业可信？亲切像朋友？克制高级？"},
    {"key": "constraint", "label": "有什么不能碰的？", "hint": "不能承诺的东西、不想出镜、不能透露的价格…"},
]


# ------------------------------------------------------------------ brands
def get_brand(db: Session, workspace_id: uuid.UUID, brand_id: uuid.UUID) -> Brand:
    brand = db.scalar(select(Brand).where(Brand.id == brand_id, Brand.workspace_id == workspace_id))
    if brand is None:
        raise NotFound("品牌不存在")
    return brand


def _brand_filters(workspace_id: uuid.UUID, include_archived: bool) -> list[Any]:
    clauses: list[Any] = [Brand.workspace_id == workspace_id]
    if not include_archived:
        clauses.append(Brand.status == "active")
    return clauses


def list_brands(
    db: Session,
    workspace_id: uuid.UUID,
    include_archived: bool = False,
    *,
    limit: int = 20,
    offset: int = 0,
) -> list[Brand]:
    stmt = (
        select(Brand)
        .where(*_brand_filters(workspace_id, include_archived))
        .order_by(Brand.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_brands(db: Session, workspace_id: uuid.UUID, include_archived: bool = False) -> int:
    return int(
        db.scalar(select(func.count()).select_from(Brand).where(*_brand_filters(workspace_id, include_archived))) or 0
    )


def create_brand(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str,
    description: str | None,
    industry: str | None,
    website: str | None,
    facts: dict[str, Any] | None = None,
) -> Brand:
    name = name.strip()
    if not name:
        raise ValidationFailed("品牌名不能为空")
    exists = db.scalar(select(func.count()).select_from(Brand).where(Brand.workspace_id == workspace_id, Brand.name == name))
    if exists:
        raise Conflict(f"已存在同名品牌「{name}」")
    brand = Brand(
        workspace_id=workspace_id,
        name=name,
        description=description,
        industry=industry,
        website=website,
        created_by=user_id,
        facts=facts or {},
    )
    db.add(brand)
    db.flush()
    audit.record(
        db, workspace_id=workspace_id, action="brand.created", entity_type="brand", entity_id=brand.id, actor_user_id=user_id
    )
    db.commit()
    return brand


def update_brand(
    db: Session, *, workspace_id: uuid.UUID, brand_id: uuid.UUID, user_id: uuid.UUID, patch: dict[str, Any]
) -> Brand:
    brand = get_brand(db, workspace_id, brand_id)
    if brand.status == "archived":
        raise Conflict("已归档品牌不可编辑")
    changed: dict[str, Any] = {}
    for field in ("name", "description", "industry", "website"):
        if field in patch and patch[field] != getattr(brand, field):
            if field == "name":
                new_name = (patch[field] or "").strip()
                if not new_name:
                    raise ValidationFailed("品牌名不能为空")
                dup = db.scalar(
                    select(func.count())
                    .select_from(Brand)
                    .where(Brand.workspace_id == workspace_id, Brand.name == new_name, Brand.id != brand.id)
                )
                if dup:
                    raise Conflict(f"已存在同名品牌「{new_name}」")
            changed[field] = {"from": getattr(brand, field), "to": patch[field]}
            setattr(brand, field, patch[field])
    if "facts" in patch and isinstance(patch["facts"], dict):
        changed["facts"] = {"keys": sorted(patch["facts"].keys())}
        merged = dict(brand.facts)
        for key, value in patch["facts"].items():
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
        brand.facts = merged
    if changed:
        audit.record(
            db,
            workspace_id=workspace_id,
            action="brand.updated",
            entity_type="brand",
            entity_id=brand.id,
            actor_user_id=user_id,
            metadata=changed,
        )
    db.commit()
    return brand


def archive_brand(db: Session, *, workspace_id: uuid.UUID, brand_id: uuid.UUID, user_id: uuid.UUID) -> Brand:
    brand = get_brand(db, workspace_id, brand_id)
    if brand.status == "archived":
        return brand
    brand.status = "archived"
    brand.archived_at = datetime.now(UTC)
    audit.record(
        db, workspace_id=workspace_id, action="brand.archived", entity_type="brand", entity_id=brand.id, actor_user_id=user_id
    )
    db.commit()
    return brand


# --------------------------------------------------------------- profiles
def _next_version(db: Session, brand_id: uuid.UUID) -> int:
    current = db.scalar(select(func.max(BrandProfile.version)).where(BrandProfile.brand_id == brand_id))
    return int(current or 0) + 1


def list_profiles(db: Session, workspace_id: uuid.UUID, brand_id: uuid.UUID) -> list[BrandProfile]:
    get_brand(db, workspace_id, brand_id)
    return list(db.scalars(select(BrandProfile).where(BrandProfile.brand_id == brand_id).order_by(BrandProfile.version.desc())))


def current_profile(db: Session, brand_id: uuid.UUID) -> BrandProfile | None:
    """The canonical DNA: the approved version with the highest number."""
    return db.scalar(
        select(BrandProfile)
        .where(BrandProfile.brand_id == brand_id, BrandProfile.status == "approved")
        .order_by(BrandProfile.version.desc())
    )


def latest_profile(db: Session, brand_id: uuid.UUID) -> BrandProfile | None:
    return db.scalar(select(BrandProfile).where(BrandProfile.brand_id == brand_id).order_by(BrandProfile.version.desc()))


def get_profile(db: Session, workspace_id: uuid.UUID, brand_id: uuid.UUID, profile_id: uuid.UUID) -> BrandProfile:
    profile = db.scalar(
        select(BrandProfile).where(
            BrandProfile.id == profile_id, BrandProfile.brand_id == brand_id, BrandProfile.workspace_id == workspace_id
        )
    )
    if profile is None:
        raise NotFound("品牌档案版本不存在")
    return profile


def _validate_profile_json(payload: dict[str, Any]) -> dict[str, Any]:
    parsed = dna_logic.ProfilePayload.model_validate(payload)
    return {"dna": dna_logic.normalize(parsed.dna.model_dump()), "meta": parsed.meta}


def create_profile(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    brand_id: uuid.UUID,
    user_id: uuid.UUID,
    profile_json: dict[str, Any],
    summary: str | None = None,
    source: str = "manual",
    task_id: uuid.UUID | None = None,
    restored_from_id: uuid.UUID | None = None,
) -> BrandProfile:
    brand = get_brand(db, workspace_id, brand_id)
    if brand.status == "archived":
        raise Conflict("已归档品牌不能新建版本")
    normalized = _validate_profile_json(profile_json)
    comp = dna_logic.completeness(normalized["dna"])
    profile = BrandProfile(
        workspace_id=workspace_id,
        brand_id=brand_id,
        version=_next_version(db, brand_id),
        profile_json=normalized,
        summary=summary,
        completeness=comp,
        status="draft",
        source=source,
        task_id=task_id,
        restored_from_id=restored_from_id,
        created_by=user_id,
    )
    db.add(profile)
    db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="brand.profile_created",
        entity_type="brand_profile",
        entity_id=profile.id,
        actor_user_id=user_id,
        metadata={"brand_id": str(brand_id), "version": profile.version, "source": source},
    )
    db.commit()
    return profile


def update_profile_draft(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    brand_id: uuid.UUID,
    profile_id: uuid.UUID,
    user_id: uuid.UUID,
    profile_json: dict[str, Any],
    expected_revision: int | None = None,
) -> BrandProfile:
    profile = get_profile(db, workspace_id, brand_id, profile_id)
    if profile.status != "draft":
        raise Conflict("只有草稿版本可以编辑；已批准版本请新建版本", details={"status": profile.status})
    if expected_revision is not None and expected_revision != profile.revision:
        raise Conflict(
            "这份品牌资料已被其他人改过，你的保存会覆盖他们的修改",
            details={"expected_revision": expected_revision, "current_revision": profile.revision},
        )
    normalized = _validate_profile_json(profile_json)
    profile.profile_json = normalized
    profile.completeness = dna_logic.completeness(normalized["dna"])
    profile.revision += 1
    audit.record(
        db,
        workspace_id=workspace_id,
        action="brand.profile_edited",
        entity_type="brand_profile",
        entity_id=profile.id,
        actor_user_id=user_id,
        metadata={"version": profile.version, "revision": profile.revision},
    )
    db.commit()
    return profile


def approve_profile(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    brand_id: uuid.UUID,
    profile_id: uuid.UUID,
    user_id: uuid.UUID,
    override_reason: str | None = None,
) -> BrandProfile:
    profile = get_profile(db, workspace_id, brand_id, profile_id)
    if profile.status == "approved":
        return profile
    if profile.status == "superseded":
        raise Conflict("该版本已被更新版本取代，无法再批准")
    comp = dna_logic.completeness(profile.profile_json.get("dna", {}))
    if not comp["ready"]:
        if not override_reason:
            raise Conflict(
                "核心段落仍缺失，需先补全或填写审批理由",
                details={"essential_missing": comp["essential_missing"]},
            )
        profile.profile_json = {
            **profile.profile_json,
            "meta": {**profile.profile_json.get("meta", {}), "approval_override": override_reason},
        }
    # single-approved invariant: supersede the previous canonical version
    previous = current_profile(db, brand_id)
    if previous is not None and previous.id != profile.id:
        previous.status = "superseded"
        previous.approved = False
    profile.status = "approved"
    profile.approved = True
    profile.approved_at = datetime.now(UTC)
    profile.approved_by = user_id
    profile.completeness = comp
    audit.record(
        db,
        workspace_id=workspace_id,
        action="brand.profile_approved",
        entity_type="brand_profile",
        entity_id=profile.id,
        actor_user_id=user_id,
        metadata={
            "version": profile.version,
            "superseded_version": previous.version if previous else None,
            "override": bool(override_reason),
        },
    )
    # Redline 12: a new canonical DNA invalidates work reasoned from the old one.
    # Re-approving the same version changes nothing, so it triggers no cascade.
    if previous is None or previous.id != profile.id:
        from app.domains.staleness import service as staleness

        staleness.cascade_brand_profile_change(
            db,
            workspace_id=workspace_id,
            brand_id=brand_id,
            new_version=profile.version,
            previous_version=previous.version if previous else None,
            user_id=user_id,
        )
    db.commit()
    return profile


def restore_profile(
    db: Session, *, workspace_id: uuid.UUID, brand_id: uuid.UUID, profile_id: uuid.UUID, user_id: uuid.UUID
) -> BrandProfile:
    source = get_profile(db, workspace_id, brand_id, profile_id)
    restored = create_profile(
        db,
        workspace_id=workspace_id,
        brand_id=brand_id,
        user_id=user_id,
        profile_json=source.profile_json,
        summary=f"从 v{source.version} 恢复",
        source="restored",
        restored_from_id=source.id,
    )
    audit.record(
        db,
        workspace_id=workspace_id,
        action="brand.profile_restored",
        entity_type="brand_profile",
        entity_id=restored.id,
        actor_user_id=user_id,
        metadata={"from_version": source.version, "new_version": restored.version},
    )
    db.commit()
    return restored


# -------------------------------------------------------------- interview
def get_or_create_interview(db: Session, workspace_id: uuid.UUID, brand_id: uuid.UUID, user_id: uuid.UUID) -> BrandInterview:
    get_brand(db, workspace_id, brand_id)
    interview = db.scalar(
        select(BrandInterview)
        .where(BrandInterview.brand_id == brand_id, BrandInterview.workspace_id == workspace_id)
        .order_by(BrandInterview.created_at.desc())
    )
    if interview:
        return interview
    interview = BrandInterview(
        workspace_id=workspace_id, brand_id=brand_id, questions=INTERVIEW_QUESTIONS, answers=[], created_by=user_id
    )
    db.add(interview)
    db.commit()
    return interview


def answer_interview(
    db: Session, *, workspace_id: uuid.UUID, brand_id: uuid.UUID, user_id: uuid.UUID, question_key: str, answer: str | None
) -> BrandInterview:
    interview = get_or_create_interview(db, workspace_id, brand_id, user_id)
    known = {q["key"] for q in interview.questions}
    if question_key not in known:
        raise ValidationFailed(f"未知问题：{question_key}")
    answers = [a for a in interview.answers if a.get("key") != question_key]
    if answer is not None and answer.strip():
        answers.append({"key": question_key, "answer": answer.strip(), "answered_at": datetime.now(UTC).isoformat()})
    interview.answers = answers
    if len(answers) >= len(known):
        interview.status = "completed"
        interview.completed_at = datetime.now(UTC)
    else:
        interview.status = "active"
        interview.completed_at = None
    db.commit()
    return interview


def brand_context(db: Session, brand: Brand) -> dict[str, Any]:
    """What goes into the model prompt: brand facts + interview + current DNA + gaps."""
    interview = db.scalar(
        select(BrandInterview).where(BrandInterview.brand_id == brand.id).order_by(BrandInterview.created_at.desc())
    )
    current = current_profile(db, brand.id)
    labels = {q["key"]: q["label"] for q in INTERVIEW_QUESTIONS}
    return {
        "brand": {
            "name": brand.name,
            "description": brand.description,
            "industry": brand.industry,
            "website": brand.website,
        },
        "facts": brand.facts or {},
        "interview": [
            {"question": labels.get(a["key"], a["key"]), "answer": a["answer"]} for a in (interview.answers if interview else [])
        ],
        "current_dna": current.profile_json.get("dna") if current else None,
        "current_dna_version": current.version if current else None,
        "missing_sections": current.completeness.get("essential_missing") if current else list(dna_logic.ESSENTIAL_KEYS),
    }


def summarize_diff(old: dict[str, Any] | None, new: dict[str, Any]) -> list[dict[str, Any]]:
    """Section-level diff between two DNA snapshots for the approval UI."""
    out: list[dict[str, Any]] = []
    for spec in dna_logic.SECTIONS:
        old_v = (old or {}).get(spec.key)
        new_v = new.get(spec.key)
        if old_v != new_v:
            out.append({"key": spec.key, "label": spec.label, "before": old_v, "after": new_v})
    return out
