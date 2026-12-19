"""Content service: topic → script, versioning, state machine.

Rules kept here (not in endpoints, not in prompts):
- a content row is created from a *selected* topic, and that topic is marked converted;
- every edit creates a new immutable version and points ``current_version_id`` at it;
- state transitions follow WORKFLOW.md; a script with blockers cannot be marked ready;
- nothing publishes itself.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains import audit
from app.domains.content import script as script_logic
from app.domains.content.models import Content, ContentVersion
from app.domains.projects.models import ContentPillar, ContentProject, ProjectStrategy
from app.domains.topics.models import Topic
from app.workflows.definitions import CONTENT_TRANSITIONS
from app.workflows.engine import transition

DEFAULT_CONTENT_TYPE: dict[str, str] = {
    "short_video": "short_video",
    "image_text": "carousel",
    "long_post": "article",
}

def _project_dna_version(db: Session, project: ContentProject | None) -> int | None:
    """Approved DNA version this project's brand is on (ADR-0042 provenance)."""
    if project is None:
        return None
    from app.domains.brands import service as brand_service

    profile = brand_service.current_profile(db, project.brand_id)
    return profile.version if profile else None


def get_content(db: Session, workspace_id: uuid.UUID, content_id: uuid.UUID) -> Content:
    content = db.scalar(select(Content).where(Content.id == content_id, Content.workspace_id == workspace_id))
    if content is None:
        raise NotFound("内容不存在")
    return content


def _content_filters(workspace_id: uuid.UUID, project_id: uuid.UUID | None, status: str | None) -> list[Any]:
    clauses: list[Any] = [Content.workspace_id == workspace_id]
    if project_id:
        clauses.append(Content.project_id == project_id)
    if status:
        clauses.append(Content.status == status)
    return clauses


