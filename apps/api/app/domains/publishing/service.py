"""Assets, publishing records, metrics and the calendar projection."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains import audit
from app.domains.content import service as content_service
from app.domains.content.models import Content
from app.domains.content.platform_copy import latest_platform_copy
from app.domains.production.models import ProductionPlan
from app.domains.publishing import readiness as readiness_logic
from app.domains.publishing.models import Asset, PublishingRecord
from app.storage import (
    asset_type_for,
    complete_metadata,
    new_storage_key,
    signed_upload_url,
    validate_upload,
)


# ------------------------------------------------------------------ assets
def _asset_filters(
    workspace_id: uuid.UUID,
    *,
    asset_type: str | None,
    project_id: uuid.UUID | None,
    content_id: uuid.UUID | None,
    query: str | None,
) -> list[Any]:
    clauses: list[Any] = [Asset.workspace_id == workspace_id, Asset.deleted_at.is_(None)]
    if asset_type:
        clauses.append(Asset.asset_type == asset_type)
    if project_id:
        clauses.append(Asset.project_id == project_id)
    if content_id:
        clauses.append(Asset.content_id == content_id)
    if query:
        like = f"%{query}%"
        clauses.append(or_(Asset.filename.ilike(like), Asset.tags.cast("text").ilike(like)))
    return clauses


def list_assets(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    asset_type: str | None = None,
    project_id: uuid.UUID | None = None,
    content_id: uuid.UUID | None = None,
    query: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[Asset]:
    stmt = (
        select(Asset)
        .where(*_asset_filters(workspace_id, asset_type=asset_type, project_id=project_id, content_id=content_id, query=query))
        .order_by(Asset.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_assets(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    asset_type: str | None = None,
    project_id: uuid.UUID | None = None,
    content_id: uuid.UUID | None = None,
    query: str | None = None,
) -> int:
    filters = _asset_filters(workspace_id, asset_type=asset_type, project_id=project_id, content_id=content_id, query=query)
    return int(db.scalar(select(func.count()).select_from(Asset).where(*filters)) or 0)


def get_asset(db: Session, workspace_id: uuid.UUID, asset_id: uuid.UUID) -> Asset:
    asset = db.scalar(select(Asset).where(Asset.id == asset_id, Asset.workspace_id == workspace_id, Asset.deleted_at.is_(None)))
    if asset is None:
        raise NotFound("素材不存在")
    return asset


def create_upload(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    filename: str,
    mime_type: str,
    size_bytes: int,
    project_id: uuid.UUID | None = None,
    content_id: uuid.UUID | None = None,
    brand_id: uuid.UUID | None = None,
    tags: list[str] | None = None,
    source: str | None = None,
    usage_rights_notes: str | None = None,
) -> tuple[Asset, dict[str, Any]]:
    validate_upload(filename, mime_type, size_bytes)
    key = new_storage_key(workspace_id, filename)
    asset = Asset(
        workspace_id=workspace_id,
        brand_id=brand_id,
        project_id=project_id,
        content_id=content_id,
        filename=filename[:255],
        storage_key=key,
        mime_type=mime_type,
        size_bytes=size_bytes,
        asset_type=asset_type_for(mime_type),
        tags=[str(t).strip() for t in (tags or []) if str(t).strip()],
        source=source,
        usage_rights_notes=usage_rights_notes,
        created_by=user_id,
    )
    db.add(asset)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="asset.upload_started",
        entity_type="asset",
        entity_id=asset.id,
        actor_user_id=user_id,
        metadata={"filename": filename, "mime": mime_type},
    )
    db.commit()
    return asset, signed_upload_url(key, mime_type=mime_type)


def complete_upload(db: Session, *, workspace_id: uuid.UUID, asset_id: uuid.UUID, user_id: uuid.UUID) -> Asset:
    asset = get_asset(db, workspace_id, asset_id)
    actual = complete_metadata(asset.storage_key)
    asset.size_bytes = actual
    audit.record(
        db,
        workspace_id=workspace_id,
        action="asset.uploaded",
        entity_type="asset",
        entity_id=asset.id,
        actor_user_id=user_id,
        metadata={"size_bytes": actual},
    )
    db.commit()
    return asset


def asset_download_url(asset: Asset) -> str:
    from app.storage import signed_download_url

    return str(signed_download_url(asset.storage_key)["download_url"])


def _resolve_asset_links(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None,
    content_id: uuid.UUID | None,
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    """Keep an asset's project/content link inside its workspace and mutually consistent."""
    if content_id is not None:
        content = content_service.get_content(db, workspace_id, content_id)
        if project_id is not None and project_id != content.project_id:
            raise ValidationFailed("素材关联的内容不属于指定项目")
        return content.project_id, content.id
    if project_id is not None:
        from app.domains.projects import service as project_service

        project_service.get_project(db, workspace_id, project_id)
        return project_id, None
    return None, None


