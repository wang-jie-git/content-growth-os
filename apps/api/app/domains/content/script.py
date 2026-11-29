"""The script contract (blueprint §7.11 content_json).

Eleven fields, exactly as specified. It is structured rather than free text because the
next step (Phase 6 production plan) needs to turn sections into a shot list; a prose blob
cannot become a shoot plan.

Two guardrails live here rather than in the prompt:
- placeholders: facts the model does not have must appear as ⟦待补：…⟧ so an unfilled
  script is visible rather than plausible;
- claims: any sentence asserting a number/rule/ endorsement must be backed by evidence
  the workflow actually retrieved.
"""

from __future__ import annotations

import re
from typing import Any

# Positional fallback for section names (hook → body → CTA).
BEAT_FALLBACK = ("钩子", "展开", "证明", "方法", "行动")

REQUIRED_FIELDS = (
    "title",
    "hook",
    "outline",
    "script_sections",
    "voiceover",
    "on_screen_text",
    "caption",
    "hashtags",
    "cta",
    "notes",
    "target_duration_seconds",
)

PLACEHOLDER_RE = re.compile(r"⟦[^⟧]{1,80}⟧")

CLAIM_MARKERS = ("数据显示", "据统计", "报告显示", "平台规则", "算法偏好", "官方指出", "业内普遍认为", "研究表明")


def normalize(payload: dict[str, Any]) -> dict[str, Any]:
    """Coerce a model draft into the exact 11-field shape, never adding narrative."""
    sections: list[dict[str, Any]] = []
    for item in payload.get("script_sections") or []:
        if not isinstance(item, dict):
            continue
        beat = str(item.get("beat") or "").strip()[:60]
        if not beat or beat.startswith("__"):
            # Observed on Agnes: strict mode ignored the field's description and emitted
            # "__beat_0". A machine placeholder in a field a human reads is worse than
            # an honest empty value, so fall back by position.
            beat = BEAT_FALLBACK[min(len(sections), len(BEAT_FALLBACK) - 1)]
        sections.append(
            {
                "beat": beat,
                "seconds": int(item.get("seconds") or 0),
                "voiceover": str(item.get("voiceover") or "").strip(),
                "visual": str(item.get("visual") or "").strip(),
                "on_screen_text": str(item.get("on_screen_text") or "").strip(),
            }
        )
    try:
        duration = int(payload.get("target_duration_seconds") or 0)
    except (TypeError, ValueError):
        duration = 0
    return {
        "title": str(payload.get("title") or "").strip(),
        "hook": str(payload.get("hook") or "").strip(),
        "outline": [str(x).strip() for x in (payload.get("outline") or []) if str(x).strip()],
        "script_sections": sections,
        "voiceover": str(payload.get("voiceover") or "").strip(),
        "on_screen_text": [str(x).strip() for x in (payload.get("on_screen_text") or []) if str(x).strip()],
        "caption": str(payload.get("caption") or "").strip(),
        "hashtags": [str(x).strip().lstrip("#") for x in (payload.get("hashtags") or []) if str(x).strip()],
        "cta": str(payload.get("cta") or "").strip(),
        "notes": str(payload.get("notes") or "").strip(),
        "target_duration_seconds": duration,
    }


def to_plain_text(payload: dict[str, Any]) -> str:
    """Search/preview text: the parts a human would read aloud."""
    parts = [payload.get("title") or "", payload.get("hook") or ""]
    for section in payload.get("script_sections") or []:
        if section.get("voiceover"):
            parts.append(section["voiceover"])
        if section.get("on_screen_text"):
            parts.append(f"[字幕] {section['on_screen_text']}")
    parts.extend([payload.get("caption") or "", payload.get("cta") or ""])
    return "\n".join(p for p in parts if p).strip()


def completeness(payload: dict[str, Any]) -> dict[str, Any]:
    """What still stops this from being shot-ready. Empty blockers = ready."""
    blockers: list[str] = []
    warnings: list[str] = []

    if not payload.get("title"):
        blockers.append("缺少标题")
    if not payload.get("hook"):
        blockers.append("缺少开场钩子")
    sections = payload.get("script_sections") or []
    if len(sections) < 2:
        blockers.append("脚本分段少于 2 段，无法安排镜头")
    if not any(s.get("visual") for s in sections):
        blockers.append("没有任何镜头/画面说明，拍摄时无法执行")
    if not any(s.get("voiceover") for s in sections):
        blockers.append("没有任何口播内容")
    duration = int(payload.get("target_duration_seconds") or 0)
    if duration <= 0:
        blockers.append("未设定目标时长")
    elif duration > 180:
        warnings.append(f"目标时长 {duration}s 偏长，短视频建议 15–90s")

    section_total = sum(int(s.get("seconds") or 0) for s in sections)
    if duration and section_total and abs(section_total - duration) > max(10, duration * 0.3):
        warnings.append(f"分段时长合计 {section_total}s 与目标 {duration}s 差距较大")

    text = to_plain_text(payload)
    placeholders = PLACEHOLDER_RE.findall(text)
    if placeholders:
        warnings.append(f"仍有 {len(placeholders)} 处待补事实：{'、'.join(placeholders[:3])}")

    return {
        "ready": not blockers,
        "blockers": blockers,
        "warnings": warnings,
        "placeholders": placeholders,
        "section_count": len(sections),
        "duration": duration,
    }


def check_claims(payload: dict[str, Any], allowed_sources: list[str]) -> list[str]:
    """Assertions must rest on evidence the workflow actually has."""
    text = to_plain_text(payload) + "\n" + str(payload.get("notes") or "")
    problems: list[str] = []
    for marker in CLAIM_MARKERS:
        if marker in text and not allowed_sources:
            problems.append(f"脚本使用了「{marker}」这类断言，但本次没有可用来源")
    cited = set(re.findall(r"https?://[^\s)\]}，。；\"']+", text))
    unknown = [u for u in cited if allowed_sources and u not in allowed_sources]
    if unknown:
        problems.append(f"引用了检索结果之外的链接：{unknown[0][:60]}")
    return list(dict.fromkeys(problems))


def diff(old: dict[str, Any] | None, new: dict[str, Any]) -> list[dict[str, Any]]:
    labels = {
        "title": "标题",
        "hook": "钩子",
        "outline": "大纲",
        "script_sections": "分段脚本",
        "voiceover": "口播全文",
        "on_screen_text": "屏幕文字",
        "caption": "发布文案",
        "hashtags": "话题标签",
        "cta": "行动号召",
        "notes": "备注",
        "target_duration_seconds": "目标时长",
    }
    out: list[dict[str, Any]] = []
    for key in REQUIRED_FIELDS:
        before, after = (old or {}).get(key), new.get(key)
        if before != after:
            out.append({"key": key, "label": labels.get(key, key), "before": before, "after": after})
    return out
