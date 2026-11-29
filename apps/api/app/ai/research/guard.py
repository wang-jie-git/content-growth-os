"""What the research agent is allowed to claim.

The rule is simple and enforced three times (tool gate, prompt, deterministic check):
- with reliable sources  → facts may come from those sources, cited by URL;
- with weak sources      → everything is "初步观察", never a platform truth;
- with no sources        → brainstorming only, and the text must say so.

The deterministic check after generation is what stops a model from "helpfully"
upgrading weak evidence into confident industry truths.
"""

from __future__ import annotations

import re
from typing import Any

CLAIM_MARKERS = (
    "数据显示",
    "报告显示",
    "据统计",
    "官方指出",
    "平台规则",
    "算法偏好",
    "根据研究",
    "业内普遍认为",
    "事实证明",
    "已被验证",
)
URL_RE = re.compile(r"https?://[^\s)\]}，。；\"']+")


def build_queries(brand_dna: dict[str, Any] | None, project: dict[str, Any] | None, objective: str) -> list[str]:
    """Turn brand/project context into 2–3 concrete search queries (not generic ones)."""
    queries: list[str] = []
    dna = brand_dna or {}
    # Callers pass either the bare DNA or a wrapper {"dna": ..., "name": ...}; accept both,
    # because a silently-ignored dict shape degrades search into a useless query.
    if "dna" in dna and isinstance(dna.get("dna"), dict):
        dna = dna["dna"]
    audience = str(dna.get("audience") or "")[:24]
    pains = dna.get("pain_points") or []
    platforms = {
        "shipinhao": "视频号",
        "xiaohongshu": "小红书",
        "douyin": "抖音",
        "wechat_oa": "公众号",
        "bilibili": "B站",
    }
    project = project or {}
    if "project" in project and isinstance(project.get("project"), dict):
        project = project["project"]
    platform = platforms.get(str(project.get("primary_platform") or ""), "")
    if pains:
        queries.append(f"{str(pains[0])[:18]} {platform}".strip())
    if audience:
        queries.append(f"{audience} {platform} 内容".strip())
    keywords = " ".join(ln.strip() for ln in str(objective or "").splitlines() if not ln.strip().startswith("项目目标："))
    if keywords.strip():
        queries.append(keywords.strip()[:40])
    seen: set[str] = set()
    out: list[str] = []
    for q in queries:
        q = " ".join(q.split())
        if q and q not in seen:
            seen.add(q)
            out.append(q)
    if not out:
        # Last resort: the objective with plan preambles removed. A query of "" or a
        # 24-character prefix of "项目目标：…" is worse than useless.
        cleaned = " ".join(
            ln.strip() for ln in str(objective or "").splitlines() if ln.strip() and not ln.strip().startswith("项目目标：")
        ).strip()
        if not cleaned:
            cleaned = " ".join(str(objective or "").split()).strip()
        if cleaned:
            out.append(cleaned[:48])
    return out[:3]


def check_claims(text_items: list[str], sources: list[str], mode: str) -> list[str]:
    """Return violations. Empty list = the text matches the evidence we actually have."""
    problems: list[str] = []
    joined = "\n".join(text_items)
    if mode == "none":
        for marker in CLAIM_MARKERS:
            if marker in joined:
                problems.append(f"没有可用来源却使用「{marker}」，属于无依据断言")
    cited = set(URL_RE.findall(joined))
    unknown = [u for u in cited if sources and u not in sources]
    if unknown:
        problems.append(f"引用了检索结果之外的链接：{unknown[0][:80]}")
    if mode in ("weak", "none"):
        confident = [m for m in CLAIM_MARKERS if m in joined]
        if confident:
            problems.append(f"来源为 {mode}，不应出现「{confident[0]}」这类确定性表述")
    return problems
