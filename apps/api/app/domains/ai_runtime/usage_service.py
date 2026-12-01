"""Workspace-level usage aggregation, grouped by model or Agent.

Only calls that actually ran are counted. Failed tasks without a provider response have
no usage records. Rows with missing token counts stay visible but are excluded from token
sums, and their cost is "unpriced" instead of guessed.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.domains.ai_runtime.models import AgentUsageRecord


@dataclass
class UsageBucket:
    key: str
    calls: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    input_cost_usd: Decimal
    output_cost_usd: Decimal
    cost_usd: Decimal
    unpriced_calls: int
    avg_latency_ms: int | None


def summary(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    since: datetime | None,
    group_by: str,
) -> dict:
    if group_by == "model":
        key_col = AgentUsageRecord.model
    elif group_by == "agent":
        key_col = AgentUsageRecord.agent_key
    else:
        raise ValueError("group_by must be model or agent")

    conditions = [AgentUsageRecord.workspace_id == workspace_id]
    if since is not None:
        conditions.append(AgentUsageRecord.created_at >= since)

    rows = db.execute(
        select(
            key_col,
            func.count(AgentUsageRecord.id),
            func.coalesce(func.sum(AgentUsageRecord.prompt_tokens), 0),
            func.coalesce(func.sum(AgentUsageRecord.completion_tokens), 0),
            func.coalesce(func.sum(AgentUsageRecord.input_cost_usd), 0),
            func.coalesce(func.sum(AgentUsageRecord.output_cost_usd), 0),
            func.sum(
                case(
                    (AgentUsageRecord.input_cost_usd.is_(None), 1),
                    else_=0,
                )
            ),
            func.avg(AgentUsageRecord.latency_ms),
        )
        .where(*conditions)
        .group_by(key_col)
        .order_by(func.count(AgentUsageRecord.id).desc(), key_col)
    ).all()

    buckets: list[UsageBucket] = []
    for key, calls, prompt, completion, input_cost, output_cost, unpriced, latency in rows:
        display = key or "unknown"
        buckets.append(
            UsageBucket(
                key=display,
                calls=int(calls),
                prompt_tokens=int(prompt or 0),
                completion_tokens=int(completion or 0),
                total_tokens=int(prompt or 0) + int(completion or 0),
                input_cost_usd=Decimal(input_cost or 0),
                output_cost_usd=Decimal(output_cost or 0),
                cost_usd=Decimal(input_cost or 0) + Decimal(output_cost or 0),
                unpriced_calls=int(unpriced or 0),
                avg_latency_ms=int(latency) if latency is not None else None,
            )
        )

    total = {
        "calls": sum(b.calls for b in buckets),
        "prompt_tokens": sum(b.prompt_tokens for b in buckets),
        "completion_tokens": sum(b.completion_tokens for b in buckets),
        "total_tokens": sum(b.total_tokens for b in buckets),
        "cost_usd": sum((b.cost_usd for b in buckets), Decimal(0)),
        "unpriced_calls": sum(b.unpriced_calls for b in buckets),
    }
    priced_calls = total["calls"] - total["unpriced_calls"]
    return {
        "group_by": group_by,
        "since": since,
        "buckets": [asdict(b) for b in buckets],
        "total": total,
        "priced_calls": priced_calls,
        # Never silently turn "all unpriced" into "$0.00 spent".
        "cost_complete": total["calls"] > 0 and priced_calls == total["calls"],
    }
