"""Topic service: pool CRUD, selection, conversion and batch persistence.

Every state change goes through ``workflows.engine`` so the topic lifecycle in
``WORKFLOW.md`` stays the single source of truth.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains import audit
from app.domains.projects.models import ContentPillar, ContentProject, ProjectStrategy
from app.domains.topics import scoring
from app.domains.topics.models import Topic, TopicBatch
from app.workflows.definitions import TOPIC_TRANSITIONS
from app.workflows.engine import transition


# ------------------------------------------------------------------ generation
def topic_context(db: Session, project: ContentProject, *, count: int, instruction: str | None) -> dict[str, Any]:
    """Everything the planner needs, plus an explicit honesty note about evidence."""
    from app.domains.brands import service as brand_service
    from app.domains.brands.models import Brand

    brand = db.get(Brand, project.brand_id)
    dna = brand_service.current_profile(db, project.brand_id)
    strategy = db.scalar(
        select(ProjectStrategy)
        .where(ProjectStrategy.project_id == project.id, ProjectStrategy.status == "approved")
        .order_by(ProjectStrategy.version.desc())
    )
    pillars = list(
        db.scalars(
            select(ContentPillar)
            .where(ContentPillar.project_id == project.id, ContentPillar.status == "active")
            .order_by(ContentPillar.priority)
        )
    )
    existing = list(
        db.scalars(
            select(Topic)
            .where(Topic.project_id == project.id, Topic.status.in_(("idea", "researched", "selected", "converted")))
            .order_by(Topic.created_at.desc())
            .limit(40)
        )
    )
    return {
        "brand": {"name": brand.name if brand else None, "dna": dna.profile_json.get("dna") if dna else None},
        "strategy": strategy.strategy_json if strategy else None,
        "strategy_version": strategy.version if strategy else None,
        "pillars": [{"key": p.key, "name": p.name, "description": p.description, "objective": p.objective} for p in pillars],
        "existing_topics": [{"title": t.title, "premise": t.premise} for t in existing],
        "requested_count": count,
        "user_instruction": instruction,
        "evidence_note": "外部检索结果见上下文；没有检索结果时只能基于品牌资料推断，不得编造数据。",
    }


def plan_topic_batch(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    count: int,
    instruction: str | None,
) -> Any:
    from app.domains.orchestration import engine

    project = _require_project(db, workspace_id, project_id)
    strategy = db.scalar(
        select(ProjectStrategy)
        .where(ProjectStrategy.project_id == project.id, ProjectStrategy.status == "approved")
        .order_by(ProjectStrategy.version.desc())
    )
    if strategy is None:
        raise Conflict("该项目还没有已批准的策略；先用工作流 B 产出并批准策略，再生成选题")
    objective = f"在策略 v{strategy.version} 下生成 {count} 条差异化选题。"
    if instruction:
        objective += f"\n用户要求：{instruction}"
    objective += f"\n选题数量：{count}"
    return engine.create_plan(
        db,
        workspace_id=workspace_id,
        user_id=user_id,
        workflow_key="generate_topics",
        objective=objective,
        project_id=project_id,
        title=f"选题池：{project.name}",
    )


def project_score(topic: Topic) -> dict[str, Any]:
    """Blueprint §7.9 ``score JSONB (scores + explanation)``, assembled from the
    additive columns that keep the model's proposal and the operator's override apart."""
    return {
        "dimensions": scoring.effective_scores(topic.scores, topic.scores_override),
        "proposed": topic.scores,
        "overridden": topic.scores_override,
        "total": topic.score_total,
        "explanation": topic.score_rationale,
    }


SORTABLE = {
    "score": Topic.score_total,
    "created": Topic.created_at,
    "status": Topic.status,
    "title": Topic.title,
}


# ------------------------------------------------------------------ queries
def get_topic(db: Session, workspace_id: uuid.UUID, topic_id: uuid.UUID) -> Topic:
    topic = db.scalar(select(Topic).where(Topic.id == topic_id, Topic.workspace_id == workspace_id))
    if topic is None:
        raise NotFound("选题不存在")
    return topic


def list_topics(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    status: str | None = None,
    pillar_id: uuid.UUID | None = None,
    sort: str = "score",
    desc: bool = True,
    limit: int = 200,
) -> list[Topic]:
    stmt = select(Topic).where(Topic.workspace_id == workspace_id)
    if project_id:
        stmt = stmt.where(Topic.project_id == project_id)
    if status:
        stmt = stmt.where(Topic.status == status)
    if pillar_id:
        stmt = stmt.where(Topic.pillar_id == pillar_id)
    column = SORTABLE.get(sort, Topic.score_total)
    stmt = stmt.order_by(column.desc() if desc else column.asc()).limit(limit)
    return list(db.scalars(stmt))


def count_topics(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    status: str | None = None,
    pillar_id: uuid.UUID | None = None,
) -> int:
    """Total matching rows, ignoring pagination.

    分页需要真实总数，而 list_topics 在 SQL 里就 limit 了，拿不到总数。
    这里复用同一组筛选条件单独计数，避免把 limit 去掉再在内存里切（数据量大时更慢）。
    """
    from sqlalchemy import func as sa_func

    stmt = select(sa_func.count()).select_from(Topic).where(Topic.workspace_id == workspace_id)
    if project_id:
        stmt = stmt.where(Topic.project_id == project_id)
    if status:
        stmt = stmt.where(Topic.status == status)
    if pillar_id:
        stmt = stmt.where(Topic.pillar_id == pillar_id)
    return int(db.scalar(stmt) or 0)




def _normalize_topic_format(value: Any) -> str:
    """Keep topic.format inside the database's VARCHAR(40) boundary.

    Models sometimes return a descriptive format like "Reel (Short-form video)" or
    "Carousel (4-5 slides)". The structured part before the first separator is the
    canonical format; the descriptive suffix remains in the prompt output/log.
    """
    raw = str(value or "").strip()
    lowered = raw.lower()
    aliases = {
        "short_video": "short_video", "reel": "short_video", "reels": "short_video", "video": "short_video",
        "image_text": "image_text", "image": "image_text", "static": "image_text", "single_image": "image_text",
        "carousel": "carousel", "slides": "carousel", "slide": "carousel",
        "long_post": "long_post", "article": "article", "post": "post", "live_outline": "live_outline",
    }
    candidates = [lowered]
    for sep in ("(", "（", ":", "-", "/"):
        if sep in lowered:
            candidates.append(lowered.split(sep, 1)[0].strip())
    candidates.append("short_video")
    for candidate in candidates:
        if candidate in aliases:
            return aliases[candidate]
    return "short_video"

def _normalize_content_goal(value: Any, premise: str = "") -> str:
    """Persist the bounded enum used by Topic.content_goal, never a long prose sentence.

    AI prompts in foreign-trade projects frequently return an English sentence such
    as "Demonstrate reliable handling of small-batch orders", while the database
    column is VARCHAR(80). The full reasoning remains in premise / strategy JSON;
    the column stores the same objective code used by scoring and the UI.
    """
    raw = str(value or "").strip()
    if not raw:
        raw = str(premise or "")
    code = scoring.objective_code(raw)
    return code if code in ("awareness", "engagement", "leads", "sales", "education", "community", "other") else "other"

def _require_project(db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> ContentProject:
    project = db.scalar(
        select(ContentProject).where(ContentProject.id == project_id, ContentProject.workspace_id == workspace_id)
    )
    if project is None:
        raise NotFound("项目不存在")
    return project


# ------------------------------------------------------------------ writes
def create_topic(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    data: dict[str, Any],
    source: str = "manual",
) -> Topic:
    project = _require_project(db, workspace_id, project_id)
    if project.status == "archived":
        raise Conflict("已归档项目不能加选题")
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValidationFailed("选题标题不能为空")

    fingerprint = scoring.fingerprint(title, str(data.get("premise") or ""))
    dup = db.scalar(select(Topic).where(Topic.project_id == project_id, Topic.fingerprint == fingerprint))
    if dup is not None:
        raise Conflict("这个项目里已经有一条完全相同的选题", details={"topic_id": str(dup.id)})

    pillar_id = data.get("pillar_id")
    if pillar_id:
        belongs = db.scalar(select(ContentPillar).where(ContentPillar.id == pillar_id, ContentPillar.project_id == project_id))
        if belongs is None:
            raise ValidationFailed("内容支柱不属于该项目")

    scores = scoring.normalize_scores(data.get("scores"))
    override = scoring.normalize_scores(data.get("scores_override")) if data.get("scores_override") else {}
    effective = scoring.effective_scores(scores, override)
    topic = Topic(
        workspace_id=workspace_id,
        project_id=project_id,
        pillar_id=pillar_id,
        strategy_id=data.get("strategy_id"),
        title=title,
        premise=str(data.get("premise") or ""),
        audience_pain=str(data.get("audience_pain") or ""),
        hook_idea=str(data.get("hook_idea") or ""),
        cta=str(data.get("cta") or ""),
        format=_normalize_topic_format(data.get("format")),
        content_goal=_normalize_content_goal(data.get("content_goal"), str(data.get("premise") or "")),
        key_points=[str(x) for x in (data.get("key_points") or [])],
        evidence_notes=[e for e in (data.get("evidence_notes") or []) if isinstance(e, dict)],
        source_refs=[e for e in (data.get("source_refs") or []) if isinstance(e, dict)],
        scores=scores,
        scores_override=override,
        score_total=scoring.total_score(effective),
        score_rationale=str(data.get("score_rationale") or ""),
        fingerprint=fingerprint,
        status="idea",
        source=source,
        task_id=data.get("task_id"),
        plan_id=data.get("plan_id"),
        created_by=user_id,
    )
    db.add(topic)
    db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="topic.created",
        entity_type="topic",
        entity_id=topic.id,
        actor_user_id=user_id,
        metadata={"source": source, "project_id": str(project_id)},
    )
    db.commit()
    return topic


def patch_topic(db: Session, *, workspace_id: uuid.UUID, topic_id: uuid.UUID, user_id: uuid.UUID, patch: dict[str, Any]) -> Topic:
    topic = get_topic(db, workspace_id, topic_id)
    if topic.status in ("converted",):
        raise Conflict("已转为内容的选题不可修改（历史必须可追溯）")
    editable_text = ("title", "premise", "audience_pain", "content_goal", "hook_idea", "cta", "format", "notes")
    changed: list[str] = []
    for field in editable_text:
        if field in patch and patch[field] is not None:
            _set_value = (
                _normalize_content_goal(patch[field], str(patch.get("premise") or topic.premise or ""))
                if field == "content_goal"
                else _normalize_topic_format(patch[field]) if field == "format"
                else patch[field]
            )
            setattr(topic, field, _set_value)
            changed.append(field)
    for list_field in ("key_points", "evidence_notes", "source_refs"):
        if list_field in patch and patch[list_field] is not None:
            setattr(topic, list_field, patch[list_field])
            changed.append(list_field)
    if "pillar_id" in patch:
        topic.pillar_id = patch["pillar_id"]
        changed.append("pillar_id")

    if "scores_override" in patch and patch["scores_override"] is not None:
        topic.scores_override = scoring.normalize_scores(patch["scores_override"])
        changed.append("scores_override")
    if "scores" in patch and patch["scores"] is not None and not topic.scores_override:
        topic.scores = scoring.normalize_scores(patch["scores"])
        changed.append("scores")
    if changed:
        topic.score_total = scoring.total_score(scoring.effective_scores(topic.scores, topic.scores_override))
        topic.fingerprint = scoring.fingerprint(topic.title, topic.premise)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="topic.updated",
        entity_type="topic",
        entity_id=topic.id,
        actor_user_id=user_id,
        metadata={"fields": changed},
    )
    db.commit()
    return topic


def change_status(db: Session, *, workspace_id: uuid.UUID, topic_id: uuid.UUID, user_id: uuid.UUID, target: str) -> Topic:
    topic = get_topic(db, workspace_id, topic_id)
    if target not in TOPIC_TRANSITIONS.get(topic.status, set()):
        raise Conflict(
            f"选题不能从 {topic.status} 变为 {target}",
            details={"from": topic.status, "to": target, "allowed": sorted(TOPIC_TRANSITIONS.get(topic.status, set()))},
        )
    transition(
        db,
        entity="topic",
        current_state=topic.status,
        target_state=target,
        workspace_id=workspace_id,
        entity_id=topic.id,
        actor_user_id=user_id,
    )
    topic.status = target
    if target == "selected":
        topic.selected_at = datetime.now(UTC)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="topic.status_changed",
        entity_type="topic",
        entity_id=topic.id,
        actor_user_id=user_id,
        metadata={"to": target},
    )
    db.commit()
    return topic


def to_content(db: Session, *, workspace_id: uuid.UUID, topic_id: uuid.UUID, user_id: uuid.UUID) -> Topic:
    """Mark a selected topic as converted.

    Phase 5 will create the actual content row; until then this records the intent and
    refuses topics that were never human-selected.
    """
    topic = get_topic(db, workspace_id, topic_id)
    if topic.status != "selected":
        raise Conflict("只有已选中的选题才能转为内容", details={"status": topic.status})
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
    audit.record(
        db,
        workspace_id=workspace_id,
        action="topic.converted",
        entity_type="topic",
        entity_id=topic.id,
        actor_user_id=user_id,
    )
    db.commit()
    return topic


# ------------------------------------------------------------------ batch
def persist_batch(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    proposals: list[dict[str, Any]],
    requested: int,
    research_mode: str,
    instruction: str | None,
    summary: str | None,
    task_id: uuid.UUID | None = None,
    plan_id: uuid.UUID | None = None,
) -> TopicBatch:
    """Persist a generated batch. Duplicates are dropped, never overwritten."""
    _require_project(db, workspace_id, project_id)
    strategy = db.scalar(
        select(ProjectStrategy)
        .where(ProjectStrategy.project_id == project_id, ProjectStrategy.status == "approved")
        .order_by(ProjectStrategy.version.desc())
    )
    pillars = {
        p.key: p
        for p in db.scalars(select(ContentPillar).where(ContentPillar.project_id == project_id, ContentPillar.status == "active"))
    }
    existing_rows = list(db.scalars(select(Topic).where(Topic.project_id == project_id)))
    existing = [(str(t.id), f"{t.title} {t.premise}") for t in existing_rows]
    existing_fps = {t.fingerprint for t in existing_rows}
    # Title-only keys. A fingerprint covers title+premise, so the same topic regenerated
    # with a differently worded premise slips through and the project ends up with the
    # same title twice (observed: one plan re-run produced 8 exact title duplicates).
    # The operator reads titles, so a repeated title is a duplicate regardless of premise.
    existing_titles = {scoring.normalize_text(t.title) for t in existing_rows}

    batch = TopicBatch(
        workspace_id=workspace_id,
        project_id=project_id,
        plan_id=plan_id,
        task_id=task_id,
        requested=requested,
        research_mode=research_mode,
        instruction=instruction,
        summary=summary,
        created_by=user_id,
    )
    db.add(batch)
    db.flush()

    created = 0
    dropped = 0
    accepted_texts: list[tuple[str, str]] = []
    # ``requested`` used to be recorded but never enforced, so a model returning more
    # topics than asked wrote them all (asked 1, got 2). The operator's number wins.
    limit = requested if requested > 0 else len(proposals)
    for proposal in proposals:
        if created >= limit:
            dropped += len(proposals) - created - dropped
            break
        title = str(proposal.get("title") or "").strip()
        premise = str(proposal.get("premise") or "").strip()
        if not title:
            dropped += 1
            continue
        # Fingerprint normalises digits ("三个" == "3个"), so an exact-rewording duplicate
        # lands here too. Only when the *text* is genuinely new do we also run the fuzzy
        # comparison, which flags near-duplicates for a human instead of dropping them.
        fp = scoring.fingerprint(title, premise)
        title_key = scoring.normalize_text(title)
        if fp in existing_fps or title_key in existing_titles:
            dropped += 1
            continue
        duplicate_of, sim = scoring.find_duplicate(f"{title} {premise}", [*existing, *accepted_texts])
        scores = scoring.normalize_scores(proposal.get("scores"))
        topic = Topic(
            workspace_id=workspace_id,
            project_id=project_id,
            pillar_id=pillars.get(str(proposal.get("pillar_key") or "")).id if proposal.get("pillar_key") in pillars else None,
            strategy_id=strategy.id if strategy else None,
            title=title[:300],
            premise=premise,
            audience_pain=str(proposal.get("audience_pain") or ""),
            content_goal=_normalize_content_goal(proposal.get("content_goal"), premise),
            format=_normalize_topic_format(proposal.get("format")),
            hook_idea=str(proposal.get("hook_idea") or ""),
            cta=str(proposal.get("cta") or ""),
            key_points=[str(x) for x in (proposal.get("key_points") or [])][:6],
            evidence_notes=[e for e in (proposal.get("evidence_notes") or []) if isinstance(e, dict) or isinstance(e, str)][:6],
            scores=scores,
            scores_override={},
            score_total=scoring.total_score(scores),
            score_rationale=str(proposal.get("score_rationale") or ""),
            fingerprint=fp,
            duplicate_of_id=uuid.UUID(duplicate_of) if duplicate_of else None,
            similarity=sim if duplicate_of else None,
            status="idea",
            source="ai",
            task_id=task_id,
            plan_id=plan_id,
            created_by=user_id,
        )
        db.add(topic)
        existing_fps.add(fp)
        existing_titles.add(title_key)
        accepted_texts.append((str(topic.id), f"{title} {premise}"))
        created += 1

    batch.created_count = created
    batch.duplicates_dropped = dropped
    audit.record(
        db,
        workspace_id=workspace_id,
        action="topic.batch_created",
        entity_type="topic_batch",
        entity_id=batch.id,
        actor_user_id=user_id,
        metadata={"created": created, "dropped": dropped, "mode": research_mode},
    )
    db.commit()
    return batch


def batch_diversity(db: Session, workspace_id: uuid.UUID, batch_id: uuid.UUID) -> dict[str, Any]:
    batch = db.scalar(select(TopicBatch).where(TopicBatch.id == batch_id, TopicBatch.workspace_id == workspace_id))
    if batch is None:
        raise NotFound("批次不存在")
    rows = list(db.scalars(select(Topic).where(Topic.plan_id == batch.plan_id))) if batch.plan_id else []
    items = [
        {
            "title": t.title,
            "hook": t.hook_idea,
            "format": t.format,
            "pillar_key": str(t.pillar_id) if t.pillar_id else None,
            "score": t.score_total,
        }
        for t in rows
    ]
    report = scoring.diversity_report(items)
    report["batch_id"] = str(batch.id)
    report["created_count"] = batch.created_count
    report["duplicates_dropped"] = batch.duplicates_dropped
    return report


def list_batches(db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> list[TopicBatch]:
    return list(
        db.scalars(
            select(TopicBatch)
            .where(TopicBatch.workspace_id == workspace_id, TopicBatch.project_id == project_id)
            .order_by(TopicBatch.created_at.desc())
        )
    )


def topic_stats(db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> dict[str, Any]:
    rows = db.execute(
        select(Topic.status, func.count())
        .where(Topic.workspace_id == workspace_id, Topic.project_id == project_id)
        .group_by(Topic.status)
    ).all()
    by_status = {status: int(count) for status, count in rows}
    return {"by_status": by_status, "total": sum(by_status.values())}
