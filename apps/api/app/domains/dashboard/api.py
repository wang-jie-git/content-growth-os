"""Workspace dashboard: the blueprint §6.1 actionable summary.

Every number is derived from saved rows. Nothing here predicts or fills gaps; when
there is no data the response says so and the UI offers the next real action.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.dependencies import DbSession, WsCtx
from app.domains.content.models import Content
from app.domains.insights.models import Insight
from app.domains.projects.models import ContentProject
from app.domains.publishing.models import ContentMetric, PublishingRecord

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["dashboard"])


ACTIVE_PROJECT_STATUSES = ("planning", "active", "paused")
PIPELINE_STATUSES = (
    "draft",
    "ready",
    "in_production",
    "production_ready",
    "review",
    "revision_requested",
    "approved",
    "scheduled",
)
POST_REVIEW_STATUSES = ("published", "analyzed")


@router.get("/dashboard")
def dashboard(db: DbSession, ctx: WsCtx) -> dict[str, Any]:
    workspace_id = ctx.workspace.id
    tz = ZoneInfo(ctx.workspace.timezone)
    now = datetime.now(UTC)
    local_now = now.astimezone(tz)
    week_start_local = local_now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
        days=local_now.weekday()
    )
    week_start = week_start_local.astimezone(UTC)
    week_end = (week_start_local + timedelta(days=7)).astimezone(UTC)

    active_projects = list(
        db.scalars(
            select(ContentProject)
            .where(ContentProject.workspace_id == workspace_id, ContentProject.status.in_(ACTIVE_PROJECT_STATUSES))
            .order_by(ContentProject.created_at.desc())
        )
    )
    pipeline_rows = db.execute(
        select(Content.status, func.count())
        .where(Content.workspace_id == workspace_id, Content.archived_at.is_(None))
        .group_by(Content.status)
    ).all()
    pipeline = {status: int(count) for status, count in pipeline_rows}
    # The pipeline counter is a snapshot: only posts without a publishing record are still in it.
    published_content_ids = select(PublishingRecord.content_id).where(
        PublishingRecord.workspace_id == workspace_id,
        PublishingRecord.content_id.is_not(None),
    )
    post_review_rows = db.execute(
        select(Content.status, func.count())
        .where(
            Content.workspace_id == workspace_id,
            Content.id.in_(published_content_ids),
            Content.archived_at.is_(None),
        )
        .group_by(Content.status)
    ).all()
    post_review = {status: int(count) for status, count in post_review_rows}

    overdue = list(
        db.scalars(
            select(Content)
            .where(
                Content.workspace_id == workspace_id,
                Content.archived_at.is_(None),
                Content.planned_publish_at.is_not(None),
                Content.planned_publish_at < now,
                Content.status.notin_(("published", "analyzed", "archived")),
            )
            .order_by(Content.planned_publish_at.asc())
            .limit(8)
        )
    )
    needs_review = list(
        db.scalars(
            select(Content)
            .where(Content.workspace_id == workspace_id, Content.status == "review")
            .order_by(Content.updated_at.desc())
            .limit(8)
        )
    )
    in_production = list(
        db.scalars(
            select(Content)
            .where(
                Content.workspace_id == workspace_id,
                Content.status.in_(("in_production", "production_ready")),
                Content.archived_at.is_(None),
            )
            .order_by(Content.updated_at.desc())
            .limit(8)
        )
    )
    upcoming = list(
        db.scalars(
            select(Content)
            .where(
                Content.workspace_id == workspace_id,
                Content.status.in_(("approved", "scheduled")),
                Content.archived_at.is_(None),
                Content.planned_publish_at.is_not(None),
                Content.planned_publish_at >= week_start,
                Content.planned_publish_at < week_end,
            )
            .order_by(Content.planned_publish_at.asc())
            .limit(8)
        )
    )

    published_this_week = int(
        db.scalar(
            select(func.count())
            .select_from(PublishingRecord)
            .where(
                PublishingRecord.workspace_id == workspace_id,
                PublishingRecord.published_at >= week_start,
                PublishingRecord.published_at < week_end,
            )
        )
        or 0
    )

    recent = list(
        db.scalars(
            select(Content)
            .where(Content.workspace_id == workspace_id, Content.archived_at.is_(None))
            .order_by(Content.updated_at.desc())
            .limit(6)
        )
    )
    recent_ids = [content.id for content in recent]
    # One query for all recent posts; do not assign an account-level metric to a post.
    metric_rows = (
        db.execute(
            select(PublishingRecord.content_id, ContentMetric)
            .join(ContentMetric, ContentMetric.publishing_record_id == PublishingRecord.id)
            .where(ContentMetric.workspace_id == workspace_id, PublishingRecord.content_id.in_(recent_ids))
            .order_by(
                PublishingRecord.content_id,
                ContentMetric.metric_date.desc().nullslast(),
                ContentMetric.captured_at.desc(),
            )
        ).all()
        if recent_ids
        else []
    )
    latest_by_content = {}
    for content_id, metric in metric_rows:
        latest_by_content.setdefault(content_id, metric)
    recent_items = [
        {
            "id": content.id,
            "project_id": content.project_id,
            "title": content.title,
            "platform": content.platform,
            "status": content.status,
            "updated_at": content.updated_at,
            "latest_metric_views": latest_by_content[content.id].views if content.id in latest_by_content else None,
        }
        for content in recent
    ]

    insight = db.scalar(
        select(Insight)
        .where(Insight.workspace_id == workspace_id, Insight.status == "new")
        .order_by(Insight.created_at.desc())
        .limit(1)
    )

    next_actions = []
    for content in overdue:
        next_actions.append(
            {
                "kind": "overdue_publish",
                "content_id": content.id,
                "title": content.title,
                "at": content.planned_publish_at,
            }
        )
    for content in needs_review:
        next_actions.append({"kind": "needs_review", "content_id": content.id, "title": content.title, "at": None})
    for content in in_production:
        next_actions.append({"kind": "in_production", "content_id": content.id, "title": content.title, "at": None})
    for content in upcoming:
        next_actions.append(
            {
                "kind": "publish_preparation",
                "content_id": content.id,
                "title": content.title,
                "at": content.planned_publish_at,
            }
        )

    return {
        "taken_at": now,
        "active_projects": [
            {
                "id": p.id,
                "name": p.name,
                "status": p.status,
                "objective": p.objective,
                "primary_platform": p.primary_platform,
                "start_date": p.start_date,
                "end_date": p.end_date,
            }
            for p in active_projects[:6]
        ],
        "week": {
            "start": week_start_local.date(),
            "published": published_this_week,
            "upcoming_publishes": len(upcoming),
        },
        "pipeline": {status: pipeline.get(status, 0) for status in PIPELINE_STATUSES},
        "post_review": {status: post_review.get(status, 0) for status in POST_REVIEW_STATUSES},
        "next_actions": next_actions,
        "recent_contents": recent_items,
        "insight": (
            {
                "id": insight.id,
                "title": insight.title,
                "confidence": insight.confidence,
                "created_at": insight.created_at,
                "project_id": insight.project_id,
            }
            if insight
            else None
        ),
    }
