"""Project + strategy service. Same invariants as Brand Center, plus pillar sync.

Rules enforced here:
- one approved strategy per project at a time;
- approving a strategy materialises its pillars as real entities (idempotent by key);
- a strategy with blocker-level deterministic problems cannot be approved;
- strategy generation requires an approved Brand DNA (strategy without brand is noise).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains import audit
from app.domains.projects import strategy as strategy_logic
from app.domains.projects.models import ContentPillar, ContentProject, ProjectStrategy
from app.workflows.definitions import PROJECT_TRANSITIONS
from app.workflows.engine import transition


# ------------------------------------------------------------------ projects
def get_project(db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> ContentProject:
    project = db.scalar(
        select(ContentProject).where(ContentProject.id == project_id, ContentProject.workspace_id == workspace_id)
    )
    if project is None:
        raise NotFound("项目不存在")
    return project


def _project_filters(workspace_id: uuid.UUID, brand_id: uuid.UUID | None) -> list[Any]:
    clauses: list[Any] = [ContentProject.workspace_id == workspace_id]
    if brand_id:
        clauses.append(ContentProject.brand_id == brand_id)
    return clauses


def list_projects(
    db: Session,
    workspace_id: uuid.UUID,
    brand_id: uuid.UUID | None = None,
    *,
    limit: int = 20,
    offset: int = 0,
) -> list[ContentProject]:
    stmt = (
        select(ContentProject)
        .where(*_project_filters(workspace_id, brand_id))
        .order_by(ContentProject.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_projects(db: Session, workspace_id: uuid.UUID, brand_id: uuid.UUID | None = None) -> int:
    return int(
        db.scalar(select(func.count()).select_from(ContentProject).where(*_project_filters(workspace_id, brand_id))) or 0
    )


def create_project(db: Session, *, workspace_id: uuid.UUID, user_id: uuid.UUID, data: dict[str, Any]) -> ContentProject:
    from app.domains.brands.models import Brand

    brand = db.get(Brand, data["brand_id"])
    if brand is None or brand.workspace_id != workspace_id:
        raise ValidationFailed("指定的品牌不存在")
    if brand.status == "archived":
        raise Conflict("已归档品牌不能新建项目")
    name = str(data["name"]).strip()
    dup = db.scalar(
        select(func.count())
        .select_from(ContentProject)
        .where(ContentProject.workspace_id == workspace_id, ContentProject.name == name)
    )
    if dup:
        raise Conflict(f"已存在同名项目「{name}」")
    project = ContentProject(
        workspace_id=workspace_id,
        brand_id=brand.id,
        name=name,
        description=data.get("description"),
        objective=data.get("objective") or "awareness",
        primary_platform=data.get("primary_platform") or "xiaohongshu",
        market=data.get("market"),
        locale=data.get("locale"),
        buyer_type=data.get("buyer_type"),
        target_audience=data.get("target_audience") or {},
        start_date=data.get("start_date"),
        end_date=data.get("end_date"),
        cadence=data.get("cadence") or {},
        success_metrics=data.get("success_metrics") or [],
        status="planning",
        created_by=user_id,
    )
    db.add(project)
    db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="project.created",
        entity_type="project",
        entity_id=project.id,
        actor_user_id=user_id,
    )
    db.commit()
    return project


def patch_project(
    db: Session, *, workspace_id: uuid.UUID, project_id: uuid.UUID, user_id: uuid.UUID, patch: dict[str, Any]
) -> ContentProject:
    project = get_project(db, workspace_id, project_id)
    if project.status in ("archived",):
        raise Conflict("已归档项目不可编辑")
    changed: dict[str, Any] = {}
    editable = (
        "name",
        "description",
        "objective",
        "primary_platform",
        "market",
        "locale",
        "buyer_type",
        "target_audience",
        "start_date",
        "end_date",
        "cadence",
        "success_metrics",
    )
    for field in editable:
        if field in patch and patch[field] != getattr(project, field):
            setattr(project, field, patch[field])
            changed[field] = True
    if changed:
        audit.record(
            db,
            workspace_id=workspace_id,
            action="project.updated",
            entity_type="project",
            entity_id=project.id,
            actor_user_id=user_id,
            metadata={"fields": sorted(changed)},
        )
    db.commit()
    return project


def change_status(
    db: Session, *, workspace_id: uuid.UUID, project_id: uuid.UUID, user_id: uuid.UUID, target: str
) -> ContentProject:
    project = get_project(db, workspace_id, project_id)
    if target not in PROJECT_TRANSITIONS.get(project.status, set()):
        raise Conflict(f"项目不能从 {project.status} 变为 {target}", details={"from": project.status, "to": target})
    transition(
        db,
        entity="project",
        current_state=project.status,
        target_state=target,
        workspace_id=workspace_id,
        entity_id=project.id,
        actor_user_id=user_id,
    )
    project.status = target
    if target == "archived":
        project.archived_at = datetime.now(UTC)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="project.status_changed",
        entity_type="project",
        entity_id=project.id,
        actor_user_id=user_id,
        metadata={"to": target},
    )
    db.commit()
    return project


# ------------------------------------------------------------------ strategy
def _next_strategy_version(db: Session, project_id: uuid.UUID) -> int:
    current = db.scalar(select(func.max(ProjectStrategy.version)).where(ProjectStrategy.project_id == project_id))
    return int(current or 0) + 1


def current_strategy(db: Session, project_id: uuid.UUID) -> ProjectStrategy | None:
    return db.scalar(
        select(ProjectStrategy)
        .where(ProjectStrategy.project_id == project_id, ProjectStrategy.status == "approved")
        .order_by(ProjectStrategy.version.desc())
    )


def latest_strategy(db: Session, project_id: uuid.UUID) -> ProjectStrategy | None:
    return db.scalar(
        select(ProjectStrategy).where(ProjectStrategy.project_id == project_id).order_by(ProjectStrategy.version.desc())
    )


def list_strategies(
    db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID, *, limit: int = 20, offset: int = 0
) -> list[ProjectStrategy]:
    get_project(db, workspace_id, project_id)
    return list(
        db.scalars(
            select(ProjectStrategy)
            .where(ProjectStrategy.project_id == project_id)
            .order_by(ProjectStrategy.version.desc())
            .limit(limit)
            .offset(offset)
        )
    )


def count_strategies(db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> int:
    get_project(db, workspace_id, project_id)
    return int(
        db.scalar(select(func.count()).select_from(ProjectStrategy).where(ProjectStrategy.project_id == project_id)) or 0
    )


def get_strategy(db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID, strategy_id: uuid.UUID) -> ProjectStrategy:
    strategy = db.scalar(
        select(ProjectStrategy).where(
            ProjectStrategy.id == strategy_id,
            ProjectStrategy.project_id == project_id,
            ProjectStrategy.workspace_id == workspace_id,
        )
    )
    if strategy is None:
        raise NotFound("策略版本不存在")
    return strategy


def create_strategy(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    strategy_json: dict[str, Any],
    summary: str | None = None,
    source: str = "manual",
    task_id: uuid.UUID | None = None,
    plan_id: uuid.UUID | None = None,
    sources: list[dict[str, Any]] | None = None,
) -> ProjectStrategy:
    project = get_project(db, workspace_id, project_id)
    if project.status == "archived":
        raise Conflict("已归档项目不能新建策略")
    normalized = strategy_logic.normalize(strategy_json)
    allowed = [str(x.get("url")) for x in (sources or []) if isinstance(x, dict)]
    fabricated = validate_citations(normalized, allowed)
    if fabricated:
        normalized["research_refs"] = [r for r in normalized["research_refs"] if r not in fabricated]
        normalized["warnings"] = [*normalized.get("warnings", []), f"已剔除 {len(fabricated)} 条不在检索结果内的引用"]
    ledger = collect_sources(normalized, sources)
    strategy = ProjectStrategy(
        workspace_id=workspace_id,
        project_id=project_id,
        version=_next_strategy_version(db, project_id),
        strategy_json=normalized,
        summary=summary,
        checks=strategy_logic.run_checks(normalized, _brand_dna(db, project)),
        sources=ledger,
        # Provenance: which DNA version this strategy was reasoned from. Redline 12
        # cannot flag stale work without it.
        source_dna_version=_brand_dna_version(db, project),
        status="draft",
        source=source,
        task_id=task_id,
        plan_id=plan_id,
        created_by=user_id,
    )
    db.add(strategy)
    db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="strategy.created",
        entity_type="project_strategy",
        entity_id=strategy.id,
        actor_user_id=user_id,
        metadata={"project_id": str(project_id), "version": strategy.version, "source": source},
    )
    db.commit()
    return strategy


def update_strategy_draft(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    strategy_id: uuid.UUID,
    user_id: uuid.UUID,
    strategy_json: dict[str, Any],
    expected_revision: int | None = None,
) -> ProjectStrategy:
    strategy = get_strategy(db, workspace_id, project_id, strategy_id)
    if strategy.status != "draft":
        raise Conflict("只有草稿策略可以编辑", details={"status": strategy.status})
    if expected_revision is not None and expected_revision != strategy.revision:
        raise Conflict(
            "这份策略已被其他人改过，你的保存会覆盖他们的修改",
            details={"expected_revision": expected_revision, "current_revision": strategy.revision},
        )
    normalized = strategy_logic.normalize(strategy_json)
    project = get_project(db, workspace_id, project_id)
    strategy.strategy_json = normalized
    strategy.checks = strategy_logic.run_checks(normalized, _brand_dna(db, project))
    strategy.revision += 1
    audit.record(
        db,
        workspace_id=workspace_id,
        action="strategy.edited",
        entity_type="project_strategy",
        entity_id=strategy.id,
        actor_user_id=user_id,
        metadata={"version": strategy.version, "revision": strategy.revision},
    )
    db.commit()
    return strategy


def approve_strategy(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    strategy_id: uuid.UUID,
    user_id: uuid.UUID,
    override_reason: str | None = None,
) -> ProjectStrategy:
    strategy = get_strategy(db, workspace_id, project_id, strategy_id)
    if strategy.status == "approved":
        return strategy
    if strategy.status == "superseded":
        raise Conflict("该策略版本已被取代")
    check = strategy_logic.run_checks(strategy.strategy_json, _brand_dna(db, get_project(db, workspace_id, project_id)))
    if not check["ok"]:
        if not override_reason:
            raise Conflict("策略存在阻塞问题，需先修复或填写审批理由", details={"blockers": check["blockers"]})
        strategy.strategy_json = {**strategy.strategy_json, "approval_override": override_reason}
    # Redline 12: the brand DNA this strategy was reasoned from has since changed.
    # It must be re-checked before it becomes canonical again.
    from app.domains.staleness import service as staleness

    marks = staleness.open_marks_for(
        db, workspace_id=workspace_id, object_type="project_strategy", object_id=strategy.id
    )
    if marks:
        raise Conflict(
            "品牌信息已变更，需先核对策略再批准",
            details=staleness.block_details(db, workspace_id=workspace_id, marks=marks),
        )
    previous = current_strategy(db, project_id)
    if previous is not None and previous.id != strategy.id:
        previous.status = "superseded"
    strategy.status = "approved"
    strategy.approved_at = datetime.now(UTC)
    strategy.approved_by = user_id
    strategy.checks = check
    _sync_pillars(db, strategy, user_id)
    project = get_project(db, workspace_id, project_id)
    if project.status == "planning":
        transition(
            db,
            entity="project",
            current_state="planning",
            target_state="active",
            workspace_id=workspace_id,
            entity_id=project.id,
            actor_user_id=user_id,
        )
        project.status = "active"
    audit.record(
        db,
        workspace_id=workspace_id,
        action="strategy.approved",
        entity_type="project_strategy",
        entity_id=strategy.id,
        actor_user_id=user_id,
        metadata={
            "version": strategy.version,
            "superseded": previous.version if previous else None,
            "override": bool(override_reason),
        },
    )
    db.commit()
    return strategy


def _sync_pillars(db: Session, strategy: ProjectStrategy, user_id: uuid.UUID) -> None:
    """Materialise strategy pillars as entities. Idempotent by (project_id, key)."""
    existing = {p.key: p for p in db.scalars(select(ContentPillar).where(ContentPillar.project_id == strategy.project_id))}
    incoming_keys = set()
    for idx, p in enumerate(strategy.strategy_json.get("pillars", [])):
        incoming_keys.add(p["key"])
        pillar = existing.get(p["key"])
        if pillar is None:
            pillar = ContentPillar(workspace_id=strategy.workspace_id, project_id=strategy.project_id, key=p["key"])
            db.add(pillar)
        # AI-generated pillar objectives are prose (often 80-120 English chars), while
        # content_pillars.objective is a short VARCHAR(80). The structured
        # objective_code already carries the enum used by the UI and topic scoring;
        # keep the prose in the strategy JSON, but persist a bounded value here so
        # approving a valid strategy never fails at the database boundary.
        objective_code = str(p.get("objective_code") or "other").strip()[:24] or "other"
        pillar.strategy_id = strategy.id
        pillar.name = str(p.get("name") or p["key"])[:160]
        pillar.description = str(p.get("description") or "")
        pillar.objective = objective_code
        pillar.objective_code = objective_code
        pillar.target_audience = str(p.get("target_audience") or "")
        pillar.formats = list(p.get("formats") or [])
        pillar.priority = idx
        pillar.status = "active"
    # pillars dropped by the new strategy are archived, never hard-deleted
    for key, pillar in existing.items():
        if key not in incoming_keys and pillar.status == "active":
            pillar.status = "archived"


def _pillar_filters(project_id: uuid.UUID, include_archived: bool) -> list[Any]:
    clauses: list[Any] = [ContentPillar.project_id == project_id]
    if not include_archived:
        clauses.append(ContentPillar.status == "active")
    return clauses


def list_pillars(
    db: Session,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    include_archived: bool = False,
    *,
    limit: int = 20,
    offset: int = 0,
) -> list[ContentPillar]:
    get_project(db, workspace_id, project_id)
    stmt = (
        select(ContentPillar)
        .where(*_pillar_filters(project_id, include_archived))
        .order_by(ContentPillar.priority)
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_pillars(db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID, include_archived: bool = False) -> int:
    get_project(db, workspace_id, project_id)
    return int(
        db.scalar(
            select(func.count()).select_from(ContentPillar).where(*_pillar_filters(project_id, include_archived))
        )
        or 0
    )


def update_pillar(
    db: Session, *, workspace_id: uuid.UUID, pillar_id: uuid.UUID, user_id: uuid.UUID, patch: dict[str, Any]
) -> ContentPillar:
    pillar = db.scalar(select(ContentPillar).where(ContentPillar.id == pillar_id, ContentPillar.workspace_id == workspace_id))
    if pillar is None:
        raise NotFound("内容支柱不存在")
    for field in ("name", "description", "objective", "target_audience", "formats", "priority", "status"):
        if field in patch and patch[field] is not None:
            setattr(pillar, field, patch[field])
    audit.record(
        db,
        workspace_id=workspace_id,
        action="pillar.updated",
        entity_type="content_pillar",
        entity_id=pillar.id,
        actor_user_id=user_id,
    )
    db.commit()
    return pillar


def create_pillar(
    db: Session, *, workspace_id: uuid.UUID, project_id: uuid.UUID, user_id: uuid.UUID, data: dict[str, Any]
) -> ContentPillar:
    get_project(db, workspace_id, project_id)
    key = (data.get("key") or "").strip().lower().replace(" ", "-")
    if not key:
        raise ValidationFailed("支柱 key 不能为空")
    dup = db.scalar(
        select(func.count()).select_from(ContentPillar).where(ContentPillar.project_id == project_id, ContentPillar.key == key)
    )
    if dup:
        raise Conflict(f"该支柱 key 已存在：{key}")
    pillar = ContentPillar(
        workspace_id=workspace_id,
        project_id=project_id,
        key=key,
        name=data.get("name") or key,
        description=data.get("description") or "",
        objective=data.get("objective") or "awareness",
        objective_code=data.get("objective_code") or "other",
        target_audience=data.get("target_audience") or "",
        formats=data.get("formats") or [],
        priority=int(data.get("priority") or 0),
    )
    db.add(pillar)
    db.commit()
    return pillar


def _brand_dna(db: Session, project: ContentProject) -> dict[str, Any] | None:
    from app.domains.brands import service as brand_service

    profile = brand_service.current_profile(db, project.brand_id)
    return profile.profile_json.get("dna") if profile else None

def _brand_dna_version(db: Session, project: ContentProject) -> int | None:
    """Which approved DNA version this brand is on right now (ADR-0042 provenance)."""
    from app.domains.brands import service as brand_service

    profile = brand_service.current_profile(db, project.brand_id)
    return profile.version if profile else None


def validate_citations(strategy_json: dict[str, Any], allowed: list[str]) -> list[str]:
    """Citations must come from what the research step actually retrieved.

    Observed: the model cited facebook/instagram search results it never received,
    which would turn the source ledger into fiction. Anything outside the allowed set
    is dropped and reported.
    """
    allowed_set = {u for u in allowed if isinstance(u, str) and u.startswith("http")}
    refs = [r for r in (strategy_json.get("research_refs") or []) if isinstance(r, str)]
    if not allowed_set:
        return []  # nothing to validate against; caller reports "no external sources"
    unknown = [r for r in refs if r.startswith("http") and r not in allowed_set]
    return unknown


def collect_sources(strategy_json: dict[str, Any], sources: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Source ledger for a strategy version, provider sources first.

    Order matters: the retrieved list is the ground truth, so it must win the "origin"
    label. Using ``setdefault`` on the model's URLs first made every entry look
    ``model_cited`` and hid where a source actually came from.
    """
    ledger: dict[str, dict[str, Any]] = {}
    for entry in sources or []:
        url = str(entry.get("url") or "")
        if url.startswith("http"):
            ledger[url] = {**entry, "origin": entry.get("origin") or "provider"}
    for ref in strategy_json.get("research_refs") or []:
        if isinstance(ref, str) and ref.startswith("http"):
            ledger.setdefault(ref, {"url": ref, "origin": "model_cited"})
    return list(ledger.values())


