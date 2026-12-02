"""§27.10 retrieval quality gate for deterministic lexical knowledge retrieval.

The golden cases are fixed; they prove only lexical/metadata behaviour against real
PostgreSQL rows. They are not semantic-retrieval or live-model quality evidence.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.domains.knowledge import service as knowledge_service
from app.domains.knowledge.models import KnowledgeItem
from app.main import app as shared_app

pytestmark = pytest.mark.usefixtures("db")

_RETRIEVAL_KEYS = {
    "id",
    "scope_type",
    "category",
    "title",
    "body",
    "confidence",
    "source_type",
    "approved_at",
    "expires_at",
}


class Corpus:
    """One workspace, two brands, one project per brand; gold items are inserted directly."""

    def __init__(self, db) -> None:
        self.db = db
        self.client = TestClient(shared_app)
        email = f"rq{uuid.uuid4().hex[:10]}@example.com"
        registered = self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "correct-horse-1", "display_name": "检索质量", "workspace_name": "检索质量"},
        )
        assert registered.status_code == 201, registered.text
        token = registered.json()["access_token"]
        self.workspace_id = uuid.UUID(
            self.client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0][
                "workspace"
            ]["id"]
        )
        self.headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(self.workspace_id)}
        self.brand = self._brand("远山如")
        self.sibling_brand = self._brand("另一家店")
        self.project = self._project(self.brand, "通勤内容")
        self.sibling_project = self._project(self.sibling_brand, "他家内容")
        self.items: dict[str, uuid.UUID] = {}
        assert db.scalar(select(KnowledgeItem).where(KnowledgeItem.workspace_id == self.workspace_id).limit(1)) is None

    def _brand(self, name: str) -> uuid.UUID:
        response = self.client.post(f"/api/v1/workspaces/{self.workspace_id}/brands", json={"name": name}, headers=self.headers)
        assert response.status_code == 201, response.text
        return uuid.UUID(response.json()["id"])

    def _project(self, brand_id: uuid.UUID, name: str) -> uuid.UUID:
        response = self.client.post(
            f"/api/v1/workspaces/{self.workspace_id}/projects",
            json={"brand_id": str(brand_id), "name": name, "objective": "leads", "primary_platform": "xiaohongshu"},
            headers=self.headers,
        )
        assert response.status_code == 201, response.text
        return uuid.UUID(response.json()["id"])

    def add(
        self,
        key: str,
        *,
        title: str,
        body: str,
        category: str = "creative",
        scope: str = "workspace",
        status: str = "approved",
        expires_in_days: int | None = None,
    ) -> uuid.UUID:
        scope_id = None
        if scope == "brand":
            scope_id = self.sibling_brand if key.startswith("sibling_") else self.brand
        elif scope == "project":
            scope_id = self.sibling_project if key.startswith("sibling_") else self.project
        # Deliberately distinct timestamps make tie-breaking and recency assertions unambiguous.
        if expires_in_days is None:
            expires_at = None
        else:
            expires_at = datetime.now(UTC) + timedelta(days=expires_in_days)
        item = knowledge_service.create_item(
            self.db,
            workspace_id=self.workspace_id,
            user_id=None,
            scope_type=scope,
            scope_id=scope_id,
            category=category,
            title=title,
            body=body,
            source_type="manual",
            source_ids=[],
            confidence="medium",
            expires_at=expires_at,
            status=status,
        )
        self.items[key] = item.id
        return item.id

    def active(self, *, query: str | None = None, ranking_query: str | None = None, limit: int = 40) -> list[str]:
        return [
            row["title"]
            for row in knowledge_service.active_knowledge(
                self.db,
                self.workspace_id,
                brand_id=self.brand,
                project_id=self.project,
                query=query,
                ranking_query=ranking_query,
                limit=limit,
            )
        ]


@pytest.fixture()
def corpus(db) -> Corpus:
    c = Corpus(db)
    c.add(
        "brand_rule",
        title="远山如 配色 规则",
        body="低饱和 莫兰迪色",
        category="brand",
        scope="brand",
    )
    c.add(
        "project_decision",
        title="秋季通勤 选题决定",
        body="配色 以灰蓝为主",
        category="creative",
        scope="project",
    )
    c.add("shared_production", title="拍摄 清单", body="双机位 补光", category="production")
    c.add("growth_learning", title="封面 对比图 测试", body="点击率 提升 8%", category="performance")
    c.add("split_fields", title="通勤裤 选色", body="低饱和 配色 参考")
    c.add("title_only", title="通勤裤 版型", body="直筒剪裁")
    c.add("other_topic", title="周末 野餐", body="户外 场景")
    c.add("proposed", title="通勤裤 未批准 配色", body="不能进入上下文", status="proposed")
    c.add("rejected", title="通勤裤 驳回 配色", body="不能进入上下文", status="rejected")
    c.add("archived", title="通勤裤 归档 配色", body="不能进入上下文", status="archived")
    c.add("expired", title="通勤裤 过期 配色", body="不能进入上下文", expires_in_days=-1)
    c.add("future_expiry", title="通勤裤 有效 配色", body="可以进入上下文", expires_in_days=5)
    c.add("sibling_brand_rule", title="通勤裤 他家 配色", body="越权数据", scope="brand")
    c.add("sibling_project_decision", title="通勤裤 他家 项目", body="越权数据", scope="project")
    c.db.commit()
    return c


def test_golden_and_query_requires_every_token_across_title_or_body(corpus: Corpus) -> None:
    titles = corpus.active(query="通勤裤 配色")

    assert {title: titles.count(title) for title in titles} == {"通勤裤 有效 配色": 1, "通勤裤 选色": 1}
    assert "通勤裤 版型" not in titles, "a single token must not satisfy a two-token query"
    assert "周末 野餐" not in titles
    assert [i for i in corpus.active(query="通勤裤 选色") if i == "通勤裤 选色"] == ["通勤裤 选色"]


def test_title_hits_rank_before_body_only_hits(corpus: Corpus) -> None:
    corpus.add("body_only_growth", title="版型 复盘", body="hook 先设悬念", category="performance")
    corpus.add("title_growth", title="hook retest", body="second", category="performance")
    corpus.db.commit()

    titles = corpus.active(query="hook")
    assert titles == ["hook retest", "版型 复盘"]


def test_scope_and_approval_window_exclude_every_unusable_row(corpus: Corpus) -> None:
    titles = corpus.active()

    assert set(titles) == {
        "远山如 配色 规则",
        "秋季通勤 选题决定",
        "拍摄 清单",
        "封面 对比图 测试",
        "通勤裤 选色",
        "通勤裤 版型",
        "周末 野餐",
        "通勤裤 有效 配色",
    }
    for excluded in ("未批准", "驳回", "归档", "过期", "他家"):
        assert not any(excluded in title for title in titles), excluded


def test_cross_brand_isolation_when_only_project_is_given(corpus: Corpus) -> None:
    # Resolve the brand from the project inside the service; no caller-supplied brand id.
    titles = [
        row["title"]
        for row in knowledge_service.active_knowledge(
            corpus.db,
            corpus.workspace_id,
            brand_id=None,
            project_id=corpus.project,
            query="配色",
        )
    ]

    assert "远山如 配色 规则" in titles
    assert "通勤裤 他家 配色" not in titles
    assert "通勤裤 他家 项目" not in titles


def test_ranking_query_never_filters_and_is_bounded(corpus: Corpus) -> None:
    ranked = corpus.active(ranking_query="通勤裤 配色")
    assert set(corpus.active()) == set(ranked), "ranking-only query must not remove approved knowledge"
    assert ranked[0].startswith("通勤裤 配色") or "配色" in ranked[0]
    assert len(corpus.active(limit=1000)) <= 100, "caller limit is clamped"
    assert len(corpus.active(limit=0)) >= 1


def test_zero_valid_hits_stays_empty_and_reports_full_contract(corpus: Corpus) -> None:
    # Semantic vectors are an internal candidate field and must not leak into lexical API output.
    assert corpus.active(query="完全不存在的词") == []
    row = next(r for r in knowledge_service.active_knowledge(
        corpus.db, corpus.workspace_id, brand_id=corpus.brand, project_id=corpus.project, query="拍摄 清单"
    ))
    ranked = knowledge_service.rank_hybrid([row], query="拍摄 清单", ranking_query=None)
    assert set(_RETRIEVAL_KEYS) <= set(ranked[0])
    assert row["scope_type"] == "workspace"
    assert row["source_type"] == "manual"


@pytest.mark.parametrize(
    "query",
    [
        "x" * 201,
        " ".join(["a"] * 9),
        "y" * 81,
    ],
)
def test_over_limit_queries_fail_closed(corpus: Corpus, query: str) -> None:
    corpus.add("overlong", title="通勤裤 配色", body="x")
    corpus.db.commit()
    assert "通勤裤 配色" in corpus.active()
    assert corpus.active(query=query) == []
    assert knowledge_service.knowledge_query_tokens(query) == []


def test_literal_wildcards_never_become_like_operators(corpus: Corpus) -> None:
    assert corpus.active(query="100%") == []
    assert corpus.active(query="通勤_裤") == []
    assert corpus.active(query="配色") != [], "exact literal query remains usable"
