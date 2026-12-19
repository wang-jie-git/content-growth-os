"""plan_json contract (blueprint §7.12).

Field names come from the blueprint; ``shot_list`` items use the six fields named in
blueprint §6 (Production Director): shot / duration / dialogue / visual / framing / b_roll.
Nothing else is invented here.

The deterministic guards are the point of this module:
- a shot list that does not roughly add up to the script duration is flagged;
- props and locations are *suggestions for the operator to veto*, so anything that
  contradicts the brand constraints (e.g. 不出镜) is surfaced, not silently obeyed.
"""

from __future__ import annotations

from typing import Any

PLAN_FIELDS = (
    "shoot_mode",
    "estimated_duration",
    "locations",
    "props",
    "shot_list",
    "b_roll",
    "edit_notes",
    "subtitle_notes",
    "cover_idea",
)

SHOT_FIELDS = ("shot", "duration", "dialogue", "visual", "framing", "b_roll")

# Blueprint §6 names exactly these shot fields. A model that invents extra keys
# (shot_type / camera_movement / subject / note) is folded back in, never passed through.
SHOT_KEY_ALIASES = {
    "shot_type": "framing",
    "camera_movement": "framing",
    "subject": "shot",
    "note": "visual",
    "location": "visual",
    "dialogue": "dialogue",
    "voiceover": "dialogue",
}


def _flatten_shot(value: Any) -> str:
    """A JSON-encoded object arrived in a string field; keep only what the field means."""
    import json

    text = str(value or "").strip()
    if not text.startswith("{"):
        return text
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return text
    if not isinstance(parsed, dict):
        return text
    parts = [str(v).strip() for k, v in parsed.items() if k in ("subject", "shot", "camera_movement") and str(v).strip()]
    return " · ".join(dict.fromkeys(parts)) or text


def _align_duration(plan: dict[str, Any], script_duration: int) -> list[str]:
    """The model routinely contradicts itself about length; the shot list is the truth.

    If the declared estimate is far off the sum of the shots, the declared value is
    wrong and is replaced — a plan that says "55s" while listing 15s of shots is worse
    than useless on shoot day.
    """
    notes: list[str] = []

    # Coerce defensively: this runs on the raw draft, before normalization, and models
    # do emit "5s" / "3 秒". A bare int() here crashed the whole plan generation.
    def _secs(value: Any) -> int:
        if isinstance(value, (int, float)):
            return int(value)
        digits = "".join(ch for ch in str(value or "") if ch.isdigit())
        return int(digits) if digits else 0

    total = sum(_secs(s.get("duration")) for s in plan.get("shot_list") or [])
    declared = _secs(plan.get("estimated_duration"))
    if total and declared and abs(total - declared) > max(10, total * 0.4):
        plan["estimated_duration"] = total
        notes.append(f"拍摄方案自报 {declared}s，镜头合计 {total}s，已按镜头清单校正")
    if total and script_duration and total < script_duration * 0.5:
        notes.append(f"镜头合计仅 {total}s，脚本要求 {script_duration}s：镜头偏少，可能漏拍")
    return notes


def normalize(payload: dict[str, Any]) -> dict[str, Any]:
    shots: list[dict[str, Any]] = []
    for i, item in enumerate(payload.get("shot_list") or [], start=1):
        if not isinstance(item, dict):
            continue
        try:
            duration = int(item.get("duration") or 0)
        except (TypeError, ValueError):
            duration = 0
        shots.append(
            {
                "shot": _flatten_shot(item.get("shot")) or f"镜头 {i}",
                "duration": duration,
                "dialogue": str(item.get("dialogue") or "").strip(),
                "visual": str(item.get("visual") or "").strip(),
                "framing": str(item.get("framing") or "").strip(),
                "b_roll": str(item.get("b_roll") or "").strip(),
            }
        )
    try:
        estimated = int(payload.get("estimated_duration") or 0)
    except (TypeError, ValueError):
        estimated = 0
    if not estimated:
        estimated = sum(s["duration"] for s in shots)

    plan = {
        "shoot_mode": str(payload.get("shoot_mode") or "").strip(),
        "estimated_duration": estimated,
        "locations": [str(x).strip() for x in (payload.get("locations") or []) if str(x).strip()],
        "props": [str(x).strip() for x in (payload.get("props") or []) if str(x).strip()],
        "shot_list": shots,
        "b_roll": [str(x).strip() for x in (payload.get("b_roll") or []) if str(x).strip()],
        "edit_notes": str(payload.get("edit_notes") or "").strip(),
        "subtitle_notes": str(payload.get("subtitle_notes") or "").strip(),
        "cover_idea": str(payload.get("cover_idea") or "").strip(),
    }
    plan["_corrections"] = _align_duration(plan, int(payload.get("script_duration") or 0))
    return plan


