"""Deterministic, workspace-scoped JSON export (ADR-0022).

The export is a business snapshot, not a database backup. It deliberately excludes
credentials, member emails, AI task payloads and asset bytes.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains import audit

EXPORT_SCHEMA_VERSION = "1"


def _value(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(k): _value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_value(v) for v in value]
    return value


def _rows(db: Session, model: Any, workspace_id: uuid.UUID, *, order_by: Any | None = None) -> list[dict[str, Any]]:
    stmt = select(model).where(model.workspace_id == workspace_id)
    if order_by is not None:
        stmt = stmt.order_by(order_by)
    return [_value({c.key: getattr(row, c.key) for c in model.__table__.columns}) for row in db.scalars(stmt)]


def build_workspace_export(db: Session, *, workspace: Any, user_id: uuid.UUID) -> tuple[dict[str, Any], dict[str, int]]:
    from app.domains.brands.models import Brand, BrandProfile
    from app.domains.content.models import Content, ContentVersion
    from app.domains.insights.models import Insight, Review
    from app.domains.knowledge.models import KnowledgeItem
    from app.domains.production.models import ProductionChecklistItem, ProductionPlan
    from app.domains.projects.models import ContentPillar, ContentProject, ProjectStrategy
    from app.domains.publishing.models import Asset, ContentMetric, PublishingRecord
    from app.domains.topics.models import Topic

    ws = workspace.id
    tables = {
        "brands": (Brand, Brand.created_at),
        "brand_profiles": (BrandProfile, BrandProfile.created_at),
        "projects": (ContentProject, ContentProject.created_at),
        "project_strategies": (ProjectStrategy, ProjectStrategy.created_at),
        "content_pillars": (ContentPillar, ContentPillar.created_at),
        "topics": (Topic, Topic.created_at),
        "contents": (Content, Content.created_at),
        "content_versions": (ContentVersion, ContentVersion.created_at),
        "production_plans": (ProductionPlan, ProductionPlan.created_at),
        "production_checklist_items": (ProductionChecklistItem, ProductionChecklistItem.created_at),
        "assets": (Asset, Asset.created_at),
        "publishing_records": (PublishingRecord, PublishingRecord.created_at),
        "content_metrics": (ContentMetric, ContentMetric.captured_at),
        "insights": (Insight, Insight.created_at),
        "reviews": (Review, Review.created_at),
        "knowledge_items": (KnowledgeItem, KnowledgeItem.created_at),
    }
    data: dict[str, Any] = {}
    counts: dict[str, int] = {}
    for key, (model, order_by) in tables.items():
        data[key] = _rows(db, model, ws, order_by=order_by)
        counts[key] = len(data[key])
    payload = {
        "schema_version": EXPORT_SCHEMA_VERSION,
        "exported_at": datetime.now(UTC).isoformat(),
        "workspace": {"id": str(ws), "name": workspace.name, "slug": workspace.slug, "timezone": workspace.timezone},
        "counts": counts,
        "data": data,
        "notes": [
            "业务数据快照，不是整库备份；不含凭据、成员邮箱、AI 任务输入输出或素材文件本体。",
            "素材仅含元数据；文件本体请通过资产页的签名下载获取。",
        ],
    }
    audit.record(
        db,
        workspace_id=ws,
        action="workspace.exported",
        entity_type="workspace",
        entity_id=ws,
        actor_user_id=user_id,
        metadata={"schema_version": EXPORT_SCHEMA_VERSION, "counts": counts},
    )
    db.commit()
    return payload, counts
