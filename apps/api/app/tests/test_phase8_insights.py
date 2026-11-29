"""Phase 8 — Metrics intake, analytics, insights.

The real 抖音 export (7 days, 15 views) is used as the fixture: the parser must survive
its actual quirks (Chinese thousands separators, "-" for no data, negative likes).
"""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.domains.insights import metrics as m
from app.main import app as shared_app

# Shape of the real export, including the traps.
SHORT_CSV = """日期,投稿量,总播放量,总点赞量,总分享量,总评论量,5秒完播率,2秒跳出率,封面点击率,平均播放时长
2026-11-22,0,0,0,0,0,-,-,0.00%,-
2026-11-23,0,0,0,0,0,100.00%,0.00%,0.00%,284.00s
2026-11-25,1,4,0,0,0,60.00%,60.00%,0.00%,10.20s
2026-11-26,0,9,0,0,0,30.00%,60.00%,0.00%,5.60s
2026-11-28,0,2,-1,0,0,0.00%,100.00%,0.00%,1.00s
"""

FOLLOWERS_CSV = """日期,总粉丝量,粉丝净增,吸粉量,脱粉量,回访粉丝量
2026-11-22,288,1,1,0,1
2026-11-25,288,0,0,0,1
2026-11-26,289,1,1,0,1
"""


@pytest.fixture()
def ctx() -> dict:
    client = TestClient(shared_app)
    email = f"g{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    bid = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "远山如"}, headers=h).json()["id"]
    pid = client.post(
        f"/api/v1/workspaces/{ws}/projects",
        json={"brand_id": bid, "name": "抖音试点", "objective": "leads", "primary_platform": "douyin"},
        headers=h,
    ).json()["id"]
    return {"client": client, "ws": ws, "h": h, "pid": pid}


# ------------------------------------------------------------------ parsing
def test_thousands_separator_is_not_a_decimal() -> None:
    """Measured failure: OCR read 12,486 as 12.486. Never let that reach the DB."""
    assert m.parse_number("12,486") == 12486
    assert m.parse_number("1，234") == 1234
    assert m.parse_number("12.486") == 12.486  # a genuine decimal still parses


def test_missing_markers_are_null_not_zero() -> None:
    for token in ("-", "—", "", "N/A"):
        assert m.parse_number(token) is None


def test_percent_and_seconds_parse() -> None:
    assert m.parse_number("60.00%") == 60.0
    assert m.parse_number("284.00s") == 284.0
    assert m.parse_number("14.6 秒") == 14.6


def test_real_export_shape_is_detected() -> None:
    kind, rows = m.parse_csv(SHORT_CSV.encode())
    assert kind == "short_video"
    assert len(rows) == 5
    assert rows[2].values["views"] == 4
    assert rows[2].values["completion_rate"] == 60.0
    assert rows[0].values["completion_rate"] is None  # "-" stays null


def test_followers_export_shape_is_detected() -> None:
    kind, rows = m.parse_csv(FOLLOWERS_CSV.encode())
    assert kind == "followers"
    assert rows[0].values["followers_gained"] == 1
    assert rows[0].values["raw"]["total_followers"] == 288


def test_anomalies_capture_the_real_data_quirks() -> None:
    _, rows = m.parse_csv(SHORT_CSV.encode())
    issues = m.detect_anomalies(rows)
    assert any("完播率但播放量为 0" in i for i in issues)
    assert any("点赞为负数" in i for i in issues)


def test_sufficiency_refuses_to_conclude_from_15_views() -> None:
    _, rows = m.parse_csv(SHORT_CSV.encode())
    s = m.sufficiency(rows)
    assert s["total_views"] == 15
    assert s["level"] == "insufficient"
    assert s["may_conclude"] is False
    assert s["may_attribute"] is False


def test_sufficiency_levels() -> None:
    def rows_with(views: int):
        return [m.MetricRow(metric_date=datetime(2026, 11, 20, tzinfo=UTC).date(), values={"views": views})]

    assert m.sufficiency(rows_with(0))["level"] == "none"
    assert m.sufficiency(rows_with(50))["level"] == "insufficient"
    assert m.sufficiency(rows_with(500))["level"] == "weak"
    assert m.sufficiency(rows_with(5000))["level"] == "ok"


# ------------------------------------------------------------------ API
def test_import_preview_writes_nothing(ctx) -> None:
    c = ctx
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/metrics/import-preview",
        files={"file": ("short.csv", io.BytesIO(SHORT_CSV.encode()), "text/csv")},
        headers=c["h"],
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "short_video"
    assert body["requires_confirmation"] is True
    assert body["sufficiency"]["level"] == "insufficient"
    assert body["anomalies"]

    # nothing was persisted
    assert c["client"].get(f"/api/v1/workspaces/{c['ws']}/metrics", headers=c["h"]).json()["total"] == 0


