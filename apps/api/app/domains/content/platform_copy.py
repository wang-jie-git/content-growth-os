"""Read the latest human-approved platform-format output.

The platform format workflow (``platform_format``) stores its result on the
succeeded ``AgentTask``. It deliberately does not create a script version: a
version would reset content status and mix publishing copy with the script
the human actually approved.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import String, cast, select
from sqlalchemy.orm import Session

from app.domains.ai_runtime.models import AgentTask


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def latest_platform_copy(
    db: Session, workspace_id: uuid.UUID, content_id: uuid.UUID, platform: str | None = None
) -> dict[str, Any] | None:
    """Return the newest succeeded platform copy for this content, if any.

    ``input_json`` is JSONB; the coarse SQL filter keeps the query small, and the
    Python check makes the content match exact. Workspace and status are always
    part of the SQL condition, so another tenant can never supply the artifact.
    """
    wanted = str(content_id)
    rows = db.scalars(
        select(AgentTask)
        .where(
            AgentTask.workspace_id == workspace_id,
            AgentTask.task_type == "platform_format",
            AgentTask.status == "succeeded",
            cast(AgentTask.input_json, String).like(f"%{wanted}%"),
        )
        .order_by(AgentTask.created_at.desc())
        .limit(100)
    )
    for task in rows:
        input_json = task.input_json or {}
        if str(input_json.get("content_id") or "") != wanted:
            continue
        # New tasks carry the explicit target platform. Once an operator switches
        # platform, an old format must not masquerade as copy for the new one.
        target = input_json.get("target_platform")
        if platform and target and target != platform:
            continue
        output = task.output_json or {}
        title = str(output.get("title") or "").strip()
        caption = str(output.get("caption") or output.get("body") or "").strip()
        if not title and not caption:
            continue
        return {
            "task_id": str(task.id),
            "target_platform": str(target) if target else None,
            "title": title,
            "caption": caption,
            "cover_text": str(output.get("cover_text") or "").strip(),
            "hashtags": _string_list(output.get("hashtags")),
            "platform_notes": _string_list(output.get("platform_notes")),
            "guidance_stale": bool(output.get("guidance_stale")),
            "summary": str(output.get("summary") or title).strip(),
        }
    return None
