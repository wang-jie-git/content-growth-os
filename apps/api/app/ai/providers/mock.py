"""Deterministic mock adapter for tests only. Never selected in production paths."""

from __future__ import annotations

import json
from typing import Any

from app.ai.providers.base import AIProvider, ProviderResult


class MockProvider(AIProvider):
    name = "mock"

    def __init__(self, canned: dict[str, Any] | None = None, default_model: str = "mock-model"):
        self._canned = canned or {}
        self._default_model = default_model
        self.calls: list[dict[str, Any]] = []

    @property
    def default_model(self) -> str:
        return self._default_model

    def generate_structured(self, *, system: str, user: str, json_schema: dict[str, Any], **_kw: Any) -> ProviderResult:
        fixture = _fixture_for(system)
        if fixture is not None:
            return ProviderResult(
                text=json.dumps(fixture, ensure_ascii=False),
                parsed=fixture,
                provider="mock",
                model=self._default_model,
                latency_ms=0,
            )
        self.calls.append({"system": system, "user": user, "schema": json_schema})
        payload = self._canned or _minimal_for_schema(json_schema)
        text = json.dumps(payload, ensure_ascii=False)
        return ProviderResult(text=text, parsed=payload, provider=self.name, model=self._default_model, latency_ms=1)

    def generate_text(self, *, system: str, user: str, **_kw: Any) -> ProviderResult:
        self.calls.append({"system": system, "user": user})
        return ProviderResult(text="mock", parsed=None, provider=self.name, model=self._default_model, latency_ms=1)


def _fixture_for(system: str) -> dict[str, Any] | None:
    """A few task types have a realistic fixture so tests assert on real shapes."""
    import json
    from pathlib import Path

    mapping = {
        "选题池": "topic_generate.json",
        "topic_generate": "topic_generate.json",
        "可直接开拍的短视频": "script_generate.json",
        "script_generate": "script_generate.json",
        "production_plan": "production_plan.json",
        "growth_review": "growth_review.json",
        "增长复盘": "growth_review.json",
        "把一份已经定稿的脚本翻译成拍摄方案": "production_plan.json",
    }
    for marker, filename in mapping.items():
        if marker in (system or ""):
            path = Path(__file__).parent / "fixtures" / filename
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))
    return None


def _type_of(spec: dict[str, Any]) -> str | None:
    t = spec.get("type")
    if isinstance(t, list):
        non_null = [x for x in t if x != "null"]
        return non_null[0] if non_null else None
    if t is None and "anyOf" in spec:
        non_null = [o.get("type") for o in spec["anyOf"] if o.get("type") != "null"]
        return non_null[0] if non_null else None
    return t


def _minimal_for_schema(schema: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, spec in (schema.get("properties") or {}).items():
        t = _type_of(spec)
        if "enum" in spec:
            out[key] = spec["enum"][0]
        elif t == "array":
            out[key] = []
        elif t == "object":
            out[key] = {}
        elif t == "integer" or t == "number":
            out[key] = 0
        elif t == "boolean":
            out[key] = False
        else:
            out[key] = ""
    return out
