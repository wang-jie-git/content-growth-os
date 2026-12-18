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
    """Turn brand/project context into short, *searchable* keyword queries.

    Measured with Tavily (2026-11-29): long queries that stitch several clauses
    together — "试了十件没一件合适 视频号" — score 0.07–0.32 across the board, i.e. the
    provider itself says "nothing relevant". Short noun-phrase queries score 0.5+.
    A colloquial pain point is a great line of copy and a terrible search string, so it
    is used only when it is short enough to behave like a topic phrase.
    """
    queries: list[str] = []
    dna = brand_dna or {}
    # Callers pass either the bare DNA or a wrapper {"dna": ..., "name": ...}; accept both.
    if "dna" in dna and isinstance(dna.get("dna"), dict):
        dna = dna["dna"]

    project = project or {}
    if "project" in project and isinstance(project.get("project"), dict):
        project = project["project"]

    # Two forms: the Chinese name for display, the latin name for queries. Matching
    # engine-friendly latin keywords gives far better recall than Chinese labels.
    platforms = {
        "shipinhao": ("视频号", "wechat channels"),
        "xiaohongshu": ("小红书", "xiaohongshu"),
        "douyin": ("抖音", "douyin"),
        "wechat_oa": ("公众号", "wechat official account"),
        "bilibili": ("B站", "bilibili"),
        "tiktok": ("TikTok", "tiktok"),
        "facebook": ("Facebook", "facebook"),
        "youtube": ("YouTube", "youtube"),
        "instagram": ("Instagram", "instagram"),
        "reddit": ("Reddit", "reddit"),
        "linkedin": ("LinkedIn", "linkedin"),
        "website": ("独立站", "official website"),
    }
    platform_code = str(project.get("primary_platform") or "")
    platform_cn, platform_kw = platforms.get(platform_code, ("", ""))
    # Measured: Chinese platform names outscore latin ones (0.51 vs 0.30 for the same
    # topic), so we keep the Chinese label and add a domain word for context instead.
    # Overseas markets need engine-native platform keywords; the Chinese-only query
    # template would otherwise hide the platform from search engines.
    if str(project.get("market") or "") not in ("", "domestic") and platform_kw:
        platform = platform_kw
    else:
        platform = platform_cn

    # Query template validated against Tavily (2026-11-29). More specific -> better:
    #   "通勤套装 wechat channels"      0.30  (translated platform, narrow topic)
    #   "服装零售 通勤套装 视频号"        0.48  (Chinese platform + domain word)
    #   "视频号 服装 内容运营"            0.77  (platform first + industry + operations)
    # The last shape surfaces real industry analysis (36氪/腾讯营销学堂/人人都是产品经理),
    # so it leads and the specific/topic queries follow as supporting context.
    domain = _domain_word(dna)
    if platform:
        parts = [platform, domain or _topic_phrase(dna), "内容运营"]
        queries.append(" ".join(p for p in parts if p))

    if domain and str(project.get("objective") or "") in ("sales", "leads"):
        queries.append(f"{domain} 私域 转化")

    topic = _topic_phrase(dna)
    if topic:
        head = f"{domain} {topic}" if domain and domain not in topic else topic
        queries.append(f"{head} {platform}".strip())

    audience = _audience_phrase(dna.get("audience"))
    if audience:
        queries.append(f"{audience} {platform} 内容".strip() if platform else audience)

    keywords = _strip_preamble(objective)
    if keywords:
        queries.append(keywords[:40])

    seen: set[str] = set()
    out: list[str] = []
    for q in queries:
        q = " ".join(q.split())
        # Too short to search, or too long to stay a topic phrase.
        if len(q) < 4 or len(q) > 40 or q in seen:
            continue
        seen.add(q)
        out.append(q)
    if not out:
        # Last resort must still be searchable: keep the broadest useful keyword phrase
        # (topic keyword + platform) instead of echoing a full sentence.
        fallback_parts = [p for p in (platform, _audience_phrase(dna.get("audience"))) if p]
        if fallback_parts:
            out.append(" ".join(fallback_parts)[:36])
        else:
            tail = _strip_preamble(objective) or " ".join(str(objective or "").split())
            if tail:
                out.append(tail[:32])
    return out[:3]


def _domain_word(dna: dict[str, Any]) -> str:
    identity = dna.get("identity") or {}
    industry = str(identity.get("行业") or identity.get("industry") or "").strip()
    if not industry or len(industry) > 10:
        return ""
    # "服装零售" -> "服装"; short generic categories travel better in queries.
    for suffix in ("零售", "行业", "批发", "门店"):
        if industry.endswith(suffix) and len(industry) > 4:
            return industry[: -len(suffix)]
    return industry


def _topic_phrase(dna: dict[str, Any]) -> str:
    """Prefer a short product/keyword phrase over a colloquial complaint."""
    services = [str(x) for x in (dna.get("products_services") or []) if x]
    identity = dna.get("identity") or {}
    industry = str(identity.get("行业") or identity.get("industry") or "")
    parts: list[str] = []
    if industry and len(industry) <= 10:
        parts.append(industry)
    if services and len(services[0]) <= 12:
        parts.append(services[0])
    if parts:
        return " ".join(parts[:2])
    # Fall back to a pain point only when it reads like a topic, not a sentence.
    for pain in dna.get("pain_points") or []:
        text = str(pain).strip()
        if 4 <= len(text) <= 14:
            return text
    return ""


def _audience_phrase(audience: Any) -> str:
    """Reduce an audience sentence to searchable keywords ("职场女性 梨形身材").

    Measured with Tavily: long demographic phrases with ranges and numbers score 0.0–0.2,
    while two or three keywords score 0.5+. Search engines match keywords, not personas.
    """
    text = str(audience or "").strip()
    if not text:
        return ""
    for sep in ("，", ",", "；", ";", "。"):
        if sep in text:
            text = text.split(sep)[0]
            break
    # Drop numbers and the units that hang off them ("38–50 岁", "158–168") so the
    # keyword extractor does not start inside a numeric token.
    text = re.sub(r"\d+\s*[–\-~至]?\s*\d*\s*岁?", " ", text)
    picked: list[str] = []
    for match in re.finditer(r"[\u4e00-\u9fff]{2,10}", text):
        token = match.group()
        # A 2–4 char tail/head of a long run is the actual topic word.
        if len(token) > 4:
            for suffix in ("职场女性", "女性", "男性", "大学生", "宝妈", "人群"):
                if token.endswith(suffix):
                    token = suffix
                    break
            else:
                token = token[:4]
        if "女性" in token or "男性" in token or len(token) >= 2:
            if token not in picked:
                picked.append(token)
        if len(picked) >= 3:
            break
    return " ".join(picked)[:16]


def _strip_preamble(objective: str) -> str:
    return " ".join(
        ln.strip() for ln in str(objective or "").splitlines() if ln.strip() and not ln.strip().startswith("项目目标：")
    ).strip()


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