def list_contents(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[Content]:
    stmt = (
        select(Content)
        .where(*_content_filters(workspace_id, project_id, status))
        .order_by(Content.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_contents(
    db: Session, workspace_id: uuid.UUID, *, project_id: uuid.UUID | None = None, status: str | None = None
) -> int:
    filters = _content_filters(workspace_id, project_id, status)
    return int(db.scalar(select(func.count()).select_from(Content).where(*filters)) or 0)


def current_version(db: Session, content: Content) -> ContentVersion | None:
    if content.current_version_id is None:
        return None
    return db.get(ContentVersion, content.current_version_id)


def list_versions(db: Session, content_id: uuid.UUID, *, limit: int | None = None, offset: int = 0) -> list[ContentVersion]:
    stmt = (
        select(ContentVersion)
        .where(ContentVersion.content_id == content_id)
        .order_by(ContentVersion.version.desc())
        .offset(offset)
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt))


def count_versions(db: Session, content_id: uuid.UUID) -> int:
    return int(db.scalar(select(func.count()).select_from(ContentVersion).where(ContentVersion.content_id == content_id)) or 0)


def previous_version(db: Session, content_id: uuid.UUID, version: ContentVersion) -> ContentVersion | None:
    """The version this one was derived from (None for the first)."""
    return db.scalar(
        select(ContentVersion)
        .where(ContentVersion.content_id == content_id, ContentVersion.version < version.version)
        .order_by(ContentVersion.version.desc())
    )


def get_version(db: Session, workspace_id: uuid.UUID, content_id: uuid.UUID, version_id: uuid.UUID) -> ContentVersion:
    version = db.scalar(
        select(ContentVersion).where(
            ContentVersion.id == version_id,
            ContentVersion.content_id == content_id,
            ContentVersion.workspace_id == workspace_id,
        )
    )
    if version is None:
        raise NotFound("版本不存在")
    return version


def create_from_topic(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    topic_id: uuid.UUID,
    user_id: uuid.UUID,
    title: str | None = None,
) -> Content:
    topic = db.scalar(select(Topic).where(Topic.id == topic_id, Topic.workspace_id == workspace_id))
    if topic is None:
        raise NotFound("选题不存在")
    if topic.status != "selected":
        raise Conflict("只有已选中的选题才能转为内容", details={"status": topic.status})
    existing = db.scalar(select(Content).where(Content.topic_id == topic.id, Content.workspace_id == workspace_id))
    if existing is not None:
        raise Conflict("该选题已经生成过内容", details={"content_id": str(existing.id)})

    project = db.get(ContentProject, topic.project_id)
    content = Content(
        workspace_id=workspace_id,
        project_id=topic.project_id,
        topic_id=topic.id,
        pillar_id=topic.pillar_id,
        title=(title or topic.title)[:300],
        content_type=DEFAULT_CONTENT_TYPE.get(topic.format, "short_video"),
        platform=project.primary_platform if project else "shipinhao",
        objective=topic.content_goal,
        status="draft",
        # Provenance: which DNA version the topic's reasoning came from (ADR-0042).
        source_dna_version=_project_dna_version(db, project),
        created_by=user_id,
    )
    db.add(content)
    db.flush()

    transition(
        db,
        entity="topic",
        current_state="selected",
        target_state="converted",
        workspace_id=workspace_id,
        entity_id=topic.id,
        actor_user_id=user_id,
    )
    topic.status = "converted"
    topic.converted_at = datetime.now(UTC)

    # Seed version 1 from the topic so the editor is never a blank page.
    seed = script_logic.normalize(
        {
            "title": topic.title,
            "hook": topic.hook_idea,
            "outline": topic.key_points,
            "target_duration_seconds": 45 if content.content_type == "short_video" else 0,
        }
    )
    version = ContentVersion(
        workspace_id=workspace_id,
        content_id=content.id,
        version=1,
        content_json=seed,
        plain_text=script_logic.to_plain_text(seed),
        change_summary="由选题初始化",
        source="topic",
        created_by=user_id,
    )
    db.add(version)
    db.flush()
    content.current_version_id = version.id

    audit.record(
        db,
        workspace_id=workspace_id,
        action="content.created",
        entity_type="content",
        entity_id=content.id,
        actor_user_id=user_id,
        metadata={"topic_id": str(topic.id)},
    )
    db.commit()
    return content


def create_version(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    user_id: uuid.UUID,
    content_json: dict[str, Any],
    change_summary: str | None = None,
    source: str = "manual",
    task_id: uuid.UUID | None = None,
) -> ContentVersion:
    content = get_content(db, workspace_id, content_id)
    if content.status in ("approved", "published", "analyzed", "archived"):
        # Editing an approved piece is allowed but must reopen review, not silently mutate it.
        if content.status in ("published", "analyzed", "archived"):
            raise Conflict("已发布/已归档内容不可再生成新版本")
    normalized = script_logic.normalize(content_json)
    if not normalized["title"]:
        raise ValidationFailed("版本缺少标题")

    next_version = (
        int(db.scalar(select(func.max(ContentVersion.version)).where(ContentVersion.content_id == content_id)) or 0) + 1
    )
    version = ContentVersion(
        workspace_id=workspace_id,
        content_id=content_id,
        version=next_version,
        content_json=normalized,
        plain_text=script_logic.to_plain_text(normalized),
        change_summary=change_summary,
        source=source,
        task_id=task_id,
        created_by=user_id,
    )
    db.add(version)
    db.flush()
    content.current_version_id = version.id
    if content.status in ("approved", "review", "ready"):
        content.status = "draft"  # new content must pass review again
    audit.record(
        db,
        workspace_id=workspace_id,
        action="content.version_created",
        entity_type="content",
        entity_id=content.id,
        actor_user_id=user_id,
        metadata={"version": next_version, "source": source},
    )
    db.commit()
    return version


def restore_version(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    version_id: uuid.UUID,
    user_id: uuid.UUID,
) -> ContentVersion:
    """Restore creates a brand-new version from a prior snapshot (never overwrites history)."""
    target = get_version(db, workspace_id, content_id, version_id)
    return create_version(
        db,
        workspace_id=workspace_id,
        content_id=content_id,
        user_id=user_id,
        content_json=dict(target.content_json),
        change_summary=f"恢复自 v{target.version}",
        source="restore",
    )


def change_status(db: Session, *, workspace_id: uuid.UUID, content_id: uuid.UUID, user_id: uuid.UUID, target: str) -> Content:
    content = get_content(db, workspace_id, content_id)
    if target not in CONTENT_TRANSITIONS.get(content.status, set()):
        raise Conflict(
            f"内容不能从 {content.status} 变为 {target}",
            details={"from": content.status, "to": target, "allowed": sorted(CONTENT_TRANSITIONS.get(content.status, set()))},
        )
    version = current_version(db, content)
    if target in ("ready", "review") and version is not None:
        report = script_logic.completeness(version.content_json, content_type=content.content_type)
        if report["blockers"]:
            raise Conflict("脚本还不完整，无法进入下一步", details={"blockers": report["blockers"]})
    if target in ("approved", "scheduled"):
        # Redline 12 first: a brand fact changed after this piece was written, so any
        # existing review was made against facts that no longer hold. Reporting that
        # before "no review yet" is the more useful answer, and the honest one.
        from app.domains.staleness import service as staleness

        marks = staleness.open_marks_for(db, workspace_id=workspace_id, object_type="content", object_id=content.id)
        if marks:
            raise Conflict(
                f"品牌与平台信息已变更，需先核对再{'批准' if target == 'approved' else '排期'}",
                details=staleness.block_details(db, workspace_id=workspace_id, marks=marks),
            )
    if target == "approved":
        # Approval is a human status decision, but it can only follow a recorded
        # pass for the exact version that is about to become approved.
        from app.domains.reviews.service import approval_check

        check = approval_check(db, workspace_id, content)
        if not check["approval_ready"]:
            raise Conflict(
                check["approval_blockers"][0],
                details={"blockers": check["approval_blockers"], "version_id": str(version.id) if version else None},
            )

    transition(
        db,
        entity="content",
        current_state=content.status,
        target_state=target,
        workspace_id=workspace_id,
        entity_id=content.id,
        actor_user_id=user_id,
    )
    content.status = target
    if target == "archived":
        content.archived_at = datetime.now(UTC)
    if target == "published":
        content.actual_published_at = datetime.now(UTC)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="content.status_changed",
        entity_type="content",
        entity_id=content.id,
        actor_user_id=user_id,
        metadata={"to": target},
    )
    db.commit()
    return content


def patch_meta(
    db: Session, *, workspace_id: uuid.UUID, content_id: uuid.UUID, user_id: uuid.UUID, patch: dict[str, Any]
) -> Content:
    content = get_content(db, workspace_id, content_id)
    changed: list[str] = []
    for field in ("title", "content_type", "platform", "objective", "planned_shoot_at", "planned_publish_at", "publish_url"):
        if field in patch and patch[field] is not None:
            setattr(content, field, patch[field])
            changed.append(field)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="content.updated",
        entity_type="content",
        entity_id=content.id,
        actor_user_id=user_id,
        metadata={"fields": changed},
    )
    db.commit()
    return content