def strategy_context(db: Session, project: ContentProject) -> dict[str, Any]:
    """What the strategy agent receives: brand DNA (approved), project setup, prior strategy."""
    from app.domains.brands import service as brand_service
    from app.domains.brands.models import Brand

    brand = db.get(Brand, project.brand_id)
    brand_dna = brand_service.current_profile(db, project.brand_id) if brand else None
    prior = current_strategy(db, project.id)
    return {
        "project": {
            "name": project.name,
            "description": project.description,
            "objective": project.objective,
            "primary_platform": project.primary_platform,
            "market": project.market,
            "locale": project.locale,
            "buyer_type": project.buyer_type,
            "start_date": project.start_date.isoformat() if project.start_date else None,
            "end_date": project.end_date.isoformat() if project.end_date else None,
            "cadence": project.cadence,
            "success_metrics": project.success_metrics,
            "target_audience": project.target_audience,
        },
        "brand": {
            "name": brand.name if brand else None,
            "dna_version": brand_dna.version if brand_dna else None,
            "dna": brand_dna.profile_json.get("dna") if brand_dna else None,
        },
        "prior_strategy": prior.strategy_json if prior else None,
        "research_available": False,
        "research_note": "当前未配置外部检索 provider，本策略只能基于品牌资料与项目设定推导，不得声称联网研究。",
    }
