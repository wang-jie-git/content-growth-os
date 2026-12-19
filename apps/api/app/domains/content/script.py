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

MAX_SECTION_IMAGES = 6


def _normalize_section_images(value: Any) -> list[dict[str, str]]:
    """Keep only safe image references created from workspace assets."""
    if not isinstance(value, list):
        return []
    images: list[dict[str, str]] = []
    for item in value[:MAX_SECTION_IMAGES]:
        if not isinstance(item, dict):
            continue
        asset_id = str(item.get("asset_id") or "").strip()
        if not asset_id:
            continue
        images.append(
            {
                "asset_id": asset_id,
                "filename": str(item.get("filename") or "").strip(),
                "alt": str(item.get("alt") or "").strip(),
                "caption": str(item.get("caption") or "").strip(),
            }
        )
    return images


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
        normalized = {
            "beat": beat,
            "seconds": int(item.get("seconds") or 0),
            "voiceover": str(item.get("voiceover") or "").strip(),
            "visual": str(item.get("visual") or "").strip(),
            "on_screen_text": str(item.get("on_screen_text") or "").strip(),
        }
        images = _normalize_section_images(item.get("images"))
        if images:
            normalized["images"] = images
        sections.append(normalized)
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


def shape_instruction(script_mode: str) -> str:
    """Human-readable hard requirement attached to generation plans."""
    if script_mode in ("article", "long_post"):
        return "文章按导语、小标题、正文段落、证据位置与行动号召组织；不按固定字数或小节数设硬门槛。"
    if script_mode in ("carousel", "image_text"):
        return "图文按页/卡片组织，至少 5 页，每页有页标题、页正文和排版建议。"
    if script_mode in ("short_video", "live_outline"):
        return "视频按时间分段，设置目标时长，并给出每段口播与画面/演示说明。"
    return "短帖按平台自然结构组织，不要求口播和拍摄信息。"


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


def completeness(payload: dict[str, Any], *, content_type: str = "short_video") -> dict[str, Any]:
    """What still stops this draft from moving forward. Empty blockers = ready.

    Short-form video has a shooting contract: seconds, shots and voiceover must agree.
    Carousels, articles and short posts do not; requiring 目标时长 for them produced a
    fake blocker and could not be cleared without damaging the draft.
    """
    blockers: list[str] = []
    warnings: list[str] = []
    is_timed_video = content_type in ("short_video", "live_outline")

    if not payload.get("title"):
        blockers.append("缺少标题")
    if not payload.get("hook"):
        blockers.append("缺少开场钩子" if is_timed_video else "缺少导语 / 首屏标题")
    sections = payload.get("script_sections") or []
    if len(sections) < 2:
        blockers.append("脚本分段少于 2 段，无法安排镜头" if is_timed_video else "内容分段少于 2 段")
    if is_timed_video and not any(s.get("visual") for s in sections):
        blockers.append("没有任何镜头/画面说明，拍摄时无法执行")
    if not any(s.get("voiceover") for s in sections):
        blockers.append("没有任何口播内容" if is_timed_video else "没有任何正文内容")
    if content_type in ("article", "long_post"):
        body_chars = sum(len(str(s.get("voiceover") or "").strip()) for s in sections)
        if not any(str(s.get("visual") or "").strip() for s in sections):
            warnings.append("未提供证据位置 / 配图 / 资料位置建议，请人工补充后再发布。")
        if not payload.get("cta"):
            warnings.append("未提供行动号召（CTA），请按目标平台决定是否补充。")
        if body_chars < 200:
            warnings.append("文章正文偏短；是否需要扩写由人工判断，不作为硬阻塞。")
    duration = int(payload.get("target_duration_seconds") or 0)
    if is_timed_video:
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
