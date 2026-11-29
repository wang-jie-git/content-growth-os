"""Celery task wrappers. They only call domain services / the runner."""

from __future__ import annotations

from app.ai.orchestration.runner import execute_task_job
from app.tasks.celery_app import celery_app


@celery_app.task(name="cgos.run_agent_task", bind=True, max_retries=0)
def run_agent_task(self, task_id: str) -> None:
    execute_task_job(task_id)
