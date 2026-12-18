"""Task runner: the single executing path for every AI task.

Responsibilities (blueprint §12, §27.6):
- load task + agent contract, enforce status/progress/cancel
- build context, render prompt, call provider through the adapter
- validate output against the agent schema, one bounded repair attempt
- persist attempts, events, usage; never raise into the HTTP layer
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.agent_registry import get_agent, schema_for_task_type
from app.ai.orchestration.context_builder import PRODUCT_RULES, ContextBuilder
from app.ai.prompts.templates import get_prompt
from app.ai.providers.base import AIProvider, ProviderError_, ProviderResult, TaskCancelled
from app.ai.providers.registry import get_provider
from app.ai.schemas.base import to_json_schema, validate_output
from app.core.config import get_settings
from app.core.errors import AppError, ValidationFailed
from app.domains.ai_runtime.models import (
    AgentEvent,
    AgentTask,
    AgentTaskRun,
    AgentToolRun,
    AgentUsageRecord,
)
from app.domains.identity.models import User, Workspace, WorkspaceMember

log = logging.getLogger("cgos.task_runner")


def _knowledge_ranking_query(input_json: dict[str, object]) -> str | None:
    """Text used only to prioritize knowledge; never a hard filter.

    A plan description is not a search query: treating every sentence as an AND filter
    would silently remove valid approved knowledge. The explicit ``user_instruction``
    is the only field allowed to become a strict filter.
    """
    for field in ("user_instruction", "instruction"):
        value = input_json.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _knowledge_search(input_json: dict[str, object]) -> str | None:
    """Only an explicit operator instruction is a hard knowledge filter."""
    value = input_json.get("user_instruction")
    return value.strip() if isinstance(value, str) and value.strip() else None


def _repair_parsed(result: ProviderResult) -> dict[str, Any]:
    """Re-parse the raw text when the adapter already JSON-decoded one nesting level.

    Observed: the provider sometimes returns the whole object *JSON-encoded as a string*
    inside the content field, so ``parsed`` becomes a single-key wrapper. Repairing this
    saves a model retry and keeps the trace honest (we record what was rejected).
    """
    parsed = result.parsed or {}
    if len(parsed) == 1:
        only_value = next(iter(parsed.values()))
        if isinstance(only_value, str):
            try:
                inner = json.loads(only_value)
            except json.JSONDecodeError:
                inner = None
            if isinstance(inner, dict):
                return inner
    # Some providers return enum-constrained fields as a JSON string ("\"sales\"").
    for key, value in list(parsed.items()):
        if isinstance(value, str) and value[:1] in ('"', "[", "{"):
            try:
                parsed[key] = json.loads(value)
            except json.JSONDecodeError:
                continue
    return parsed


def _truncate(payload: Any, limit: int) -> Any:
    text = json.dumps(payload, ensure_ascii=False, default=str)
    if len(text) <= limit:
        return payload
    return {"_truncated": True, "preview": text[:limit]}


def _validation_report(error: Exception) -> str:
    """Compact, actionable description of a schema rejection (paths + messages)."""
    errors = getattr(error, "errors", None)
    if callable(errors):
        parts = []
        for e in errors()[:8]:
            loc = ".".join(str(x) for x in e.get("loc", ()))
            parts.append(f"{loc}: {e.get('msg')}")
        return " | ".join(parts)
    return str(error)[:500]


def _project_scope(extra: dict[str, Any]) -> dict[str, Any]:
    """Return the project dict from either a direct project payload or a context section."""
    if not isinstance(extra, dict):
        return {}
    project = extra.get("project")
    if isinstance(project, dict):
        # ``load_project_section`` returns {"project": {...}}, while callers can pass
        # the project object directly. Normalize both without inventing fields.
        nested = project.get("project")
        if isinstance(nested, dict):
            return nested
        return project
    return {}


def _language_rule(extra: dict[str, Any]) -> str:
    """Derive the output language from structured project context only."""
    project = _project_scope(extra)
    locale = str(project.get("locale") or "").strip()
    market = str(project.get("market") or "").strip()
    if locale:
        return f"本次项目 locale 为 {locale}：请按该语言与地区习惯输出；未指定时默认简体中文。"
    if market and market != "domestic":
        return f"本次为外贸项目（market={market}）：请按目标市场与平台本地语言输出；未指定时默认简体中文。"
    return "本次未指定外贸 locale/market：默认用简体中文输出。"


def _now() -> datetime:
    return datetime.now(UTC)


class TaskRunner:
    def __init__(self, db: Session, provider: AIProvider | None = None) -> None:
        self.db = db
        self._provider = provider
        self._usage_tier: str | None = None
        # An injected provider (evals) owns the whole attempt and must never be swapped.
        self._provider_injected = provider is not None
        self._provider_switched = False
        # Set by ``_execute_once`` before a fallback call; a second failure is final.
        self._fallback_attempted = False
        # A workspace-owned provider must never silently use the deployment fallback.
        self._workspace_provider_used = False

    @property
    def provider(self) -> AIProvider:
        if self._provider is None:
            self._provider = get_provider()
        return self._provider

    # ------------------------------------------------------------------ public
    def execute(self, task_id: uuid.UUID) -> AgentTask:
        task = self.db.get(AgentTask, task_id)
        if task is None:
            raise AppError(f"任务不存在：{task_id}")
        if task.status not in ("queued", "running"):
            return task
        if task.cancel_requested:
            self._finish(task, "cancelled", code="CANCELLED", message="用户取消了任务")
            return task

        task.status = "running"
        task.started_at = task.started_at or _now()
        self._event(task, "task.started", {"attempt": task.attempts + 1})
        self.db.commit()

        attempt = task.attempts + 1
        task.attempts = attempt
        run = AgentTaskRun(task_id=task.id, attempt=attempt, status="running", started_at=_now())
        self.db.add(run)
        self.db.commit()

        started = time.perf_counter()
        try:
            self._execute_once(task, run)
            run.status = "succeeded"
            run.finished_at = _now()
            run.duration_ms = int((time.perf_counter() - started) * 1000)
            self._finish(task, "succeeded")
        except TaskCancelled as exc:
            # The request really was aborted (not merely "we stopped waiting").
            run.status = "cancelled"
            run.error_json = {"code": "CANCELLED", "message": str(exc)}
            run.finished_at = _now()
            run.duration_ms = int((time.perf_counter() - started) * 1000)
            self._finish(task, "cancelled", code="CANCELLED", message=str(exc))
        except ProviderError_ as exc:
            run.status = "failed"
            run.error_json = {"code": exc.code, "message": exc.message, "retryable": exc.retryable}
            run.finished_at = _now()
            run.duration_ms = int((time.perf_counter() - started) * 1000)
            # ADR-0026: a retryable provider outage may switch once to the deployment's
            # secondary endpoint. This is not a retry of the same provider and not
            # available for validation, budget, routing or cancellation errors.
            if (
                exc.retryable
                and not self._provider_injected
                and not self._provider_switched
                and not self._fallback_attempted
                and not self._workspace_provider_used
                and task.status == "running"
                and not task.cancel_requested
            ):
                try:
                    from app.ai.providers.registry import get_fallback_provider

                    fallback = get_fallback_provider()
                except ValueError as cfg_error:
                    log.error("fallback provider misconfigured: %s", cfg_error)
                    fallback = None
                if fallback is not None:
                    self._switch_to_fallback(task, previous=self.provider.name, fallback=fallback, exc=exc)
                    self.db.commit()
                    return self.execute(task.id)
            # ``retryable`` used to be recorded and then ignored: every failure ended
            # the task on the first attempt. A transient empty body (measured on Agnes)
            # succeeds on retry, so bounded retries are worth it; a deterministic parse
            # error is not, and the provider marks it non-retryable.
            if exc.retryable and not self._fallback_attempted and task.attempts < (task.max_attempts or 1):
                self._event(
                    task,
                    "task.retry_scheduled",
                    {"attempt": task.attempts, "max": task.max_attempts, "code": exc.code},
                )
                self.db.commit()
                return self.execute(task.id)
            self._finish(task, "failed", code=exc.code, message=exc.message)
        except Exception as exc:
            log.exception("task %s crashed", task.id)
            run.status = "failed"
            run.error_json = {"code": "INTERNAL_ERROR", "message": str(exc)[:500], "retryable": False}
            run.finished_at = _now()
            self._finish(task, "failed", code="INTERNAL_ERROR", message=str(exc)[:500])
        finally:
            self.db.commit()
        return task

    # ----------------------------------------------------------------- private
    def _switch_to_fallback(self, task: AgentTask, *, previous: str, fallback: AIProvider, exc: ProviderError_) -> None:
        self._provider = fallback
        self._fallback_attempted = True
        self._provider_switched = True
        snapshot = dict(task.input_json.get("_routing_snapshot") or {})
        snapshot["provider"] = fallback.name
        snapshot["fallback"] = {
            "used": True,
            "from_provider": previous,
            "to_provider": fallback.name,
            "trigger_code": exc.code,
            "attempt": task.attempts,
        }
        task.input_json = {**task.input_json, "_routing_snapshot": snapshot}
        task.model_provider = fallback.name
        task.warnings = [*task.warnings, f"主模型不可用（{exc.code}），已切换到备用模型"]
        self._event(
            task,
            "task.fallback_switched",
            {"from_provider": previous, "to_provider": fallback.name, "code": exc.code, "attempt": task.attempts},
        )

    def _execute_once(self, task: AgentTask, run: AgentTaskRun) -> None:
        spec = get_agent(task.agent_key)
        resolved = schema_for_task_type(task.task_type)
        if resolved is None or resolved[0].key != spec.key:
            raise ProviderError_("TASK_TYPE_NOT_SUPPORTED", f"{spec.key} 不支持任务类型 {task.task_type}")
        schema = resolved[1]
        json_schema = to_json_schema(schema)

        workspace = self.db.get(Workspace, task.workspace_id)
        if workspace is None:
            raise ProviderError_("WORKSPACE_MISSING", "工作区不存在")
        member = self.db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == (task.created_by or uuid.uuid4()),
            )
        )
        user = self.db.get(User, task.created_by) if task.created_by else None
        if user is None:
            raise ProviderError_("ACTOR_MISSING", "任务发起人不存在")
        if member is None:
            member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="viewer")

        # Tools the agent may need must run BEFORE the prompt is built, so the model
        # reasons over real evidence instead of guessing what the web might say.
        tool_context = self._run_task_tools(task, spec)

        instruction = str(task.input_json.get("instruction") or "（无额外指令）")
        if tool_context:
            extra_tools = {"tool_results": tool_context}
        else:
            extra_tools = {}
        # Internal UUID bindings are already reflected in the loaded project/brand
        # sections. Do not duplicate raw identifiers in the prompt.
        extra = {k: v for k, v in task.input_json.items() if k not in ("instruction", "project_id", "content_id", "brand_id")}

        # Domain sections are loaded here, workspace-scoped, so agents get the same
        # bounded view of approved data regardless of who called them.
        extra = self._load_domain_context(task, spec, extra)

        if extra_tools:
            extra = {**extra, **extra_tools}
        ctx = ContextBuilder(self.db).build(
            workspace=workspace,
            member=member,
            user=user,
            agent_key=spec.key,
            task_type=task.task_type,
            instruction=instruction,
            extra=extra,
            include=tuple(spec.context_profile.get("sections", ("workspace",))),
        )
        run.context_snapshot = ctx.to_snapshot()

        # Skills are server-owned prompt guidance loaded only through enabled bindings.
        # They are appended after the fixed prompt and before any user data; they cannot
        # change tools, schemas, budgets or content state.
        from app.domains.skills import service as skill_service

        loaded_skills = skill_service.enabled_skills(self.db, task.workspace_id, spec.key)
        system_prompt = get_prompt(task.task_type, spec.prompt_version)
        # Project locale/market is structured context, not a user-edit override. Keep the
        # domestic default (zh-CN) and let foreign-trade projects opt into localized copy.
        language_rule = _language_rule(extra)
        full_system = PRODUCT_RULES + "\n\n" + language_rule + "\n\n" + system_prompt + skill_service.skills_prompt(loaded_skills)
        # Persist the exact immutable version used for this attempt. Feedback is later
        # attributed only through this server-side reference; clients cannot set it.
        from app.domains.evals.service import get_or_create_version

        actual_version = get_or_create_version(
            self.db,
            workspace_id=task.workspace_id,
            agent_key=spec.key,
            task_type=task.task_type,
            created_by=task.created_by,
        )
        task.input_json = {
            **task.input_json,
            "_skill_snapshot": skill_service.skill_snapshot(loaded_skills),
            "_agent_version_id": str(actual_version.id),
            "_agent_version_fingerprint": actual_version.fingerprint,
        }
        user_prompt = ctx.render_user_prompt(instruction)
        run.prompt_text = user_prompt

        # Workspace routing wins over deployment defaults. The provider connection itself
        # stays deployment-owned; a workspace can only choose among the documented tiers.
        from app.domains.identity.model_routing import provider_for_routing, resolve_routing
        from app.domains.identity.workspace_provider import active_spec

        requested_tier = task.input_json.get("model_tier")
        if requested_tier not in (None, "", "default", "fast"):
            raise ProviderError_("MODEL_TIER_INVALID", f"未知的模型层级：{requested_tier}")
        from app.domains.identity.ai_budget import evaluate as evaluate_budget

        try:
            budget = evaluate_budget(self.db, workspace, agent_key=spec.key, requested_tier=requested_tier)
            if not budget.allowed:
                raise ProviderError_(budget.code, budget.message)
            routing = resolve_routing(workspace).for_agent(spec.key, requested_tier)
        except ValidationFailed as exc:
            raise ProviderError_("MODEL_ROUTING_INVALID", exc.message) from exc
        settings = get_settings()
        workspace_spec = None
        if self._provider is None and routing.provider_mode != "mock":
            workspace_spec = active_spec(self.db, workspace.id, settings)
        if self._provider is None:
            if workspace_spec is not None:
                from app.ai.providers.registry import build_openai_compatible_provider

                self._provider = build_openai_compatible_provider(
                    base_url=workspace_spec.base_url,
                    api_key=workspace_spec.api_key,
                    default_model=workspace_spec.default_model,
                    fast_model=workspace_spec.fast_model,
                    timeout=routing.timeout_seconds,
                    max_tokens=routing.max_tokens,
                )
                self._workspace_provider_used = True
            else:
                self._provider = get_provider(provider=provider_for_routing(routing.provider_mode, settings))
        model = routing.model
        if workspace_spec is not None:
            # Workspace provider owns both tiers; a name from deployment routing must
            # never be sent to a different vendor's endpoint.
            model = workspace_spec.default_model if routing.tier == "default" else workspace_spec.fast_model
        # The fallback endpoint may only serve its configured model, never a workspace
        # model name that belongs to the primary provider.
        if self._provider_switched:
            model = get_settings().llm_fallback_default_model or model
        task.model_provider = self.provider.name
        task.model_name = model
        # Persist the actual tier and source *before* the provider call. ``_record_usage``
        # must attribute to the tier actually used, not the tier written on the next run.
        snapshot = {
            "tier": routing.tier,
            "model": model,
            "source": routing.source,
            "agent_key": routing.agent_key,
            "provider_mode": routing.provider_mode,
            "provider_source": "workspace" if self._workspace_provider_used else "deployment",
            "max_tokens": routing.max_tokens,
            "timeout_seconds": routing.timeout_seconds,
        }
        if self._provider_switched:
            snapshot["provider"] = task.model_provider
            snapshot["fallback"] = dict((task.input_json.get("_routing_snapshot") or {}).get("fallback") or {})
        task.input_json = {**task.input_json, "_routing_snapshot": snapshot}
        self._usage_tier = routing.tier
        task.prompt_version = spec.prompt_version
        self.db.commit()

        self._raise_if_cancelled(task)  # checkpoint 1: before the first call
        result = self.provider.generate_structured(
            system=full_system,
            user=user_prompt,
            json_schema=json_schema,
            model=model,
            max_tokens=min(spec.max_tokens, routing.max_tokens),
            timeout=min(float(spec.timeout_seconds), routing.timeout_seconds),
            should_cancel=self._cancel_probe(task),
        )
        run.raw_output = result.text
        if self._provider_switched:
            result.fallback_used = True
        self._record_usage(task, result)

        parsed = _repair_parsed(result)
        try:
            validated = validate_output(schema, parsed)
        except Exception as validation_error:  # bounded single repair attempt
            run.validation_repair_attempted = True
            # Keep every rejected payload: the FINAL raw_output would otherwise hide the
            # real cause and make debugging guesswork.
            self.db.add(
                AgentEvent(
                    workspace_id=task.workspace_id,
                    task_id=task.id,
                    event_type="task.validation_failed",
                    payload={
                        "error": _validation_report(validation_error),
                        "rejected_output": _truncate(parsed, 8000),
                    },
                )
            )
            task.warnings = [*task.warnings, "输出未通过 schema 校验，已尝试一次修复"]
            self._event(task, "task.repair_attempted", {"error": _validation_report(validation_error)})
            repair_prompt = (
                user_prompt
                + "\n\n## 上一次输出不符合 schema\n"
                + json.dumps(parsed, ensure_ascii=False)[:2000]
                + "\n\n校验错误：\n"
                + str(validation_error)[:800]
                + "\n请严格按 schema 重新输出完整 JSON。"
            )
            result = self.provider.generate_structured(
                system=full_system,
                user=repair_prompt,
                json_schema=json_schema,
                model=model,
                max_tokens=min(spec.max_tokens, routing.max_tokens),
                timeout=min(float(spec.timeout_seconds), routing.timeout_seconds),
            )
            run.raw_output = result.text
            self._record_usage(task, result)
            try:
                validated = validate_output(schema, _repair_parsed(result))
            except Exception as second_error:
                self.db.add(
                    AgentEvent(
                        workspace_id=task.workspace_id,
                        task_id=task.id,
                        event_type="task.validation_failed",
                        payload={
                            "attempt": "repair",
                            "error": _validation_report(second_error),
                            "rejected_output": _truncate(result.parsed or {}, 8000),
                        },
                    )
                )
                self.db.commit()
                raise ValidationFailed(
                    f"模型输出两次未通过 schema 校验：{_validation_report(second_error)[:400]}"
                ) from second_error

        output = validated.model_dump()
        if spec.key == "growth_analyst":
            output = self._check_growth_review(task, output)
        if spec.key in ("content_researcher", "trend_researcher", "competitor_analyst"):
            output = self._enforce_research_claims(task, output, tool_context)
        # Final guard: even if the abort failed or arrived late, a cancelled task must
        # never persist its result nor advance the plan. This layer is independent of
        # provider cancellation capability.
        self._raise_if_cancelled(task)
        task.output_json = output
        task.artifact_type = spec.artifact_type
        task.warnings = [*task.warnings, *(result.warnings or []), *output.get("warnings", [])]
        run.output_json = output
        self.db.commit()

        # Domain-owned artifact persistence (e.g. a brand DNA draft becomes vN+1).
        from app.domains.ai_runtime.artifacts import persist_artifact

        persist_artifact(self.db, task, output)
        self._event(task, "task.artifact_persisted", {"artifact_type": spec.artifact_type})
        self.db.commit()

        # A script audit is a review artifact, not a workflow script version. It is
        # attached only after the ordinary artifact sink has finished.
        if task.task_type == "script_review":
            self._persist_script_review(task, output)
            self.db.commit()

    @staticmethod
    def _quality_event_counts(events: list[Any]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for event in events:
            counts[event.event_type] = counts.get(event.event_type, 0) + 1
        return counts

    def _load_domain_context(self, task: AgentTask, spec: Any, extra: dict[str, Any]) -> dict[str, Any]:
        """Load approved, workspace-scoped sections for a production task.

        The evaluator reuses this so offline cases exercise the same context
        assembly. Only sections declared by the Agent contract are loaded.
        """
        if "project" in spec.context_profile.get("sections", ()):
            from app.ai.orchestration.sections import load_project_section

            project_id_raw = task.input_json.get("project_id") or (str(task.project_id) if task.project_id else None)
            if project_id_raw:
                section = load_project_section(self.db, task.workspace_id, uuid.UUID(str(project_id_raw)))
                if section is not None:
                    extra.setdefault("project", section)
                    extra.setdefault("project_brief", section.get("project"))
                extra["project_id"] = str(project_id_raw)

        if "brand" in spec.context_profile.get("sections", ()):
            from app.ai.orchestration.sections import load_brand_section

            brand_id_raw = task.input_json.get("brand_id")
            section = None
            if brand_id_raw:
                section = load_brand_section(self.db, task.workspace_id, uuid.UUID(str(brand_id_raw)))
            extra.pop("brand_id", None)
            if brand_id_raw:
                extra["brand_id"] = brand_id_raw
            if section is not None:
                extra.setdefault("brand", section)
                extra.setdefault("brand_brief", {"dna": section.get("current_dna"), "name": section.get("brand", {}).get("name")})

        if "schedule" in spec.context_profile.get("sections", ()):
            from app.ai.orchestration.sections import load_schedule_section

            project_raw = task.input_json.get("project_id") or (str(task.project_id) if task.project_id else None)
            extra["schedule"] = load_schedule_section(
                self.db,
                task.workspace_id,
                uuid.UUID(str(project_raw)) if project_raw else None,
            )

        if "knowledge" in spec.context_profile.get("sections", ()):
            # Only APPROVED, unexpired, in-scope knowledge may reach the model (ADR-0005).
            from app.domains.knowledge import memory as memory_service
            from app.domains.knowledge import retrieval_trace
            from app.domains.knowledge import service as knowledge_service

            brand_raw = task.input_json.get("brand_id")
            project_raw = task.input_json.get("project_id") or (str(task.project_id) if task.project_id else None)
            search = _knowledge_search(task.input_json)
            ranking_query = _knowledge_ranking_query(task.input_json)
            scope_brand = uuid.UUID(str(brand_raw)) if brand_raw else None
            scope_project = uuid.UUID(str(project_raw)) if project_raw else None
            knowledge_items = knowledge_service.active_knowledge(
                self.db,
                task.workspace_id,
                brand_id=scope_brand,
                project_id=scope_project,
                query=search,
                ranking_query=ranking_query,
                # Scan the same wider window so the operator can see how many valid
                # items were omitted, but only cite and prompt with MAX_CITED_ITEMS.
                limit=retrieval_trace.ACTIVE_SCAN_LIMIT,
            )
            # Durable memory types and knowledge share one provenance-carrying
            # retrieval view (ADR-0031); only approved/unexpired memory is included.
            memory_items = memory_service.retrieval_rows(
                self.db,
                task.workspace_id,
                brand_id=scope_brand,
                project_id=scope_project,
                limit=retrieval_trace.ACTIVE_SCAN_LIMIT,
            )
            items = knowledge_service.rank_hybrid(
                knowledge_items + memory_items,
                query=search,
                ranking_query=ranking_query,
            )
            # Give the model and the operator the same bounded, traceable view.
            extra.pop("knowledge", None)
            extra["memory"] = retrieval_trace.cite(
                items,
                ranking_query,
                truncated=len(items) >= retrieval_trace.ACTIVE_SCAN_LIMIT,
            )
            for stale_key in ("memory_items", "retrieval_mode", "retrieval_query"):
                extra.pop(stale_key, None)

        if "metrics" in spec.context_profile.get("sections", ()):
            # The analyst must see the same sufficiency verdict the API computes, so it
            # cannot "discover" a trend in 15 views.
            from app.domains.insights import service as insights_service

            project_id_raw = task.input_json.get("project_id")
            data = insights_service.analytics(
                self.db, task.workspace_id, project_id=uuid.UUID(str(project_id_raw)) if project_id_raw else None
            )
            extra.setdefault(
                "metrics",
                {
                    "series": data["series"],
                    "totals": data["totals"],
                    "sufficiency": data["sufficiency"],
                },
            )

        if "content_script" in spec.context_profile.get("sections", ()):
            # Production planning must read the approved script; without it the model
            # (correctly) refuses to invent shots and the whole step is wasted.
            content_id_raw = task.input_json.get("content_id")
            if content_id_raw:
                from app.domains.content import service as content_service

                content = content_service.get_content(self.db, task.workspace_id, uuid.UUID(str(content_id_raw)))
                version = content_service.current_version(self.db, content)
                extra.setdefault(
                    "content_script",
                    {
                        "content": {"title": content.title, "content_type": content.content_type, "platform": content.platform},
                        "version": version.version if version else None,
                        "script": version.content_json if version else None,
                    },
                )

        if "research_sources" in spec.context_profile.get("sections", ()):
            # Trend/competitor research may only cite what the user supplied. The API
            # and runner both enforce the provenance requirement.
            urls = [u for u in (task.input_json.get("research_urls") or []) if isinstance(u, str)]
            extra.setdefault("research_urls", urls)
            extra.setdefault("research_available", bool(urls))

        if "workflow_h_actions" in spec.context_profile.get("sections", ()):
            # The closed action list is server-owned. The prompt receives labels and
            # binding requirements, never workflow keys or mutable topology.
            from app.domains.orchestration.director import ACTIONS

            labels = {
                "strategy": "制定内容策略",
                "topics": "生成选题池",
                "script": "生成脚本",
                "production": "生成拍摄方案",
                "growth_review": "增长复盘",
                "diagnose": "内容诊断",
                "knowledge": "沉淀经验",
                "script_review": "审核脚本（人工发起返修计划）",
                "script_revision_loop": "审核并返修（逐轮人工决定）",
                "audience": "受众洞察",
                "calendar": "内容日历提案",
                "experiment": "增长实验设计",
                "experiment_review": "增长实验复盘",
                "visual": "视觉分镜提案",
                "repurpose": "内容改编",
                "platform_format": "平台格式与发布检查",
                "community": "社区反馈洞察",
                "quality_audit": "AI 质量审计",
                "trend_research": "趋势与选题研究",
                "competitor_analysis": "参考账号分析",
                "director_brief": "内容总监工作简报",
                "strategy_quality_review": "内容策略质量复核",
            }
            extra.setdefault(
                "workflow_h_actions",
                [
                    {
                        "action": key,
                        "label": labels.get(key, key),
                        "requires_project": spec.needs_project,
                        "requires_content": spec.needs_content,
                    }
                    for key, spec in ACTIONS.items()
                ],
            )

        if "quality_evidence" in spec.context_profile.get("sections", ()):
            from app.domains.ai_runtime.models import AgentEvent, AgentTaskRun

            # Audit only real workspace records. The cap is deliberately small so the
            # auditor reasons over a deterministic, inspectable evidence window rather
            # than an unbounded history. No prompts or raw model output are included.
            recent_tasks = list(
                self.db.scalars(
                    select(AgentTask)
                    .where(AgentTask.workspace_id == task.workspace_id, AgentTask.id != task.id)
                    .order_by(AgentTask.created_at.desc(), AgentTask.id.desc())
                    .limit(50)
                )
            )
            task_ids = [t.id for t in recent_tasks]
            # AgentTaskRun has no workspace_id; scope it through the workspace tasks
            # above so another tenant's runs can never enter the snapshot.
            failed_runs = (
                list(
                    self.db.scalars(
                        select(AgentTaskRun)
                        .where(
                            AgentTaskRun.task_id.in_(task_ids),
                            AgentTaskRun.status == "failed",
                        )
                        .order_by(AgentTaskRun.started_at.desc(), AgentTaskRun.id.desc())
                        .limit(30)
                    )
                )
                if task_ids
                else []
            )
            events = (
                list(
                    self.db.scalars(
                        select(AgentEvent)
                        .where(AgentEvent.workspace_id == task.workspace_id)
                        .order_by(AgentEvent.created_at.desc(), AgentEvent.id.desc())
                        .limit(60)
                    )
                )
                if task_ids
                else []
            )
            counts: dict[str, int] = {}
            for t in recent_tasks:
                key = f"{t.task_type}:{t.status}"
                counts[key] = counts.get(key, 0) + 1
            extra.setdefault(
                "quality_evidence",
                {
                    "window_tasks": len(recent_tasks),
                    "task_status_counts": counts,
                    "failed_tasks": [
                        {
                            "id": str(t.id),
                            "task_type": t.task_type,
                            "agent_key": t.agent_key,
                            "error": t.error_code,
                        }
                        for t in recent_tasks
                        if t.status == "failed"
                    ][:20],
                    "failed_runs": [
                        {
                            "id": str(r.id),
                            "task_id": str(r.task_id),
                            "attempt": r.attempt,
                            "code": (r.error_json or {}).get("code"),
                        }
                        for r in failed_runs
                    ],
                    "event_type_counts": self._quality_event_counts(events),
                },
            )

        return extra

    def _persist_script_review(self, task: AgentTask, output: dict[str, Any]) -> None:
        """Attach an AI audit to its exact version, only if that version is still current.

        A review of an old script must never unlock approval of a newer edit. The task
        still succeeds and keeps its audit artifact; the API reports that no review was
        recorded, and the human must re-run it against the current version.
        """
        from app.domains.content import service as content_service
        from app.domains.reviews import service as review_service

        raw_content = task.input_json.get("content_id")
        raw_version = task.input_json.get("version_id")
        if not raw_content or not raw_version:
            task.warnings = [*task.warnings, "脚本质检缺少内容/版本绑定，未生成审核记录"]
            return
        content = content_service.get_content(self.db, task.workspace_id, uuid.UUID(str(raw_content)))
        if str(content.current_version_id) != str(raw_version):
            task.warnings = [*task.warnings, "审核期间脚本已更新；本次审核仅对旧版本有效，未记录为当前版本审核"]
            return
        review_service.create_ai_review(
            self.db,
            workspace_id=task.workspace_id,
            content_id=content.id,
            version_id=uuid.UUID(str(raw_version)),
            task_id=task.id,
            output=output,
            evidence=task.input_json.get("review_evidence") or {},
        )

    def _cancel_probe(self, task: AgentTask) -> Callable[[], bool]:
        """Read ``cancel_requested`` from the database, not from the in-memory object.

        The cancel endpoint runs in a different session/worker, so the loaded task
        instance would never see the update.
        """
        from sqlalchemy import select as _select

        task_id = task.id

        def probe() -> bool:
            row = self.db.execute(_select(AgentTask.cancel_requested).where(AgentTask.id == task_id)).scalar()
            return bool(row)

        return probe

    def _raise_if_cancelled(self, task: AgentTask) -> None:
        if self._cancel_probe(task)():
            raise TaskCancelled("取消请求已生效")

    def _run_task_tools(self, task: AgentTask, spec: Any) -> dict[str, Any] | None:
        """Execute the agent's required tools through the policy gate.

        Only tools declared in ``requires_tools`` are run, each one through
        ``ToolGate.check``. A denied/unavailable tool raises and the step fails loudly
        (the plan engine turns an optional step failure into a skip with the reason).
        """
        needed = list(getattr(spec, "requires_tools", ()) or ())
        if not needed:
            return None
        from app.ai.tool_registry import ToolGate

        gate = ToolGate(self.db)
        for tool_key in needed:
            gate.check(agent_key=spec.key, allowed_tools=spec.allowed_tools, tool_key=tool_key)
        if "search_web" in needed:
            return self._run_search(task)
        return None

    def _brand_brief_from_db(self, task: AgentTask) -> dict[str, Any] | None:
        """Domain sections are loaded below, but tools run *before* that; read the brief here."""
        brand_id = task.input_json.get("brand_id")
        if not brand_id:
            return None
        from app.ai.orchestration.sections import load_brand_section

        section = load_brand_section(self.db, task.workspace_id, uuid.UUID(str(brand_id)))
        if section is None:
            return None
        # brand_context() exposes the approved DNA under ``current_dna``; reading the wrong
        # key silently degrades search queries to the project objective — keep them in sync.
        return {"dna": section.get("current_dna"), "name": section.get("brand", {}).get("name")}

    def _instruction_for(self, task: AgentTask) -> str:
        """Step instruction with the plan's own preamble stripped.

        The plan puts ``项目目标：<plan objective>`` first; for search queries that preamble
        is noise, so we keep only the step-specific part when there is one.
        """
        raw = str(task.input_json.get("instruction") or "")
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        step_lines = [ln for ln in lines if not ln.startswith("项目目标：")]
        return "\n".join(step_lines) or (lines[0] if lines else "")

    def _project_brief_from_db(self, task: AgentTask) -> dict[str, Any] | None:
        project_id = task.input_json.get("project_id") or (str(task.project_id) if task.project_id else None)
        if not project_id:
            return None
        from app.ai.orchestration.sections import load_project_section

        section = load_project_section(self.db, task.workspace_id, uuid.UUID(str(project_id)))
        return section.get("project") if section else None

    def _run_search(self, task: AgentTask) -> dict[str, Any]:
        from app.ai.research import ResearchUnavailable, guard, search

        brief = task.input_json.get("brand_brief") if isinstance(task.input_json.get("brand_brief"), dict) else None
        project = task.input_json.get("project") if isinstance(task.input_json.get("project"), dict) else None
        if brief is None:
            brief = self._brand_brief_from_db(task)
        if project is None:
            project = self._project_brief_from_db(task)
        objective = self._instruction_for(task)[:200]
        queries = guard.build_queries(brief, project, objective)
        if not queries:
            queries = [" ".join(objective.split())[:24]]

        attempts: list[dict[str, Any]] = []
        best: dict[str, Any] | None = None
        for q in queries[:2]:  # bounded: at most two attempts, never a search loop
            try:
                result = search(q)
            except ResearchUnavailable as exc:
                attempts.append({"query": q, "error": str(exc)})
                self._event(task, "tool.search_failed", {"query": q, "error": str(exc)})
                self.db.commit()
                continue
            payload = result.to_dict()
            attempts.append(payload)
            self._event(
                task,
                "tool.search",
                {
                    "query": q,
                    "mode": payload["mode"],
                    "sources": [s["url"] for s in payload["sources"]],
                    "latency_ms": payload["latency_ms"],
                },
            )
            self.db.commit()
            if result.usable:
                best = payload
                break
            best = best or payload

        if best is None:
            raise ResearchUnavailable("检索工具不可用：" + "；".join(a.get("error", "") for a in attempts))

        self.db.add(
            AgentToolRun(
                workspace_id=task.workspace_id,
                task_id=task.id,
                tool_key="search_web",
                arguments={"queries": queries[:2]},
                outcome="ok",
                output_json={"mode": best.get("mode"), "sources": len(best.get("sources") or [])},
                duration_ms=sum(int(a.get("latency_ms") or 0) for a in attempts),
            )
        )
        self.db.commit()
        return {"search": best, "attempts": attempts, "queries": queries[:2]}

    def _check_growth_review(self, task: AgentTask, output: dict[str, Any]) -> dict[str, Any]:
        """Deterministic checks on a growth review.

        Observed: facts arrived as "7天内累计为15" — the number survived but the metric
        did not, so the statement cannot be audited. Also: an empty recommendation list
        is honest but must never be silent.
        """
        warnings: list[str] = []
        vague: list[str] = []
        for fact in output.get("facts") or []:
            statement = str(fact.get("statement") or "")
            metric = str(fact.get("metric") or "")
            core = metric.split("(")[0].strip()
            if core and core not in statement and metric not in statement:
                vague.append(statement)
        if vague:
            warnings.append(f"{len(vague)} 条事实未在句子中写明指标，无法核对：{vague[0][:40]}")
        if not (output.get("recommendations") or []):
            summary = str(output.get("summary") or "")
            if "不足" not in summary and "累积" not in summary:
                warnings.append("没有任何建议，但 summary 未说明原因")
        if warnings:
            output["warnings"] = [*output.get("warnings", []), *warnings]
        self._event(task, "growth.guard", {"violations": warnings})
        self.db.commit()
        return output

    def _enforce_research_claims(
        self, task: AgentTask, output: dict[str, Any], tool_context: dict[str, Any] | None
    ) -> dict[str, Any]:
        """Deterministic post-check: claims must match the evidence we actually have."""
        from app.ai.research import guard

        search_block = (tool_context or {}).get("search") or {}
        mode = str(search_block.get("mode") or "none")
        allowed = [s.get("url") for s in (search_block.get("sources") or []) if s.get("url")]
        if task.task_type in ("trend_research", "competitor_analysis"):
            # These specialists have no live search tool yet. They may only cite links
            # the user supplied, so the "grounded" mode is never implied without them.
            supplied = [u for u in (task.input_json.get("research_urls") or []) if isinstance(u, str)]
            mode = "grounded" if supplied else "none"
            allowed = supplied

        output["mode"] = mode
        output["research_available"] = mode in ("grounded", "weak") and bool(allowed)
        claims = [
            str(output.get("summary") or ""),
            *[str(f.get("claim") or "") + " " + str(f.get("evidence") or "") for f in output.get("findings") or []],
            *[str(k) for k in output.get("key_points") or []],
        ]
        problems = guard.check_claims(claims, allowed, mode)
        if problems:
            output["warnings"] = [*output.get("warnings", []), *problems]
            if mode == "none":
                # No evidence at all: strip the fabricated confidence instead of shipping it.
                output["findings"] = [f for f in output.get("findings") or [] if str(f.get("source") or "") in ("", "None")]
                output["sources_used"] = []
        self._event(task, "research.guard", {"mode": mode, "violations": problems, "allowed_sources": len(allowed)})
        self.db.commit()
        return output

    def _record_usage(self, task: AgentTask, result: ProviderResult) -> None:
        task.prompt_tokens = (task.prompt_tokens or 0) + (result.prompt_tokens or 0)
        task.completion_tokens = (task.completion_tokens or 0) + (result.completion_tokens or 0)
        from app.domains.ai_runtime.usage import cost_for, load_prices

        record = AgentUsageRecord(
            workspace_id=task.workspace_id,
            task_id=task.id,
            provider=result.provider,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            latency_ms=result.latency_ms,
            fallback_used=result.fallback_used,
            request_id=result.request_id,
            model_tier=getattr(self, "_usage_tier", None),
            agent_key=task.agent_key,
        )
        input_cost, output_cost = cost_for(record, load_prices(get_settings()))
        record.input_cost_usd = input_cost
        record.output_cost_usd = output_cost
        self.db.add(record)

    def _finish(self, task: AgentTask, status: str, *, code: str | None = None, message: str | None = None) -> None:
        task.status = status
        task.finished_at = _now()
        if task.started_at:
            task.duration_ms = int((task.finished_at - task.started_at).total_seconds() * 1000)
        if code:
            task.error_code = code
        if message:
            task.error_message = message
        self._event(task, f"task.{status}", {"code": code or ""})
        self.db.commit()
        if status in ("succeeded", "failed", "cancelled"):
            try:
                from app.domains.orchestration.engine import on_task_finished

                on_task_finished(self.db, task_id=task.id)
            except Exception:
                log.exception("plan hook failed for task %s", task.id)

    def _event(self, task: AgentTask, event_type: str, payload: dict[str, Any]) -> None:
        self.db.add(AgentEvent(workspace_id=task.workspace_id, task_id=task.id, event_type=event_type, payload=payload))


def execute_task_job(task_id: str) -> None:
    """Entry point used by both inline execution and Celery workers."""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        TaskRunner(db).execute(uuid.UUID(task_id))
    finally:
        db.close()
