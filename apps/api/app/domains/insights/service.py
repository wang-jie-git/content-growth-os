"""Metrics intake, analytics aggregation and insight lifecycle."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains import audit
from app.domains.content.models import Content
from app.domains.insights import metrics as metrics_logic
from app.domains.insights.models import INSIGHT_STATUSES, Insight
from app.domains.publishing.models import ContentMetric, PublishingRecord


def _metric_filters(
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None,
    platform: str | None,
    date_from: date | None,
    date_to: date | None,
) -> list[Any]:
    clauses: list[Any] = [ContentMetric.workspace_id == workspace_id]
    if project_id:
        clauses.append(ContentMetric.project_id == project_id)
    if platform:
        clauses.append(ContentMetric.platform == platform)
    if date_from:
        clauses.append(ContentMetric.metric_date >= date_from)
    if date_to:
        clauses.append(ContentMetric.metric_date <= date_to)
    return clauses


def list_metrics(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    platform: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[ContentMetric]:
    filters = _metric_filters(
        workspace_id, project_id=project_id, platform=platform, date_from=date_from, date_to=date_to
    )
    stmt = (
        select(ContentMetric)
        .where(*filters)
        .order_by(ContentMetric.metric_date.desc().nullslast())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_metrics(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    platform: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> int:
    filters = _metric_filters(
        workspace_id, project_id=project_id, platform=platform, date_from=date_from, date_to=date_to
    )
    return int(db.scalar(select(func.count()).select_from(ContentMetric).where(*filters)) or 0)


def _metric_dict(metric: ContentMetric | None) -> dict[str, Any] | None:
    if metric is None:
        return None
    return {
        "id": metric.id,
        "publishing_record_id": metric.publishing_record_id,
        "project_id": metric.project_id,
        "platform": metric.platform,
        "metric_date": metric.metric_date,
        "source": metric.source,
        "views": metric.views,
        "likes": metric.likes,
        "comments": metric.comments,
        "shares": metric.shares,
        "followers_gained": metric.followers_gained,
        "completion_rate": float(metric.completion_rate) if metric.completion_rate is not None else None,
        "avg_watch_seconds": float(metric.avg_watch_seconds) if metric.avg_watch_seconds is not None else None,
        "raw_metrics": metric.raw_metrics,
    }


def record_manual_metric(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    publishing_record_id: uuid.UUID,
    project_id: uuid.UUID | None,
    platform: str,
    metric_date: date,
    values: dict[str, Any],
    notes: str | None,
    captured_at: datetime,
) -> tuple[ContentMetric, str]:
    """Write one post-level metric, replacing the same post/date/platform manual row.

    The publishing record decides the project and is re-scoped by workspace, so a
    caller cannot attach numbers to somebody else's post.
    """
    record = db.scalar(
        select(PublishingRecord).where(
            PublishingRecord.id == publishing_record_id,
            PublishingRecord.workspace_id == workspace_id,
        )
    )
    if record is None:
        raise NotFound("发布记录不存在")
    content = db.scalar(select(Content).where(Content.id == record.content_id, Content.workspace_id == workspace_id))
    if content is None:
        raise NotFound("发布记录对应的内容不存在")
    if project_id is not None and project_id != content.project_id:
        raise ValidationFailed("项目与发布记录不一致", details={"project_id": str(content.project_id)})
    if platform != record.platform:
        raise ValidationFailed("平台与发布记录不一致", details={"platform": record.platform})

    payload = {k: v for k, v in values.items() if k in _COLUMNS and k != "raw"}
    existing = db.scalar(
        select(ContentMetric).where(
            ContentMetric.workspace_id == workspace_id,
            ContentMetric.publishing_record_id == publishing_record_id,
            ContentMetric.metric_date == metric_date,
            ContentMetric.platform == platform,
            ContentMetric.source == "manual",
        )
    )
    if existing is not None:
        # A replacement must clear fields the operator removed, not retain stale numbers.
        for column in _COLUMNS - {"raw"}:
            setattr(existing, column, None)
    metric = existing or ContentMetric(
        workspace_id=workspace_id,
        publishing_record_id=publishing_record_id,
        platform=platform,
        metric_date=metric_date,
        source="manual",
    )
    metric.project_id = content.project_id
    metric.captured_at = captured_at
    metric.notes = notes
    for key, val in payload.items():
        setattr(metric, key, val)
    if existing is None:
        db.add(metric)
    db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="metrics.manual_recorded",
        entity_type="content_metric",
        entity_id=metric.id,
        actor_user_id=user_id,
        metadata={
            "publishing_record_id": str(publishing_record_id),
            "replaced": existing is not None,
            "platform": platform,
            "metric_date": metric_date.isoformat(),
        },
    )
    db.commit()
    return metric, ("updated" if existing is not None else "created")


def import_preview(content: bytes, filename: str) -> dict[str, Any]:
    """Parse an export and report what it contains WITHOUT writing anything.

    Nothing is stored here on purpose: the operator confirms first.
    """
    if filename.lower().endswith(".csv"):
        kind, rows = metrics_logic.parse_csv(content)
    else:
        kind, rows = _parse_xlsx(content)
    anomalies = metrics_logic.detect_anomalies(rows)
    return {
        "kind": kind,
        "row_count": len(rows),
        "rows": [r.to_dict() for r in rows],
        "anomalies": anomalies,
        "sufficiency": metrics_logic.sufficiency(rows),
        "requires_confirmation": True,
    }


def _parse_xlsx(content: bytes) -> tuple[str, list[metrics_logic.MetricRow]]:
    import io
    import re
    import zipfile
    from xml.etree import ElementTree as ET

    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    try:
        z = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise Conflict("不是有效的 .xlsx 文件；请导出为 xlsx 或 csv") from exc
    shared: list[str] = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall(f"{ns}si"):
            shared.append("".join(t.text or "" for t in si.iter(f"{ns}t")))
    sheet = next(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml", n))
    root = ET.fromstring(z.read(sheet))
    table: list[list[str]] = []
    for row in root.iter(f"{ns}row"):
        cells: list[str] = []
        for c in row.findall(f"{ns}c"):
            if c.get("t") == "inlineStr":
                cells.append("".join(t.text or "" for t in c.iter(f"{ns}t")))
                continue
            v = c.find(f"{ns}v")
            val = v.text if v is not None else ""
            if c.get("t") == "s" and val:
                val = shared[int(val)]
            cells.append(val)
        table.append(cells)
    if not table:
        return "unknown", []
    return metrics_logic.parse_table([str(c).strip() for c in table[0]], table[1:])


def commit_metrics(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    project_id: uuid.UUID | None,
    platform: str,
    rows: list[dict[str, Any]],
    source: str,
    captured_at: datetime,
) -> dict[str, Any]:
    """Write the rows the operator confirmed. Same date+platform+source replaces."""
    written = 0
    for row in rows:
        raw_date = row.get("metric_date")
        if not raw_date:
            continue
        metric_date = date.fromisoformat(str(raw_date))
        existing = db.scalar(
            select(ContentMetric).where(
                ContentMetric.workspace_id == workspace_id,
                ContentMetric.platform == platform,
                ContentMetric.metric_date == metric_date,
                ContentMetric.source == source,
            )
        )
        values = row.get("values") or {}
        payload = {k: v for k, v in values.items() if k in _COLUMNS}
        raw_extra = {k: v for k, v in values.items() if k not in _COLUMNS}
        raw_metrics = {**(row.get("raw") or {}), **(values.get("raw") or {}), **raw_extra}
        metric = existing or ContentMetric(workspace_id=workspace_id, platform=platform, metric_date=metric_date, source=source)
        metric.project_id = project_id
        metric.captured_at = captured_at
        metric.raw_metrics = raw_metrics
        for key, val in payload.items():
            if key == "raw":
                continue
            setattr(metric, key, val)
        if existing is None:
            db.add(metric)
        written += 1
    audit.record(
        db,
        workspace_id=workspace_id,
        action="metrics.imported",
        entity_type="content_metric",
        entity_id=None,
        actor_user_id=user_id,
        metadata={"rows": written, "platform": platform, "source": source},
    )
    db.commit()
    return {"written": written, "platform": platform, "source": source}


_COLUMNS = {
    "views",
    "impressions",
    "likes",
    "comments",
    "shares",
    "saves",
    "followers_gained",
    "avg_watch_seconds",
    "completion_rate",
    "profile_visits",
    "leads",
    "conversions",
    "revenue",
    "raw",
}


def analytics(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    platform: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    if date_from and date_to and date_from > date_to:
        raise ValidationFailed("开始日期不能晚于结束日期")
    rows = list_metrics(
        db, workspace_id, project_id=project_id, platform=platform, date_from=date_from, date_to=date_to, limit=100_000
    )
    parsed = [
        metrics_logic.MetricRow(
            metric_date=r.metric_date,
            values={
                "views": r.views,
                "likes": r.likes,
                "comments": r.comments,
                "shares": r.shares,
                "followers_gained": r.followers_gained,
                "avg_watch_seconds": float(r.avg_watch_seconds) if r.avg_watch_seconds else None,
                "completion_rate": float(r.completion_rate) if r.completion_rate else None,
            },
        )
        for r in rows
    ]
    totals = {
        "views": sum(r.values.get("views") or 0 for r in parsed),
        "likes": sum(r.values.get("likes") or 0 for r in parsed),
        "comments": sum(r.values.get("comments") or 0 for r in parsed),
        "shares": sum(r.values.get("shares") or 0 for r in parsed),
        "followers_gained": sum(r.values.get("followers_gained") or 0 for r in parsed),
    }
    return {
        "series": [
            {"date": r.metric_date.isoformat() if r.metric_date else None, **r.values, "platform": rec.platform}
            for r, rec in zip(parsed, rows, strict=False)
        ],
        "totals": totals,
        "sufficiency": metrics_logic.sufficiency(parsed),
        "metric_ids": [str(r.id) for r in rows],
        "filters": {
            "project_id": str(project_id) if project_id else None,
            "platform": platform,
            "from": date_from.isoformat() if date_from else None,
            "to": date_to.isoformat() if date_to else None,
        },
    }


def published_contents(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    platform: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[dict[str, Any]]:
    """Published posts with their latest post-level metric (exports stay out of this list)."""
    stmt = (
        select(PublishingRecord, Content)
        .join(Content, Content.id == PublishingRecord.content_id)
        .where(PublishingRecord.workspace_id == workspace_id, Content.workspace_id == workspace_id)
    )
    if project_id:
        stmt = stmt.where(Content.project_id == project_id)
    if platform:
        stmt = stmt.where(PublishingRecord.platform == platform)
    if date_from:
        stmt = stmt.where(PublishingRecord.published_at >= datetime.combine(date_from, time.min, tzinfo=UTC))
    if date_to:
        # Half-open next-day bound: an event exactly at midnight belongs to the next day.
        end = datetime.combine(date_to, time.min, tzinfo=UTC) + timedelta(days=1)
        stmt = stmt.where(PublishingRecord.published_at < end)
    pairs = list(db.execute(stmt.order_by(PublishingRecord.published_at.desc())))
    out: list[dict[str, Any]] = []
    for record, content in pairs:
        metric = db.scalar(
            select(ContentMetric)
            .where(
                ContentMetric.workspace_id == workspace_id,
                ContentMetric.publishing_record_id == record.id,
            )
            .order_by(ContentMetric.metric_date.desc().nullslast(), ContentMetric.captured_at.desc())
            .limit(1)
        )
        out.append(
            {
                "publishing_record_id": record.id,
                "content_id": content.id,
                "project_id": content.project_id,
                "title": content.title,
                "content_type": content.content_type,
                "platform": record.platform,
                "published_at": record.published_at,
                "post_url": record.post_url,
                "account_name": record.account_name,
                "latest_metric": _metric_dict(metric),
            }
        )
    return out


# ------------------------------------------------------------------ insights
def _insight_filters(workspace_id: uuid.UUID, project_id: uuid.UUID | None, status: str | None) -> list[Any]:
    clauses: list[Any] = [Insight.workspace_id == workspace_id]
    if project_id:
        clauses.append(Insight.project_id == project_id)
    if status:
        clauses.append(Insight.status == status)
    return clauses


def list_insights(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[Insight]:
    stmt = (
        select(Insight)
        .where(*_insight_filters(workspace_id, project_id, status))
        .order_by(Insight.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_insights(
    db: Session, workspace_id: uuid.UUID, *, project_id: uuid.UUID | None = None, status: str | None = None
) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(Insight).where(*_insight_filters(workspace_id, project_id, status))
        )
        or 0
    )


def get_insight(db: Session, workspace_id: uuid.UUID, insight_id: uuid.UUID) -> Insight:
    insight = db.scalar(select(Insight).where(Insight.id == insight_id, Insight.workspace_id == workspace_id))
    if insight is None:
        raise NotFound("洞察不存在")
    return insight


def change_insight_status(
    db: Session, *, workspace_id: uuid.UUID, insight_id: uuid.UUID, user_id: uuid.UUID, status: str
) -> Insight:
    if status not in INSIGHT_STATUSES:
        raise Conflict(f"未知的洞察状态：{status}")
    insight = get_insight(db, workspace_id, insight_id)
    insight.status = status
    audit.record(
        db,
        workspace_id=workspace_id,
        action=f"insight.{status}",
        entity_type="insight",
        entity_id=insight.id,
        actor_user_id=user_id,
        metadata={},
    )
    db.commit()
    return insight


def patch_insight(
    db: Session, *, workspace_id: uuid.UUID, insight_id: uuid.UUID, user_id: uuid.UUID, patch: dict[str, Any]
) -> Insight:
    insight = get_insight(db, workspace_id, insight_id)
    changed = sorted(patch)
    if not changed:
        raise ValidationFailed("没有可修改的字段")
    for key in ("title", "facts", "hypotheses", "recommendations", "confidence"):
        if key in patch:
            setattr(insight, key, patch[key])
    audit.record(
        db,
        workspace_id=workspace_id,
        action="insight.edited",
        entity_type="insight",
        entity_id=insight.id,
        actor_user_id=user_id,
        metadata={"fields": changed},
    )
    db.commit()
    return insight


def save_insight(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None,
    project_id: uuid.UUID | None,
    content_id: uuid.UUID | None,
    payload: dict[str, Any],
    source_metrics_ids: list[str],
    task_id: uuid.UUID | None = None,
) -> Insight:
    insight = Insight(
        workspace_id=workspace_id,
        project_id=project_id,
        content_id=content_id,
        insight_type=str(payload.get("insight_type") or "growth_review")[:48],
        title=str(payload.get("title") or "增长复盘")[:240],
        facts=[f for f in (payload.get("facts") or []) if isinstance(f, dict)],
        hypotheses=[h for h in (payload.get("hypotheses") or []) if isinstance(h, dict)],
        recommendations=[r for r in (payload.get("recommendations") or []) if isinstance(r, dict)],
        confidence=str(payload.get("confidence") or "low")[:16],
        source_metrics_ids=source_metrics_ids,
        status="new",
        task_id=task_id,
        created_by=user_id,
    )
    db.add(insight)
    db.commit()
    return insight
