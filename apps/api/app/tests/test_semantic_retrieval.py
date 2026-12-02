"""ADR-0032: bounded hybrid retrieval, explicit backfill and truthful labels."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.domains.knowledge import retrieval_trace, semantic
from app.domains.knowledge.service import rank_hybrid
from app.main import app as shared_app


class FakeEmbedder:
    """Deterministic controllable vectors; the query is [1, 0]."""

    model = "fake-semantic-v1"

    def __init__(self, vectors: dict[str, list[float]], *, down: bool = False) -> None:
        self.vectors = vectors
        self.down = down
        self.seen: list[str] = []

    def embed(self, texts: list[str]) -> list[semantic.Embedding]:
        if self.down:
            raise RuntimeError("embedding endpoint down")
        self.seen.extend(texts)
        return [
            semantic.Embedding(vector=self.vectors.get(text.splitlines()[0], [0.0, 1.0]), model=self.model)
            for text in texts
        ]


def _item(i: str, title: str, body: str, embedding: list[float] | None = None) -> dict:
    return {
        "id": i,
        "title": title,
        "body": body,
        "scope_type": "workspace",
        "category": "creative",
        "confidence": "low",
        "source_type": "manual",
        "approved_at": None,
        "expires_at": None,
        "embedding": embedding,
    }


def test_stored_vector_breaks_equal_keyword_tie_without_provider_call() -> None:
    rows = [_item("a", "通勤裤", "户外", [0.0, 1.0]), _item("b", "通勤裤", "户外", [1.0, 0.0])]
    query_embedder = FakeEmbedder({"通勤穿搭": [1.0, 0.0]})
    ranked = rank_hybrid(rows, query=None, ranking_query="通勤穿搭", embedder=query_embedder)
    assert [r["id"] for r in ranked] == ["b", "a"]
    assert ranked[0]["_retrieval_mode"] == "hybrid"
    assert "embedding" not in ranked[0]
    assert query_embedder.seen == ["通勤穿搭"]


def test_hybrid_requires_a_persisted_vector() -> None:
    rows = [_item("a", "野餐", "户外"), _item("b", "通勤裤", "直筒")]
    ranked = rank_hybrid(rows, query=None, ranking_query="通勤", embedder=FakeEmbedder({}))
    assert ranked[0]["id"] == "b"
    assert {r["_retrieval_mode"] for r in ranked} == {"lexical"}


def test_explicit_keyword_filter_is_not_expanded_by_semantics() -> None:
    rows = [
        _item("hit", "通勤裤", "直筒", [1.0, 0.0]),
        _item("semantic_only", "周末野餐", "户外", [1.0, 0.0]),
    ]
    ranked = rank_hybrid([rows[0]], query="通勤裤", ranking_query="通勤穿搭", embedder=FakeEmbedder({}))
    assert [r["id"] for r in ranked] == ["hit"]
    assert ranked[0]["_retrieval_mode"] == "hybrid"


def test_lexical_rows_survive_embedder_outage() -> None:
    rows = [_item("a", "通勤裤", "直筒", [1.0, 0.0]), _item("b", "野餐", "户外", [0.0, 1.0])]
    ranked = rank_hybrid(rows, query=None, ranking_query="通勤裤", embedder=FakeEmbedder({}, down=True))
    assert {i["id"] for i in ranked} == {"a", "b"}
    assert ranked[0]["id"] == "a"
    assert ranked[0]["_retrieval_mode"] == "lexical+semantic_unavailable"


def test_disabled_embedder_stays_lexical_not_unavailable() -> None:
    rows = [_item("a", "户外", "x"), _item("b", "通勤裤", "y")]
    ranked = rank_hybrid(rows, query=None, ranking_query="通勤裤", embedder=None)
    assert ranked[0]["id"] == "b"
    summary = retrieval_trace.cite(ranked, "通勤裤")
    assert summary["retrieval"] == "lexical"
    assert summary["mode"] == "literal_title_hits"


def test_bad_endpoint_configuration_is_not_swallowed_as_an_outage(monkeypatch) -> None:
    monkeypatch.setattr(
        semantic,
        "get_embedder",
        lambda: (_ for _ in ()).throw(ValueError("missing EMBEDDING_MODEL")),
    )
    with pytest.raises(ValueError, match="EMBEDDING_MODEL"):
        semantic.rank([_item("a", "x", "y", [1.0, 0.0])], "", "query")


def test_redaction_removes_identifiers_before_embedding() -> None:
    text, hits = semantic.redact("配色用 #1F2937，导出 1080p mp4，1920x1080 SKU 9901")
    assert "1F2937" not in text and "SKU" not in text and "1920x1080" not in text
    assert hits >= 4
    assert semantic.is_active_category("performance")
    assert not semantic.is_active_category("audience")


def test_cosine_rejects_dimension_mismatch() -> None:
    assert semantic.cosine([1.0, 0.0], [1.0]) == 0.0
    assert semantic.cosine([1.0, 0.0], [1.0, 0.0]) == 1.0


def test_hash_embedder_is_deterministic_and_normalized() -> None:
    embedder = semantic.HashEmbedder(16)
    first = embedder.embed(["通勤裤配色"])[0].vector
    second = embedder.embed(["通勤裤配色"])[0].vector
    assert first == second
    assert abs(sum(x * x for x in first) - 1.0) < 1e-5


def _fixture() -> tuple[TestClient, dict, str]:
    client = TestClient(shared_app)
    email = f"semantic{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "语义", "workspace_name": "语义"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return client, {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}, ws


def _knowledge(client: TestClient, h: dict, ws: str, title: str, category: str = "brand") -> dict:
    r = client.post(
        f"/api/v1/workspaces/{ws}/knowledge",
        json={"scope_type": "workspace", "category": category, "title": title, "body": "适用条件：春季"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture()
def hash_embedding(monkeypatch):
    monkeypatch.setenv("EMBEDDING_BACKEND", "hash")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "16")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_embedding_status_does_not_expose_raw_vectors_and_backfill_is_bounded(hash_embedding: None) -> None:
    import os

    os.environ["EMBEDDING_BACKEND"] = "hash"
    get_settings.cache_clear()
    client, h, ws = _fixture()
    approved = _knowledge(client, h, ws, "品牌主色倾向")
    client.post(f"/api/v1/workspaces/{ws}/knowledge/{approved['id']}/status", json={"status": "approved"}, headers=h)
    _knowledge(client, h, ws, "未批准不该被回填")
    _knowledge(client, h, ws, "受众暂不参与向量", category="audience")

    before = client.get(f"/api/v1/workspaces/{ws}/knowledge-embeddings/status", headers=h)
    assert before.status_code == 200, before.text
    assert before.json()["statuses"]["missing"] == 1
    assert before.json()["knowledge_candidates"] == 1

    result = client.post(f"/api/v1/workspaces/{ws}/knowledge-embeddings/backfill", headers=h)
    assert result.status_code == 200, result.text
    assert result.json()["updated"] == 1
    assert result.json()["statuses"]["ready"] == 1
    item = client.get(f"/api/v1/workspaces/{ws}/knowledge/{approved['id']}", headers=h).json()
    assert item["embedding_status"] == "ready"
    assert "embedding" not in item
    # Editing changes the text; a vector from the old body must not survive.
    edited = client.patch(f"/api/v1/workspaces/{ws}/knowledge/{approved['id']}", json={"body": "新的适用条件"}, headers=h)
    assert edited.status_code == 200, edited.text
    assert edited.json()["status"] == "proposed"
    assert edited.json()["embedding_status"] == "missing"


def test_embedding_backfill_fails_closed_when_disabled() -> None:
    client, h, ws = _fixture()
    r = client.post(f"/api/v1/workspaces/{ws}/knowledge-embeddings/backfill", headers=h)
    assert r.status_code == 409, r.text
    assert "EMBEDDING_BACKEND" in r.json()["error"]["message"]
    summary = client.get(f"/api/v1/workspaces/{ws}/knowledge-embeddings/status", headers=h)
    assert summary.status_code == 200
    assert summary.json()["enabled"] is False
    assert summary.json()["statuses"]["unavailable"] == 0


def test_embedding_target_categories_are_deliberately_bounded() -> None:
    # Only these three knowledge categories and four durable memory types may hold
    # vectors; retrieval never grows the approved/scope-filtered candidate set.
    assert semantic.is_active_category("brand")
    assert semantic.is_active_category("production")
    assert semantic.is_active_category("performance")
    assert not semantic.is_active_category("creative")
