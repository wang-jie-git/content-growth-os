"""Metrics intake, analytics aggregation and insight lifecycle."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.domains import audit
from app.domains.insights import metrics as metrics_logic
from app.domains.insights.models import INSIGHT_STATUSES, Insight
from app.domains.publishing.models import ContentMetric


def list_metrics(
    db: Session, workspace_id: uuid.UUID, *, project_id: uuid.UUID | None = None, platform: str | None = None
) -> list[ContentMetric]:
    stmt = select(ContentMetric).where(ContentMetric.workspace_id == workspace_id)
    if project_id:
        stmt = stmt.where(ContentMetric.project_id == project_id)
    if platform:
        stmt = stmt.where(ContentMetric.platform == platform)
    return list(db.scalars(stmt.order_by(ContentMetric.metric_date.desc().nullslast())))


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


def analytics(db: Session, workspace_id: uuid.UUID, *, project_id: uuid.UUID | None = None) -> dict[str, Any]:
    rows = list_metrics(db, workspace_id, project_id=project_id)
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
    }


# ------------------------------------------------------------------ insights
def list_insights(
    db: Session, workspace_id: uuid.UUID, *, project_id: uuid.UUID | None = None, status: str | None = None
) -> list[Insight]:
    stmt = select(Insight).where(Insight.workspace_id == workspace_id)
    if project_id:
        stmt = stmt.where(Insight.project_id == project_id)
    if status:
        stmt = stmt.where(Insight.status == status)
    return list(db.scalars(stmt.order_by(Insight.created_at.desc())))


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
