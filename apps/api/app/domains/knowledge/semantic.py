"""Bounded hybrid retrieval and explicit embedding maintenance (ADR-0032).

Embeddings live beside approved knowledge/memory rows in PostgreSQL JSONB. There is no
vector index: only the already-authorized, bounded candidate window is reranked in
Python. Retrieval reads persisted vectors and never calls an embedding provider; the
explicit backfill service is the only path that can send redacted text to one.
"""

from __future__ import annotations

import hashlib
import math
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict
from app.domains import audit
from app.domains.ai_runtime.models import AgentMemory
from app.domains.knowledge.models import KnowledgeItem

_ACTIVE_CATEGORIES = ("brand", "production", "performance")
# These are identifiers/technical labels, not semantic concepts. They are removed before
# text leaves the process for an embedding endpoint.
_PROTECTED = re.compile(
    r"\b(?:srgb|rgb|cmyk|pantone|iso|jpeg|jfif|png|webp|mp4|mov|fps|dpi|gpu|cpu|sku|ctr|cpm|roas)\b"
    r"|\b\d{2,5}\s*[x×]\s*\d{2,5}\b"
    r"|\b\d{3,4}p\b"
    r"|#[0-9a-f]{3,8}\b",
    re.IGNORECASE,
)
_BACKFILL_LIMIT = 100
_EMBED_BATCH = 16


@dataclass(frozen=True)
class Embedding:
    vector: list[float]
    model: str


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[Embedding]: ...


class HashEmbedder:
    """Deterministic character bigram encoder; tests/offline only, never semantic truth."""

    model = "hash-ngram-v1"

    def __init__(self, dimensions: int = 128) -> None:
        self.dimensions = dimensions

    def embed(self, texts: list[str]) -> list[Embedding]:
        return [Embedding(vector=self._vector(text), model=self.model) for text in texts]

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        chars = [c for c in text.lower() if not c.isspace()]
        grams = chars if len(chars) < 2 else [chars[i] + chars[i + 1] for i in range(len(chars) - 1)]
        for gram in grams:
            digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dimensions] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        return [round(value / norm, 6) for value in vector] if norm else vector