def script_context(db: Session, content: Content) -> dict[str, Any]:
    """Everything the script writer needs, with the honesty flags baked in."""
    from app.domains.brands import service as brand_service
    from app.domains.brands.models import Brand

    project = db.get(ContentProject, content.project_id)
    brand = db.get(Brand, project.brand_id) if project else None
    dna = brand_service.current_profile(db, project.brand_id) if project else None
    strategy = db.scalar(
        select(ProjectStrategy)
        .where(ProjectStrategy.project_id == content.project_id, ProjectStrategy.status == "approved")
        .order_by(ProjectStrategy.version.desc())
    )
    pillar = db.get(ContentPillar, content.pillar_id) if content.pillar_id else None
    topic = db.get(Topic, content.topic_id) if content.topic_id else None
    return {
        "brand": {"name": brand.name if brand else None, "dna": dna.profile_json.get("dna") if dna else None},
        "project": {
            "name": project.name if project else None,
            "primary_platform": project.primary_platform if project else None,
            "market": project.market if project else None,
            "locale": project.locale if project else None,
            "buyer_type": project.buyer_type if project else None,
        },
        "strategy": strategy.strategy_json if strategy else None,
        "pillar": {"name": pillar.name, "description": pillar.description} if pillar else None,
        "topic": {
            "title": topic.title if topic else content.title,
            "premise": topic.premise if topic else "",
            "hook": topic.hook_idea if topic else "",
            "key_points": topic.key_points if topic else [],
            "evidence_notes": topic.evidence_notes if topic else [],
        }
        if topic
        else None,
        "content": {
            "title": content.title,
            "content_type": content.content_type,
            "platform": content.platform,
            "objective": content.objective,
        },
    }