def strip_meta(plan: dict[str, Any]) -> dict[str, Any]:
    """Remove our own bookkeeping so the stored plan_json keeps exactly 9 fields."""
    return {k: v for k, v in plan.items() if k in PLAN_FIELDS}


def corrections_of(plan: dict[str, Any]) -> list[str]:
    return list(plan.get("_corrections") or [])


def completeness(plan: dict[str, Any], *, script_duration: int = 0, content_type: str = "short_video") -> dict[str, Any]:
    """Check the execution plan against the content shape.

    A carousel/article/post is not a shoot. Requiring shoot_mode, locations and
    shot durations on those drafts produced blockers an operator could only clear
    by damaging the draft, so each shape has its own contract here.
    """
    blockers: list[str] = []
    warnings: list[str] = []

    shots = plan.get("shot_list") or []
    total = sum(int(s.get("duration") or 0) for s in shots)
    is_timed_video = content_type in ("short_video", "live_outline")

    if is_timed_video:
        if not plan.get("shoot_mode"):
            blockers.append("缺少拍摄方式（shoot_mode）")
        if len(shots) < 2:
            blockers.append("镜头少于 2 个，无法开拍")
        if not any(s.get("visual") for s in shots):
            blockers.append("没有任何画面描述")
        if not plan.get("locations"):
            blockers.append("没有确定拍摄地点")
        if total <= 0:
            blockers.append("镜头时长合计为 0")
        elif script_duration and abs(total - script_duration) > max(10, script_duration * 0.35):
            warnings.append(f"镜头合计 {total}s 与脚本时长 {script_duration}s 差距较大")
        if len(plan.get("props") or []) > 12:
            warnings.append(f"道具 {len(plan['props'])} 项偏多，单人拍摄容易漏")
        if not plan.get("cover_idea"):
            warnings.append("还没有封面想法，发布时需要补")
    else:
        if len(shots) < 2:
            blockers.append("页面/段落结构少于 2 段，无法制作")
        if not any(str(s.get("shot") or "").strip() for s in shots):
            blockers.append("没有页标题或小标题")
        if not any(str(s.get("visual") or "").strip() for s in shots):
            blockers.append("没有画面/排版或证据位置说明")
        if not plan.get("edit_notes"):
            blockers.append("缺少制作与校对说明")
        if not plan.get("cover_idea"):
            blockers.append("缺少封面/首图想法")
        if not plan.get("locations"):
            warnings.append("还没有写明素材来源，发布前需确认图片/图表权限")
        if total:
            warnings.append("非视频内容不需要镜头秒数，制作时请忽略 duration 字段")

    return {
        "ready": not blockers,
        "blockers": blockers,
        "warnings": warnings,
        "shot_count": len(shots),
        "total_duration": total,
    }


def constraint_conflicts(plan: dict[str, Any], constraints: list[str]) -> list[str]:
    """Surface props/locations that may contradict the brand's own boundaries."""
    problems: list[str] = []
    joined = " ".join([*(plan.get("props") or []), *(plan.get("locations") or []), plan.get("shoot_mode") or ""])
    for raw in constraints or []:
        rule = str(raw).strip()
        if "不出镜" in rule or "不露脸" in rule:
            for token in ("出镜", "露脸", "本人", "口播对着镜头", "主持人"):
                if token in joined and "不" + token not in joined:
                    problems.append(f"品牌边界「{rule}」但拍摄方案里出现了「{token}」")
                    break
    return problems


def checklist_from(plan: dict[str, Any]) -> list[dict[str, str]]:
    """Derive a checklist so the operator has something to tick off on shoot day."""
    items: list[dict[str, str]] = []
    for loc in plan.get("locations") or []:
        items.append({"label": f"场地：{loc}", "details": "确认可用、光线与背景干净"})
    for prop in plan.get("props") or []:
        items.append({"label": f"道具：{prop}", "details": ""})
    shots = plan.get("shot_list") or []
    if shots:
        items.append(
            {
                "label": f"镜头共 {len(shots)} 个，合计 {sum(int(s.get('duration') or 0) for s in shots)}s",
                "details": "按顺序拍，先拍关键镜头",
            }
        )
    for extra in plan.get("b_roll") or []:
        items.append({"label": f"空镜：{extra}", "details": "补拍用"})
    items.append({"label": "封面素材", "details": plan.get("cover_idea") or "按封面想法准备"})
    return items