class OpenAICompatibleEmbedder:
    """Deployment-configured ``/embeddings`` endpoint; no workspace-owned credentials."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def embed(self, texts: list[str]) -> list[Embedding]:
        import httpx

        response = httpx.post(
            f"{self.base_url}/embeddings",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            json={"model": self.model, "input": texts},
            timeout=self.timeout,
        )
        response.raise_for_status()
        rows = sorted(response.json().get("data", []), key=lambda row: int(row.get("index", 0)))
        if len(rows) != len(texts):
            raise ValueError("embedding endpoint returned an unexpected number of vectors")
        return [Embedding(vector=[float(x) for x in row["embedding"]], model=self.model) for row in rows]


def get_embedder() -> Embedder | None:
    """Resolve the configured encoder; invalid endpoint config raises instead of pretending it is off."""
    s = get_settings()
    if s.embedding_backend == "disabled":
        return None
    if s.embedding_backend == "hash":
        return HashEmbedder(s.embedding_dimensions)
    if not s.embedding_base_url or not s.embedding_model:
        raise ValueError("EMBEDDING_BACKEND=openai_compatible 需要 EMBEDDING_BASE_URL 与 EMBEDDING_MODEL")
    if s.app_env == "prod" and not s.embedding_api_key:
        raise ValueError("生产环境的语义检索需要部署级 EMBEDDING_API_KEY")
    return OpenAICompatibleEmbedder(s.embedding_base_url, s.embedding_api_key, s.embedding_model, s.embedding_timeout_seconds)


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def redact(text: str) -> tuple[str, int]:
    """Remove technical identifiers/color codes before they can be sent to an embedder."""
    hits = len(_PROTECTED.findall(text))
    return _PROTECTED.sub("[REDACTED]", text), hits


def is_active_category(category: str) -> bool:
    return category in _ACTIVE_CATEGORIES


def display_text(title: Any, body: Any) -> str:
    """Title/body context used for both persistence and query-side vectors."""
    return f"{title or ''}\n{body or ''}"[:8000]


def validate_embedding_json(value: Any) -> list[float] | None:
    if not isinstance(value, list) or not value or len(value) > 4096:
        return None
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in value):
        return None
    return [float(x) for x in value]


def semantic_scores(items: list[dict[str, Any]], query_vector: list[float]) -> dict[str, float]:
    """Score only stored vectors. Access/approval decisions were made before this call."""
    scores: dict[str, float] = {}
    for item in items:
        vector = validate_embedding_json(item.get("embedding"))
        if vector is not None and len(vector) == len(query_vector):
            scores[str(item["id"])] = cosine(query_vector, vector)
    return scores


def rank(
    items: list[dict[str, Any]],
    query: str,
    ranking_query: str | None = None,
    *,
    embedder: Embedder | None = None,
) -> list[dict[str, Any]]:
    """Lexical ordering with persisted-vector similarity as a tie-break.

    ``lexical`` means no vector participated. ``hybrid`` requires an embedding-capable
    deployment, a non-empty ranking query, and at least one comparable stored vector.
    An outage only affects ordering; every already-authorized row is retained.
    """
    explicit = (query or "").strip()
    # Hash is only a deterministic offline encoder. Its quasi-hash similarity is not
    # credible semantic evidence in Agent prompts, so it never yields ``hybrid``.
    if get_settings().embedding_backend == "hash":
        return _labelled(items, [token for token in (explicit or (ranking_query or "")).lower().split() if token], {}, "lexical")
    semantic_query = query_vector_text(query, ranking_query)
    tokens = [token for token in (explicit or (ranking_query or "")).lower().split() if token]
    scores: dict[str, float] = {}
    if not semantic_query or not any(validate_embedding_json(item.get("embedding")) for item in items):
        # Missing vectors are a coverage state, not an outage: rank lexically.
        return _labelled(items, tokens, {}, "lexical")
    try:
        active = get_embedder() if embedder is None else embedder
        if active is None:
            return _labelled(items, tokens, {}, "lexical")
        query_vector = active.embed([redact(semantic_query)[0]])[0].vector
        scores = semantic_scores(items, query_vector)
    except (OSError, RuntimeError):
        # Retrieval is read-only and must retain authorized lexical candidates on a
        # provider/transport outage. Invalid deployment configuration fails closed.
        return _labelled(items, tokens, {}, "lexical+semantic_unavailable")
    return _labelled(items, tokens, scores, "hybrid" if scores else "lexical")


def invalidate(row: Any) -> None:
    """A changed/archived/reopened row must not keep a vector for its old text."""
    row.embedding = None
    row.embedding_model = None


def query_vector_text(query: str | None, ranking_query: str | None) -> str:
    """Combine a plan's goal with the operator instruction used for semantic ranking."""
    parts = [part.strip() for part in (ranking_query, query) if part and part.strip()]
    return " ".join(dict.fromkeys(parts))


def _labelled(items: list[dict[str, Any]], tokens: list[str], scores: dict[str, float], mode: str) -> list[dict[str, Any]]:
    def lexical_rank(item: dict[str, Any]) -> int:
        haystack = f"{item.get('title', '')}\n{item.get('body', '')}".lower()
        return sum(1 for token in tokens if token in haystack)

    ordered = sorted(
        items,
        key=lambda item: (lexical_rank(item), scores.get(str(item["id"]), -1.0) if scores else -1.0),
        reverse=True,
    )
    # Never copy vectors or provider details into prompt/citation payloads.
    return [{**{k: v for k, v in item.items() if k != "embedding"}, "_retrieval_mode": mode} for item in ordered]


def _status(vector: list[float] | None, stored_model: str | None, *, enabled: bool, category: str) -> str:
    if not is_active_category(category):
        return "not_eligible"
    if not enabled:
        return "unavailable"
    if stored_model is None or validate_embedding_json(vector) is None:
        return "missing"
    settings = get_settings()
    if settings.embedding_backend == "hash" and stored_model == HashEmbedder.model:
        return "ready"
    if settings.embedding_backend == "openai_compatible" and stored_model == settings.embedding_model:
        return "ready"
    return "stale"


def status_for(model: Any, category: str) -> str:
    """Safe API label; the raw vector and provider credentials are never returned."""
    settings = get_settings()
    return _status(
        getattr(model, "embedding", None),
        getattr(model, "embedding_model", None),
        enabled=settings.embedding_backend != "disabled",
        category=category,
    )