def patch_asset(db: Session, *, workspace_id: uuid.UUID, asset_id: uuid.UUID, user_id: uuid.UUID, patch: dict[str, Any]) -> Asset:
    asset = get_asset(db, workspace_id, asset_id)
    if "content_id" in patch or "project_id" in patch:
        project_id, content_id = _resolve_asset_links(
            db,
            workspace_id,
            project_id=patch.get("project_id"),
            content_id=patch.get("content_id"),
        )
        if project_id is None and patch.get("project_id") is None:
            # Unlinking a content should not leave a stale project link behind.
            patch = {**patch, "project_id": None, "content_id": None}
        else:
            patch = {**patch, "project_id": project_id, "content_id": content_id}
    for field in ("tags", "source", "usage_rights_notes", "content_id", "project_id"):
        if field in patch:
            setattr(asset, field, patch[field])
    audit.record(
        db,
        workspace_id=workspace_id,
        action="asset.updated",
        entity_type="asset",
        entity_id=asset.id,
        actor_user_id=user_id,
        metadata={"fields": list(patch)},
    )
    db.commit()
    return asset


def delete_asset(db: Session, *, workspace_id: uuid.UUID, asset_id: uuid.UUID, user_id: uuid.UUID) -> Asset:
    asset = get_asset(db, workspace_id, asset_id)
    asset.deleted_at = datetime.now(UTC)  # soft delete
    audit.record(
        db,
        workspace_id=workspace_id,
        action="asset.deleted",
        entity_type="asset",
        entity_id=asset.id,
        actor_user_id=user_id,
        metadata={},
    )
    db.commit()
    return asset


# ------------------------------------------------------------------ readiness
def readiness(db: Session, workspace_id: uuid.UUID, content_id: uuid.UUID) -> dict[str, Any]:
    content = content_service.get_content(db, workspace_id, content_id)
    version = content_service.current_version(db, content)
    plan = db.scalar(
        select(ProductionPlan).where(ProductionPlan.content_id == content_id, ProductionPlan.workspace_id == workspace_id)
    )
    assets = [
        {"id": str(a.id), "asset_type": a.asset_type, "tags": a.tags, "filename": a.filename}
        for a in list_assets(db, workspace_id, content_id=content_id, limit=100, offset=0)
    ]
    from app.domains.publishing import requests as publish_requests

    platform_copy = latest_platform_copy(db, workspace_id, content_id, content.platform)
    result = readiness_logic.evaluate(
        content=content,
        script=version.content_json if version else None,
        plan_status=plan.status if plan else None,
        assets=assets,
        approved=content.status in ("approved", "scheduled"),
        platform=content.platform,
        platform_copy=platform_copy,
        connector=publish_requests.connector_status(content.platform),
    )
    # Redline 12: publishing is manual, so this checklist is the last place the system
    # can say "a fact you built this on has changed". It blocks like any other check.
    from app.domains.staleness import service as staleness

    marks = staleness.open_marks_for(db, workspace_id=workspace_id, object_type="content", object_id=content_id)
    if marks:
        detail = "；".join((m.reason or "需重新核对") for m in marks[:2])
        stale_check = {
            "key": "stale",
            "label": "品牌/平台变更后已重新核对",
            "ok": False,
            "detail": detail,
            "blocking": True,
        }
        result["checks"].insert(0, stale_check)
        result["blockers"].insert(0, f"{stale_check['label']}：{detail}")
        result["ready"] = False
        result["stale_marks"] = staleness.block_details(db, workspace_id=workspace_id, marks=marks)["stale_marks"]
    return result


