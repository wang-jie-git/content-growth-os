"""Demo provider: replay stored artifacts instead of calling a model.

Purpose — make the product reviewable **right now**, on this machine, without spending
model budget or depending on a provider being up:

- every response is deterministic (keyed by agent task type),
- every response is derived from outputs the real pipeline actually produced earlier
  (see ``app/ai/providers/fixtures/``), and
- every response is labelled with a warning so nothing can be mistaken for a live call
  (``task.warnings`` shows it in the UI, ``model_name`` is ``demo-replay``).

This provider must never be enabled in production: ``APP_ENV=prod`` + ``LLM_PROVIDER=demo``
is refused explicitly in ``get_provider``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.ai.providers.base import AIProvider, ProviderResult

FIXTURE_DIR = Path(__file__).parent / "fixtures"

# Which fixture answers which task type. Unknown task types get the generic skeleton.
BY_TASK_TYPE = {
    "brand_dna_generate": "brand_dna_generate.json",
    "research_brief": "research_brief.json",
    "strategy_generate": "strategy_generate.json",
    "strategy_review": "strategy_review.json",
    "runtime_probe": "runtime_probe.json",
    "topic_generate": "topic_generate.json",
    "production_plan": "production_plan.json",
    "growth_review": "growth_review.json",
}


class DemoProvider(AIProvider):
    name = "demo"

    def __init__(self, default_model: str = "demo-replay") -> None:
        self._default_model = default_model

    @property
    def default_model(self) -> str:
        return self._default_model

    def _payload_for(self, system: str, user: str) -> dict[str, Any]:
        key = _task_type_from(system)
        filename = BY_TASK_TYPE.get(key, "generic.json")
        path = FIXTURE_DIR / filename
        if not path.exists():
            return {"summary": "演示模式：缺少该任务的回放样例，未调用模型。", "warnings": ["demo"]}
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload.setdefault("warnings", [])
        payload["warnings"] = ["演示模式（demo-replay）：这是回放的历史样例输出，不是本次实时生成。", *payload["warnings"]]
        return payload

    def generate_structured(self, *, system: str, user: str, json_schema: dict[str, Any], **_kw: Any) -> ProviderResult:
        payload = self._payload_for(system, user)
        return ProviderResult(
            text=json.dumps(payload, ensure_ascii=False),
            parsed=payload,
            provider="demo",
            model=self._default_model,
            latency_ms=0,
            warnings=["演示模式（demo_adapter）：回放历史样例，非实时生成"],
        )

    def generate_text(self, *, system: str, user: str, **_kw: Any) -> ProviderResult:
        payload = self._payload_for(system, user)
        return ProviderResult(
            text=payload.get("summary", ""),
            parsed=None,
            provider="demo",
            model=self._default_model,
            latency_ms=0,
            warnings=["演示模式（demo_adapter）：回放历史样例，非实时生成"],
        )


def _task_type_from(system: str) -> str:
    """The prompt template is versioned per task type; match the heading it contains."""
    for key in BY_TASK_TYPE:
        if key in system or _heading(key) in system:
            return key
    return "unknown"


def _heading(task_type: str) -> str:
    return {
        "brand_dna_generate": "Brand DNA",
        "research_brief": "研究准备",
        "strategy_generate": "内容策略",
        "strategy_review": "质检员",
        "runtime_probe": "运行时自检",
        "topic_generate": "选题池",
        "production_plan": "拍摄方案",
        "growth_review": "增长复盘",
    }.get(task_type, task_type)