def summary(db: Session, workspace_id: uuid.UUID) -> dict[str, Any]:
    """Workspace-scoped maintenance status without invoking an external provider."""
    settings = get_settings()
    enabled = settings.embedding_backend != "disabled"
    now = datetime.now(UTC)
    # Mirrors ``active_knowledge``/``retrieval_rows`` so the control plane cannot imply
    # coverage for proposed, expired, or archived rows.
    knowledge = db.scalars(
        select(KnowledgeItem).where(
            KnowledgeItem.workspace_id == workspace_id,
            KnowledgeItem.status == "approved",
            KnowledgeItem.category.in_(_ACTIVE_CATEGORIES),
            (KnowledgeItem.expires_at.is_(None)) | (KnowledgeItem.expires_at > now),
        )
    )
    memories = db.scalars(
        select(AgentMemory).where(
            AgentMemory.workspace_id == workspace_id,
            AgentMemory.memory_type.in_(("project", "brand", "production", "growth")),
            AgentMemory.approval_status == "approved",
            (AgentMemory.expires_at.is_(None)) | (AgentMemory.expires_at > now),
        )
    )
    rows: list[tuple[str, str, str | None, list[float] | None]] = []
    rows.extend(("knowledge", item.category, item.embedding_model, item.embedding) for item in knowledge)
    rows.extend(("memory", row.memory_type, row.embedding_model, row.embedding) for row in memories)
    counts: dict[str, int] = {key: 0 for key in ("ready", "missing", "stale", "unavailable")}
    for _, category, stored_model, vector in rows:
        counts[_status(vector, stored_model, enabled=enabled, category=category)] += 1
    return {
        "backend": settings.embedding_backend,
        "enabled": enabled,
        "model": settings.embedding_model or (HashEmbedder.model if settings.embedding_backend == "hash" else None),
        "knowledge_candidates": sum(1 for kind, _, _, _ in rows if kind == "knowledge"),
        "memory_candidates": sum(1 for kind, _, _, _ in rows if kind == "memory"),
        "statuses": counts,
        "updated_at": datetime.now(UTC),
    }


def backfill(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None,
    limit: int = _BACKFILL_LIMIT,
) -> dict[str, Any]:
    """Explicit, bounded embedding refresh for eligible approved rows.

    Only approved/unexpired knowledge and durable memories are considered. Text is
    redacted before every provider call, and each row is committed with its vector
    plus the model identity. Editing/approval does not silently call a provider; a
    changed row remains stale/missing until this action is run again.
    """
    embedder = get_embedder()
    if embedder is None:
        raise Conflict("语义检索未启用：请先配置部署级 EMBEDDING_BACKEND")
    now = datetime.now(UTC)
    knowledge = list(
        db.scalars(
            select(KnowledgeItem)
            .where(
                KnowledgeItem.workspace_id == workspace_id,
                KnowledgeItem.status == "approved",
                KnowledgeItem.category.in_(_ACTIVE_CATEGORIES),
                (KnowledgeItem.expires_at.is_(None)) | (KnowledgeItem.expires_at > now),
            )
            .order_by(KnowledgeItem.approved_at.desc().nullslast())
            .limit(max(1, min(int(limit), _BACKFILL_LIMIT)))
        )
    )
    memories = list(
        db.scalars(
            select(AgentMemory)
            .where(
                AgentMemory.workspace_id == workspace_id,
                AgentMemory.memory_type.in_(("project", "brand", "production", "growth")),
                AgentMemory.approval_status == "approved",
                (AgentMemory.expires_at.is_(None)) | (AgentMemory.expires_at > now),
            )
            .order_by(AgentMemory.reviewed_at.desc().nullslast())
            .limit(max(1, min(int(limit), _BACKFILL_LIMIT)))
        )
    )
    rows: list[tuple[Any, str]] = [(r, display_text(r.title, r.body)) for r in knowledge] + [
        (r, display_text(r.title, r.content)) for r in memories
    ]
    ready = 0
    for start in range(0, len(rows), _EMBED_BATCH):
        batch = rows[start : start + _EMBED_BATCH]
        embeddings = embedder.embed([redact(text)[0] for _, text in batch])
        if len(embeddings) != len(batch):
            raise ValueError("embedding provider did not return one vector per row")
        for (row, _), embedding in zip(batch, embeddings, strict=True):
            vector = validate_embedding_json(embedding.vector)
            if vector is None or not math.isfinite(sum(vector)):
                raise ValueError("embedding provider returned an invalid vector")
            row.embedding = vector
            row.embedding_model = embedding.model[:80]
            ready += 1
        # Persist the batch before moving on so a later provider failure is auditable
        # as partially complete rather than silently discarding completed work.
        db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="embedding.backfilled",
        entity_type="workspace",
        entity_id=workspace_id,
        actor_user_id=user_id,
        metadata={"rows": ready, "model": embedder.model[:80]},
    )
    db.commit()
    return {"updated": ready, "model": embedder.model, **summary(db, workspace_id)}
