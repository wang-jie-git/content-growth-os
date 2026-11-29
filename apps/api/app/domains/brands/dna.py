"""Brand DNA contract: sections, completeness scoring, approval-time rule checks.

The section list is the single source of truth for: the AI output schema,
the completeness hints on the UI, and the "essential sections" gate that must
pass before an AI-generated profile can be approved. All deterministic.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.ai.schemas.agent_outputs import BrandProfileDraft


class ProfileSectionSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    label: str
    hint: str
    essential: bool
    kind: Literal["str", "dict", "list"]


# Blueprint §7.5: profile_json holds exactly these 12 sections, in this order.
# ``brand_name`` and ``unknowns`` intentionally live OUTSIDE profile_json (see ADR-0004):
# the brand name is the Brand entity's own attribute, and "unknowns" is a meta field,
# not a part of the brand's DNA. Keeping them in the snapshot made the contract drift.
BLUEPRINT_SECTION_KEYS: tuple[str, ...] = (
    "identity",
    "positioning",
    "audience",
    "pain_points",
    "value_proposition",
    "products_services",
    "brand_voice",
    "content_style",
    "proof_points",
    "constraints",
    "goals",
    "platform_preferences",
)

SECTIONS: tuple[ProfileSectionSpec, ...] = (
    ProfileSectionSpec(key="identity", label="身份信息", hint="行业、所在地、主营品类等确定性事实", essential=True, kind="dict"),
    ProfileSectionSpec(
        key="positioning", label="定位", hint="一句话说清在什么赛道、为谁、凭什么是你", essential=True, kind="str"
    ),
    ProfileSectionSpec(key="audience", label="目标受众", hint="谁在为你付钱，他们的处境是什么", essential=True, kind="str"),
    ProfileSectionSpec(
        key="pain_points", label="用户痛点", hint="受众现在的困扰，内容要从这里切入", essential=False, kind="list"
    ),
    ProfileSectionSpec(key="value_proposition", label="价值主张", hint="用户从你这里得到的核心好处", essential=True, kind="str"),
    ProfileSectionSpec(
        key="products_services", label="产品与服务", hint="具体卖什么、服务边界在哪", essential=False, kind="list"
    ),
    ProfileSectionSpec(
        key="brand_voice", label="品牌语气", hint="说话的方式：长句还是短句、专业还是亲切", essential=True, kind="list"
    ),
    ProfileSectionSpec(key="content_style", label="内容风格", hint="内容表现出来的调性与形式", essential=False, kind="list"),
    ProfileSectionSpec(
        key="proof_points", label="可信凭据", hint="真实可查的资质、案例、数据；没有就留空", essential=False, kind="list"
    ),
    ProfileSectionSpec(key="constraints", label="边界与禁区", hint="不该说、不能说、做不到的事", essential=False, kind="list"),
    ProfileSectionSpec(key="goals", label="经营目标", hint="当下 6–12 个月想达成的目标", essential=False, kind="list"),
    ProfileSectionSpec(key="platform_preferences", label="平台偏好", hint="主战场平台与原因", essential=False, kind="list"),
)

ESSENTIAL_KEYS = tuple(s.key for s in SECTIONS if s.essential)


def is_filled(section: ProfileSectionSpec, value: Any) -> bool:
    if value is None:
        return False
    if section.kind == "str":
        return isinstance(value, str) and value.strip() not in ("", "unknown", "待确认", "未知")
    if section.kind == "list":
        return isinstance(value, list) and any(str(v).strip() for v in value)
    if section.kind == "dict":
        return isinstance(value, dict) and any(str(v).strip() for v in value.values())
    return False


def completeness(profile: dict[str, Any]) -> dict[str, Any]:
    """Return per-section status + score. AI-written and human-written profiles use the same rule."""
    sections: list[dict[str, Any]] = []
    filled = 0
    essential_missing: list[str] = []
    for spec in SECTIONS:
        ok = is_filled(spec, profile.get(spec.key))
        filled += int(ok)
        if spec.essential and not ok:
            essential_missing.append(spec.label)
        sections.append(
            {
                "key": spec.key,
                "label": spec.label,
                "hint": spec.hint,
                "essential": spec.essential,
                "filled": ok,
            }
        )
    return {
        "sections": sections,
        "score": round(filled / len(SECTIONS), 3),
        "filled": filled,
        "total": len(SECTIONS),
        "essential_missing": essential_missing,
        "ready": not essential_missing,
    }


def from_ai_draft(draft: BrandProfileDraft) -> dict[str, Any]:
    """AI draft → canonical profile_json (blueprint's 12 sections only).

    ``unknowns`` is NOT part of profile_json (ADR-0004). The AI's own honesty signals
    (``unknowns`` + ``missing_information``) are returned separately so the caller can
    store them as meta instead of silently dropping them.
    """
    data = draft.model_dump()
    profile = {spec.key: data.get(spec.key, [] if spec.kind == "list" else "" if spec.kind == "str" else {}) for spec in SECTIONS}
    return profile


def unknowns_of(draft: BrandProfileDraft) -> list[str]:
    """The AI's declared gaps, merged and de-duplicated, for storing as profile meta."""
    out: list[str] = []
    for item in [*(draft.unknowns or []), *(draft.missing_information or [])]:
        text = str(item).strip()
        if text and text not in out:
            out.append(text)
    return out


def normalize(profile: dict[str, Any]) -> dict[str, Any]:
    """Keep only known sections, coerce types. Used on every write path."""
    out: dict[str, Any] = {}
    for spec in SECTIONS:
        raw = profile.get(spec.key)
        if spec.kind == "str":
            out[spec.key] = (raw or "").strip() if isinstance(raw, str) else ""
        elif spec.kind == "list":
            out[spec.key] = [str(v).strip() for v in (raw or []) if str(v).strip()] if isinstance(raw, list) else []
        else:
            out[spec.key] = {str(k): str(v) for k, v in (raw or {}).items()} if isinstance(raw, dict) else {}
    return out


class ProfileObject(BaseModel):
    """The DNA portion only (canonical keys, no meta fields)."""

    model_config = ConfigDict(extra="forbid")

    positioning: str = ""
    audience: str = ""
    value_proposition: str = ""
    brand_voice: list[str] = Field(default_factory=list)
    pain_points: list[str] = Field(default_factory=list)
    products_services: list[str] = Field(default_factory=list)
    content_style: list[str] = Field(default_factory=list)
    proof_points: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    platform_preferences: list[str] = Field(default_factory=list)
    identity: dict[str, str] = Field(default_factory=dict)


class ProfilePayload(BaseModel):
    """A whole profile_json as stored: DNA sections + meta written by the system."""

    model_config = ConfigDict(extra="forbid")

    dna: ProfileObject = Field(default_factory=ProfileObject)
    meta: dict[str, Any] = Field(default_factory=dict)
