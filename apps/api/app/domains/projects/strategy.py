"""Strategy contract: agent output schema, deterministic checks, pillar normalisation.

Deterministic checks matter because they catch the failure mode that *looks* fine:
a strategy with five pillars that all say the same thing, or KPI baselines with no
measurement window. The model cannot be trusted to police itself on these.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.ai.schemas.agent_outputs import AgentOutput


class StrategyPillar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(description="英文小写键，如 fit-problems")
    name: str = Field(description="中文支柱名，如 版型踩坑")
    description: str = Field(description="这个支柱长期讲什么、为什么与品牌相关")
    objective: str = Field(description="内容目标：awareness/engagement/leads/sales/education/community/other")
    target_audience: str = Field(description="这个支柱具体对谁说话")
    formats: list[str] = Field(description="适合的内容格式")
    example_angles: list[str] = Field(description="2-4 个示例选题角度，不是完整选题")
    objective_code: str = Field("", description="objective 的归一化代码")


class ContentStrategyDraft(AgentOutput):
    goal: str = Field(description="策略目标，一句话")
    audience: str = Field(description="受众描述，必须来自品牌 DNA 或项目设定")
    positioning_angle: str = Field(description="在这个项目里切入的那个角度")
    message: str = Field(description="贯穿所有内容的核心信息")
    pillars: list[StrategyPillar] = Field(description="3-5 个互不重叠的内容支柱")
    formats: list[str] = Field(description="主力内容格式")
    cadence: str = Field(description="发布节奏，如「每周 3 条短视频 + 1 篇图文」")
    success_metrics: list[str] = Field(description="可观测指标；没有基线就写「需建立基线」")
    risks: list[str] = Field(description="执行风险")
    assumptions: list[str] = Field(default_factory=list)
    research_refs: list[str] = Field(description="引用的资料来源；无外部检索时填空数组")


STRATEGY_SECTIONS = (
    ("goal", "目标"),
    ("audience", "受众"),
    ("positioning_angle", "切入点"),
    ("message", "核心信息"),
    ("pillars", "内容支柱"),
    ("formats", "主力格式"),
    ("cadence", "节奏"),
    ("success_metrics", "成功指标"),
)


def from_ai_draft(draft: ContentStrategyDraft) -> dict[str, Any]:
    data = draft.model_dump()
    return {
        "goal": data.get("goal") or "",
        "audience": data.get("audience") or "",
        "positioning_angle": data.get("positioning_angle") or "",
        "message": data.get("message") or "",
        "pillars": data.get("pillars") or [],
        "formats": data.get("formats") or [],
        "cadence": data.get("cadence") or "",
        "success_metrics": data.get("success_metrics") or [],
        "risks": data.get("risks") or [],
        "assumptions": data.get("assumptions") or [],
        "research_refs": data.get("research_refs") or [],
    }


def normalize(strategy: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in ("goal", "audience", "positioning_angle", "message", "cadence"):
        raw = strategy.get(key)
        out[key] = raw.strip() if isinstance(raw, str) else ""
    for key in ("formats", "success_metrics", "risks", "assumptions", "research_refs"):
        raw = strategy.get(key)
        out[key] = [str(x).strip() for x in raw if str(x).strip()] if isinstance(raw, list) else []
    pillars: list[dict[str, Any]] = []
    raw_pillars = strategy.get("pillars") if isinstance(strategy.get("pillars"), list) else []
    seen: set[str] = set()
    for p in raw_pillars:
        if not isinstance(p, dict):
            continue
        key = str(p.get("key") or "").strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        from app.ai.schemas.base import objective_code as _code

        objective_text = str(p.get("objective") or "").strip()
        pillars.append(
            {
                "key": key[:64],
                "name": str(p.get("name") or "").strip(),
                "description": str(p.get("description") or "").strip(),
                "objective": objective_text or "awareness",
                "objective_code": _code(objective_text) if objective_text else "awareness",
                "target_audience": str(p.get("target_audience") or "").strip(),
                "formats": [str(x) for x in (p.get("formats") or []) if str(x).strip()],
                "example_angles": [str(x) for x in (p.get("example_angles") or []) if str(x).strip()],
            }
        )
    out["pillars"] = pillars
    return out


def checks(strategy: dict[str, Any]) -> dict[str, Any]:
    """Deterministic strategy checks. Blockers prevent approval; warnings do not."""
    blockers: list[str] = []
    warnings: list[str] = []
    pillars = strategy.get("pillars") or []

    if len(pillars) < 3:
        warnings.append(f"内容支柱只有 {len(pillars)} 个，建议 3–5 个以覆盖不同受众入口")
    if len(pillars) > 5:
        warnings.append(f"内容支柱 {len(pillars)} 个偏多，执行时容易摊薄")

    names = [p.get("name", "") for p in pillars if p.get("name")]
    if len({n for n in names}) != len(names):
        blockers.append("存在同名内容支柱")

    # Overlap heuristic: near-identical pillar descriptions (character-set Jaccard).
    overlaps: list[str] = []
    for i in range(len(pillars)):
        for j in range(i + 1, len(pillars)):
            a = str(pillars[i].get("name", "")) + str(pillars[i].get("description", ""))
            b = str(pillars[j].get("name", "")) + str(pillars[j].get("description", ""))
            if a and b:
                sa, sb = set(a), set(b)
                if len(sa & sb) / len(sa | sb) > 0.75:
                    overlaps.append(f"「{pillars[i].get('name')}」与「{pillars[j].get('name')}」描述高度重合")
            shared = set(pillars[i].get("example_angles") or []) & set(pillars[j].get("example_angles") or [])
            if shared:
                overlaps.append(
                    f"「{pillars[i].get('name')}」与「{pillars[j].get('name')}」共用同一选题角度：{next(iter(shared))[:60]}"
                )
    warnings.extend(overlaps)

    if not strategy.get("success_metrics"):
        blockers.append("缺少成功指标：没有指标就无法判断下一轮该改什么")
    if not strategy.get("goal"):
        blockers.append("缺少策略目标")
    if not strategy.get("audience"):
        blockers.append("缺少受众定义")
    if not strategy.get("message"):
        warnings.append("核心信息为空，内容容易各说各话")
    if not strategy.get("positioning_angle"):
        warnings.append("切入点为空")
    if not strategy.get("research_refs"):
        warnings.append("未引用任何外部来源：本次策略基于品牌资料与内部推断，不是联网研究结果")

    return {
        "ok": not blockers,
        "blockers": blockers,
        "warnings": warnings,
        "pillar_count": len(pillars),
    }


RISKY_PHRASES = (
    "包治百病",
    "立刻见效",
    "保证",
    "百分百",
    "绝对",
    "最强",
    "第一品牌",
    "治愈",
    "医疗级",
    "官方认证",
    "国家级",
    "全网最低",
)


def run_checks(strategy: dict[str, Any], brand_dna: dict[str, Any] | None) -> dict[str, Any]:
    """Cross-artifact checks: does this strategy actually belong to this brand?

    These catch the "plausible but wrong" failure mode — a strategy that reads well
    but targets a different audience than the approved Brand DNA, or promises things
    the brand explicitly forbade.
    """
    base = checks(strategy)
    blockers = list(base["blockers"])
    warnings = list(base["warnings"])

    dna = brand_dna or {}
    dna_audience = str(dna.get("audience") or "")
    strategy_audience = str(strategy.get("audience") or "")
    if dna_audience and strategy_audience:
        overlap = len(set(dna_audience) & set(strategy_audience)) / max(len(set(strategy_audience)), 1)
        if overlap < 0.3:
            blockers.append("策略受众与已批准 Brand DNA 的受众不一致，需对齐后再批准")

    constraints = [str(c) for c in (dna.get("constraints") or [])]
    text = " ".join(
        [str(strategy.get(k) or "") for k in ("goal", "message", "positioning_angle")]
        + [str(p.get("description") or "") for p in strategy.get("pillars", [])]
        + [str(a) for p in strategy.get("pillars", []) for a in (p.get("example_angles") or [])]
    )
    for phrase in RISKY_PHRASES:
        if phrase in text:
            blockers.append(f"出现绝对化/违规表述「{phrase}」，与内容合规要求冲突")
    for c in constraints:
        head = c.replace("不", "", 1)[:6]
        if head and head in text and ("不" in c):
            warnings.append(f"策略可能触碰品牌边界「{c}」，请人工确认")

    # Goal/metric alignment: a goal we cannot measure is a goal we cannot review later.
    goal = str(strategy.get("goal") or "")
    metrics = " ".join(str(m) for m in (strategy.get("success_metrics") or []))
    if goal and metrics:
        goal_terms = {t for t in _keywords(goal)}
        metric_terms = {t for t in _keywords(metrics)}
        if goal_terms and not (goal_terms & metric_terms):
            warnings.append(
                f"策略目标与成功指标用词不一致：目标说「{goal[:24]}」，指标却是「{metrics[:32]}」，复盘时会说不清是否达成"
            )

    warnings = list(dict.fromkeys(warnings))  # stable de-duplication
    return {"ok": not blockers, "blockers": blockers, "warnings": warnings, "pillar_count": len(strategy.get("pillars") or [])}


def _keywords(text: str) -> list[str]:
    """Cheap keyword extraction: runs of CJK characters / latin words of length >= 2."""
    import re

    return re.findall(r"[\u4e00-\u9fff]{2,}|[a-zA-Z]{3,}", text)


def diff(old: dict[str, Any] | None, new: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for key, label in STRATEGY_SECTIONS:
        before, after = (old or {}).get(key), new.get(key)
        if before != after:
            out.append({"key": key, "label": label, "before": before, "after": after})
    return out
