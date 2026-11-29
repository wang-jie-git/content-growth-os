"""One-off maintenance script: pull the newest real outputs from the dev DB into fixtures.

Run from apps/api:  uv run python -m app.ai.providers.fixtures.extract
The fixtures are what the demo adapter replays — they must be genuine pipeline output,
not hand-written, or the demo stops being evidence of anything.
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select

from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask

OUT = Path(__file__).parent
WANTED = {
    "brand_dna_generate": "brand_dna_generate.json",
    "research_brief": "research_brief.json",
    "strategy_generate": "strategy_generate.json",
    "strategy_review": "strategy_review.json",
    "runtime_probe": "runtime_probe.json",
}


def main() -> None:
    db = SessionLocal()
    try:
        for task_type, filename in WANTED.items():
            task = db.scalar(
                select(AgentTask)
                .where(AgentTask.task_type == task_type, AgentTask.status == "succeeded", AgentTask.output_json.isnot(None))
                .order_by(AgentTask.created_at.desc())
            )
            if task is None:
                print(f"skip {task_type}: no succeeded task")
                continue
            (OUT / filename).write_text(json.dumps(task.output_json, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"wrote {filename} from task {task.id} ({task.model_name})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
