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
        # An explicit canned response is an intentional caller override (offline
        # evaluation fixtures); it must win over schema-shaped convenience fixtures.
        if self._canned:
            payload = self._canned
        else:
            fixture = _fixture_for(system, json_schema)
            if fixture is not None:
                return ProviderResult(
                    text=json.dumps(fixture, ensure_ascii=False),
                    parsed=fixture,
                    provider="mock",
                    model=self._default_model,
                    latency_ms=0,
                )
            self.calls.append({"system": system, "user": user, "schema": json_schema})
            payload = _minimal_for_schema(json_schema)
        text = json.dumps(payload, ensure_ascii=False)
        return ProviderResult(text=text, parsed=payload, provider=self.name, model=self._default_model, latency_ms=1)

    def generate_text(self, *, system: str, user: str, **_kw: Any) -> ProviderResult:
        self.calls.append({"system": system, "user": user})
        return ProviderResult(text="mock", parsed=None, provider=self.name, model=self._default_model, latency_ms=1)


def _fixture_for(system: str, json_schema: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Return a realistic fixture when the requested output schema has one.

    Matching on the schema — not on prompt wording — keeps prompt edits from silently
    swapping fixtures and producing output that no longer fits the task type.
    """
    import json
    from pathlib import Path

    properties = set((json_schema or {}).get("properties") or {})
    # Some drafts share the generic base fields and even a field name (``variants``).
    # Order matters: the narrower, newer contract must be matched before the legacy
    # script-variants fixture, otherwise a repurposing task receives a script fixture.
    fixtures = {
        "community_insight.json": {"themes", "sentiment_note", "data_supplied"},
        "publishing_readiness.json": {"blockers", "ready", "manual_publish_required"},
        "audience_insight.json": {"needs", "jobs_to_be_done", "language_patterns"},
        "repurposing.json": {"source_summary", "variants"},
        "content_director_proposal.json": {"proposals", "recommended_next", "conflicts"},
        "topic_generate.json": {"topics", "summary"},
        "script_generate.json": {"title", "hook", "script_sections", "voiceover", "cta"},
        "script_variants.json": {"variants", "summary"},
        "script_review.json": {"scores", "verdict", "blocking_issues"},
        "production_plan.json": {"shot_list", "summary"},
        "growth_review.json": {"facts", "hypotheses", "recommendations", "data_sufficiency"},
    }
    for filename, required in fixtures.items():
        if required <= properties:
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