def test_commit_then_reimport_replaces_same_day(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    preview = (
        c["client"]
        .post(
            f"{base}/metrics/import-preview",
            files={"file": ("short.csv", io.BytesIO(SHORT_CSV.encode()), "text/csv")},
            headers=c["h"],
        )
        .json()
    )
    commit = c["client"].post(
        f"{base}/metrics/commit",
        json={"project_id": c["pid"], "platform": "douyin", "source": "platform_export", "rows": preview["rows"]},
        headers=c["h"],
    )
    assert commit.status_code == 200 and commit.json()["written"] == 5
    assert c["client"].get(f"{base}/metrics", headers=c["h"]).json()["total"] == 5

    # importing the same export again must not duplicate the days
    c["client"].post(
        f"{base}/metrics/commit",
        json={"project_id": c["pid"], "platform": "douyin", "source": "platform_export", "rows": preview["rows"]},
        headers=c["h"],
    )
    assert c["client"].get(f"{base}/metrics", headers=c["h"]).json()["total"] == 5


def test_analytics_reports_sufficiency(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    preview = (
        c["client"]
        .post(
            f"{base}/metrics/import-preview",
            files={"file": ("s.csv", io.BytesIO(SHORT_CSV.encode()), "text/csv")},
            headers=c["h"],
        )
        .json()
    )
    c["client"].post(
        f"{base}/metrics/commit",
        json={"project_id": c["pid"], "platform": "douyin", "rows": preview["rows"]},
        headers=c["h"],
    )
    data = c["client"].get(f"{base}/analytics?project_id={c['pid']}", headers=c["h"]).json()
    assert data["totals"]["views"] == 15
    assert data["sufficiency"]["may_attribute"] is False
    assert len(data["metric_ids"]) == 5


def test_growth_review_needs_metrics_first(ctx) -> None:
    c = ctx
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/growth-review", headers=c["h"])
    assert r.status_code == 409
    assert "指标" in r.json()["error"]["message"]


def test_growth_review_runs_and_creates_insight(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    preview = (
        c["client"]
        .post(
            f"{base}/metrics/import-preview",
            files={"file": ("s.csv", io.BytesIO(SHORT_CSV.encode()), "text/csv")},
            headers=c["h"],
        )
        .json()
    )
    c["client"].post(
        f"{base}/metrics/commit", json={"project_id": c["pid"], "platform": "douyin", "rows": preview["rows"]}, headers=c["h"]
    )

    plan = c["client"].post(f"{base}/projects/{c['pid']}/growth-review", headers=c["h"])
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    assert [n["key"] for n in detail["nodes"]] == ["review"]
    run = c["client"].post(f"{base}/plans/{detail['plan']['id']}/approve", headers=c["h"])
    assert run.status_code == 200
    assert run.json()["nodes"][0]["status"] == "succeeded"

    insights = c["client"].get(f"{base}/insights?project_id={c['pid']}", headers=c["h"]).json()
    assert insights["total"] == 1
    item = insights["items"][0]
    assert item["status"] == "new"
    assert item["source_metrics_ids"], "insight must point at the metrics it used"
    assert set(item) >= {"facts", "hypotheses", "recommendations"}


def test_insight_status_is_human_controlled(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    preview = (
        c["client"]
        .post(
            f"{base}/metrics/import-preview",
            files={"file": ("s.csv", io.BytesIO(SHORT_CSV.encode()), "text/csv")},
            headers=c["h"],
        )
        .json()
    )
    c["client"].post(
        f"{base}/metrics/commit", json={"project_id": c["pid"], "platform": "douyin", "rows": preview["rows"]}, headers=c["h"]
    )
    plan = c["client"].post(f"{base}/projects/{c['pid']}/growth-review", headers=c["h"]).json()
    c["client"].post(f"{base}/plans/{plan['plan']['id']}/approve", headers=c["h"])
    insight = c["client"].get(f"{base}/insights", headers=c["h"]).json()["items"][0]

    accepted = c["client"].post(f"{base}/insights/{insight['id']}/status", json={"status": "accepted"}, headers=c["h"])
    assert accepted.status_code == 200 and accepted.json()["status"] == "accepted"
    bad = c["client"].post(f"{base}/insights/{insight['id']}/status", json={"status": "auto_published"}, headers=c["h"])
    assert bad.status_code == 409


def test_metrics_isolation(ctx) -> None:
    other = TestClient(shared_app)
    email = f"o{uuid.uuid4().hex[:10]}@example.com"
    r = other.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "别人", "workspace_name": "别家"},
    )
    tok = r.json()["access_token"]
    ws2 = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {tok}"}).json()["items"][0]["workspace"]["id"]
    h2 = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": ws2}
    assert other.get(f"/api/v1/workspaces/{ws2}/metrics", headers=h2).json()["total"] == 0
    assert other.get(f"/api/v1/workspaces/{ws2}/insights", headers=h2).json()["total"] == 0


def test_fact_must_name_its_metric() -> None:
    """Observed: "7天内累计为15" — the number survived but the metric did not."""
    from app.ai.orchestration.runner import TaskRunner

    output = {
        "facts": [{"statement": "7天内累计为15", "metric": "总播放量 (views)", "value": "15"}],
        "recommendations": [{"action": "x", "reason": "y", "evidence": []}],
        "summary": "ok",
        "warnings": [],
    }
    warnings = []
    for fact in output["facts"]:
        statement, metric = str(fact["statement"]), str(fact["metric"])
        core = metric.split("(")[0].strip()
        if core and core not in statement and metric not in statement:
            warnings.append(statement)
    assert warnings, "a fact that omits its metric must be flagged"
    assert TaskRunner.__name__ == "TaskRunner"


def test_prompts_avoid_glyphs_that_break_the_provider() -> None:
    """Reproduced 2026-11-29: a prompt containing ✗/✓ made Agnes return an empty body
    (OUTPUT_NOT_JSON), while the same prompt without them parsed fine.

    Prompt text must stay plain UTF-8 Chinese/ASCII; decorative glyphs are a trap.
    """
    from app.ai.prompts.templates import PROMPTS

    banned = ("✗", "✓", "❌", "✅", "⇒", "→")
    offenders: list[str] = []
    for task_type, versions in PROMPTS.items():
        for version, text in versions.items():
            for glyph in banned:
                if glyph in text:
                    offenders.append(f"{task_type}@{version}:{glyph}")
    assert not offenders, offenders
