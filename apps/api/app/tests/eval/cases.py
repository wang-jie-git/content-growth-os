"""AI quality evaluation cases (Phase 9 P9-1).

Every check here exists because the failure was **observed in this codebase**, not
imagined. Each entry records what went wrong and what the guard must do.

The suite runs against whatever provider is configured. With LLM_PROVIDER=mock it
validates the guardrails deterministically (fast, no cost, runs in CI); with a real
provider it additionally exercises model behaviour.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Defect:
    key: str
    title: str
    observed: str  # what actually happened
    guard: str  # where the fix lives
    severity: str


DEFECTS: tuple[Defect, ...] = (
    Defect(
        "beat_labels",
        "脚本 beat 名输出成机器标签",
        "模型把 __beat_0 / __beat_1 当作段落名写进文案，用户看到的是变量名。",
        "app/domains/content/script.py: normalize() 回退到 BEAT_FALLBACK",
        "High",
    ),
    Defect(
        "json_in_string",
        "分镜的 shot 字段塞进整个 JSON 对象",
        '{"shot": {"shot_type": "...", "camera_movement": "..."}} 导致镜头清单错位。',
        "app/domains/production/plan.py: _flatten_shot()",
        "High",
    ),
    Defect(
        "duration_mismatch",
        "方案自报时长与镜头合计不一致",
        "方案写 55 秒，镜头时长合计只有 15 秒。",
        "app/domains/production/plan.py: _align_duration()",
        "Medium",
    ),
    Defect(
        "fabricated_citation",
        "研究员引用了没有检索到的来源",
        "模型编造了未检索到的 URL 作为证据。",
        "app/ai/orchestration/runner.py: _enforce_research_claims / validate_citations",
        "Critical",
    ),
    Defect(
        "fact_no_metric",
        "事实句丢失指标名",
        "输出「7天内累计为15」——数字在、指标没了，无法核对。",
        "app/ai/orchestration/runner.py: _check_growth_review",
        "High",
    ),
    Defect(
        "self_classify",
        "模型自行改写系统分类字段",
        'diagnosis 被标成 insight_type="insufficient_data"，按类型查询失败。',
        "app/ai/schemas/agent_outputs.py: 分类字段移出模型 schema",
        "Critical",
    ),
    Defect(
        "overcount",
        "要求 1 条选题写出 2 条",
        "requested 只被记录、未被强制执行。",
        "app/domains/topics/service.py: persist_batch 按 requested 截断",
        "Critical",
    ),
    Defect(
        "empty_output",
        "提示词里的装饰符号让 provider 返回空内容",
        "prompt 含 ✗/✓ 时 Agnes 返回空 body，报 OUTPUT_NOT_JSON。",
        "app/ai/prompts/templates.py + test_prompts_avoid_glyphs",
        "Critical",
    ),
    Defect(
        "thin_data_claim",
        "数据不足时仍下结论",
        "15 次播放的数据集上不许出现趋势或归因。",
        "app/domains/insights/metrics.py: sufficiency() 注入上下文",
        "High",
    ),
    Defect(
        "brand_inconsistency",
        "产出违反品牌 DNA 禁区",
        "内容里出现品牌 DNA 明确禁止的说法。",
        "app/ai/orchestration/sections.py: brand DNA 注入 + content_auditor",
        "High",
    ),
)


def summary() -> dict[str, Any]:
    by_sev: dict[str, int] = {}
    for d in DEFECTS:
        by_sev[d.severity] = by_sev.get(d.severity, 0) + 1
    return {"total": len(DEFECTS), "by_severity": by_sev, "keys": [d.key for d in DEFECTS]}