# ------------------------------------------------------------------ publishing
def record_publish(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    user_id: uuid.UUID,
    platform: str,
    published_at: datetime,
    post_url: str | None,
    account_name: str | None,
    notes: str | None,
) -> PublishingRecord:
    content = content_service.get_content(db, workspace_id, content_id)
    if content.status not in ("approved", "scheduled", "published"):
        raise Conflict(
            "只有已批准或已排期的内容才能登记发布结果",
            details={"status": content.status},
        )
    if not post_url and not notes:
        raise ValidationFailed("请至少填写发布链接或备注，以便日后复盘可追溯")

    record = PublishingRecord(
        workspace_id=workspace_id,
        content_id=content_id,
        platform=platform,
        published_at=published_at,
        post_url=post_url,
        account_name=account_name,
        notes=notes,
        created_by=user_id,
    )
    db.add(record)
    db.flush()
    if content.status != "published":
        content_service.change_status(db, workspace_id=workspace_id, content_id=content_id, user_id=user_id, target="published")
    content.actual_published_at = published_at
    content.publish_url = post_url
    audit.record(
        db,
        workspace_id=workspace_id,
        action="publishing.recorded",
        entity_type="publishing_record",
        entity_id=record.id,
        actor_user_id=user_id,
        metadata={"platform": platform, "manual": True},
    )
    db.commit()
    return record


def _record_filters(workspace_id: uuid.UUID, content_id: uuid.UUID | None) -> list[Any]:
    clauses: list[Any] = [PublishingRecord.workspace_id == workspace_id]
    if content_id:
        clauses.append(PublishingRecord.content_id == content_id)
    return clauses


def list_records(
    db: Session,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID | None = None,
    *,
    limit: int = 20,
    offset: int = 0,
) -> list[PublishingRecord]:
    stmt = (
        select(PublishingRecord)
        .where(*_record_filters(workspace_id, content_id))
        .order_by(PublishingRecord.published_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_records(db: Session, workspace_id: uuid.UUID, content_id: uuid.UUID | None = None) -> int:
    return int(
        db.scalar(select(func.count()).select_from(PublishingRecord).where(*_record_filters(workspace_id, content_id))) or 0
    )


# ------------------------------------------------------------------ calendar
def calendar(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    start: datetime,
    end: datetime,
    project_id: uuid.UUID | None = None,
    platform: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """One row per content per date kind, so the calendar can show all three distinctly."""
    stmt = select(Content).where(Content.workspace_id == workspace_id)
    if project_id:
        stmt = stmt.where(Content.project_id == project_id)
    if platform:
        stmt = stmt.where(Content.platform == platform)
    if status:
        stmt = stmt.where(Content.status == status)
    stmt = stmt.where(
        or_(
            and_(Content.planned_shoot_at.isnot(None), Content.planned_shoot_at >= start, Content.planned_shoot_at <= end),
            and_(Content.planned_publish_at.isnot(None), Content.planned_publish_at >= start, Content.planned_publish_at <= end),
            and_(
                Content.actual_published_at.isnot(None), Content.actual_published_at >= start, Content.actual_published_at <= end
            ),
        )
    )
    entries: list[dict[str, Any]] = []
    for c in db.scalars(stmt):
        base = {
            "content_id": str(c.id),
            "title": c.title,
            "platform": c.platform,
            "status": c.status,
            "project_id": str(c.project_id),
        }
        for kind, value in (
            ("shoot", c.planned_shoot_at),
            ("publish", c.planned_publish_at),
            ("published", c.actual_published_at),
        ):
            if value and start <= value <= end:
                entries.append({**base, "kind": kind, "at": value})
    entries.sort(key=lambda e: e["at"])
    return entries


def schedule(
    db: Session, *, workspace_id: uuid.UUID, content_id: uuid.UUID, user_id: uuid.UUID, patch: dict[str, Any]
) -> Content:
    content = content_service.get_content(db, workspace_id, content_id)
    for field in ("planned_shoot_at", "planned_publish_at"):
        if field in patch:
            setattr(content, field, patch[field])
    audit.record(
        db,
        workspace_id=workspace_id,
        action="content.scheduled",
        entity_type="content",
        entity_id=content.id,
        actor_user_id=user_id,
        metadata={"fields": list(patch)},
    )
    db.commit()
    return content
