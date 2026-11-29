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
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.agent_registry import get_agent, schema_for_task_type
from app.ai.orchestration.context_builder import PRODUCT_RULES, ContextBuilder
from app.ai.prompts.templates import get_prompt
from app.ai.providers.base import AIProvider, ProviderError_, ProviderResult
from app.ai.providers.registry import get_provider, resolve_model
from app.ai.schemas.base import normalize_nulls, to_json_schema
from app.core.errors import AppError
from app.domains.ai_runtime.models import (
    AgentEvent,
    AgentTask,
    AgentTaskRun,
    AgentUsageRecord,
)
from app.domains.identity.models import User, Workspace, WorkspaceMember

log = logging.getLogger("cgos.task_runner")


def _now() -> datetime:
    return datetime.now(UTC)


class TaskRunner:
    def __init__(self, db: Session, provider: AIProvider | None = None) -> None:
        self.db = db
        self._provider = provider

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
        except ProviderError_ as exc:
            run.status = "failed"
            run.error_json = {"code": exc.code, "message": exc.message, "retryable": exc.retryable}
            run.finished_at = _now()
            run.duration_ms = int((time.perf_counter() - started) * 1000)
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

        instruction = str(task.input_json.get("instruction") or "（无额外指令）")
        extra = {k: v for k, v in task.input_json.items() if k not in ("instruction",)}

        # Domain sections are loaded here, workspace-scoped, so agents get the same
        # bounded view of approved data regardless of who called them.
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

        system_prompt = get_prompt(task.task_type, spec.prompt_version)
        full_system = PRODUCT_RULES + "\n\n" + system_prompt
        user_prompt = ctx.render_user_prompt(instruction)
        run.prompt_text = user_prompt

        model = resolve_model(str(task.input_json.get("model_tier") or "default"))
        task.model_provider = self.provider.name
        task.model_name = model
        task.prompt_version = spec.prompt_version
        self.db.commit()

        result = self.provider.generate_structured(
            system=full_system,
            user=user_prompt,
            json_schema=json_schema,
            model=model,
            max_tokens=spec.max_tokens,
            timeout=float(spec.timeout_seconds),
        )
        run.raw_output = result.text
        self._record_usage(task, result)

        parsed = result.parsed or {}
        try:
            validated = schema.model_validate(normalize_nulls(schema, parsed))
        except Exception as validation_error:  # bounded single repair attempt
            run.validation_repair_attempted = True
            task.warnings = [*task.warnings, "输出未通过 schema 校验，已尝试一次修复"]
            self._event(task, "task.repair_attempted", {"error": str(validation_error)[:300]})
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
                max_tokens=spec.max_tokens,
                timeout=float(spec.timeout_seconds),
            )
            run.raw_output = result.text
            self._record_usage(task, result)
            validated = schema.model_validate(normalize_nulls(schema, result.parsed or {}))

        output = validated.model_dump()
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

    def _record_usage(self, task: AgentTask, result: ProviderResult) -> None:
        task.prompt_tokens = (task.prompt_tokens or 0) + (result.prompt_tokens or 0)
        task.completion_tokens = (task.completion_tokens or 0) + (result.completion_tokens or 0)
        self.db.add(
            AgentUsageRecord(
                workspace_id=task.workspace_id,
                task_id=task.id,
                provider=result.provider,
                model=result.model,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                latency_ms=result.latency_ms,
                fallback_used=result.fallback_used,
                request_id=result.request_id,
            )
        )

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
