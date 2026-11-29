"""Deterministic transition engine. Only domain services may call ``transition``."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import InvalidStateTransition
from app.domains.identity.models import AuditEvent
from app.workflows.definitions import table_for


def can_transition(entity: str, current: str, target: str) -> bool:
    table = table_for(entity)
    return target in table.get(current, set())


def transition(
    db: Session,
    *,
    entity: str,
    current_state: str,
    target_state: str,
    workspace_id: uuid.UUID,
    entity_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_kind: str = "user",
    metadata: dict[str, Any] | None = None,
) -> None:
    if not can_transition(entity, current_state, target_state):
        raise InvalidStateTransition(
            f"{entity} 不能从 {current_state} 转移到 {target_state}",
            details={"entity": entity, "from": current_state, "to": target_state},
        )
    db.add(
        AuditEvent(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            actor_kind=actor_kind,
            action=f"{entity}.transition",
            entity_type=entity,
            entity_id=entity_id,
            metadata_={
                "from": current_state,
                "to": target_state,
                "at": datetime.now(UTC).isoformat(),
                **(metadata or {}),
            },
        )
    )
