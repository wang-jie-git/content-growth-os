"""Topic scoring, de-duplication and diversity.

These are deterministic so the numbers can be argued with. The model proposes scores,
but the arithmetic, the duplicate detection and the diversity spread are ours — an
LLM asked "is this a duplicate?" will happily answer "no" for ten near-identical topics.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from app.ai.schemas.base import objective_code

SCORE_DIMENSIONS = ("audience_fit", "strategy_fit", "hook_strength", "originality", "feasibility")
SCORE_WEIGHTS = {"audience_fit": 1.0, "strategy_fit": 1.0, "hook_strength": 1.2, "originality": 1.0, "feasibility": 0.8}
MAX_SCORE = 5

# Same-platform corpus is small; 0.62 catches "改写同一句话" while keeping genuine variants.
DUPLICATE_THRESHOLD = 0.62

_STOP = set("的了吗呢吧啊是在和与及或把被让给对从向为以之其这那一个些种样")


_CN_DIGITS = str.maketrans(
    {"零": "0", "一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7", "八": "8", "九": "9", "两": "2"}
)


def normalize_text(text: str) -> str:
    lowered = str(text or "").lower()
    # "三个版型细节" and "3个版型细节" are the same topic to a human; to a character
    # 3-gram they are not. Normalise digits both ways so the duplicate check agrees.
    lowered = re.sub(r"[0-9]+", "#", lowered.translate(_CN_DIGITS))
    lowered = re.sub(r"[\s\W_]+", "", lowered, flags=re.UNICODE)
    return lowered


def shingles(text: str, n: int = 3) -> set[str]:
    clean = normalize_text(text)
    if len(clean) <= n:
        return {clean} if clean else set()
    return {clean[i : i + n] for i in range(len(clean) - n + 1)}


def similarity(a: str, b: str) -> float:
    """Character 3-gram Jaccard — language-agnostic, no tokenizer needed for Chinese."""
    sa, sb = shingles(a), shingles(b)
    if not sa or not sb:
        return 0.0
    return round(len(sa & sb) / len(sa | sb), 4)


def fingerprint(*parts: str) -> str:
    """Stable key so the same topic cannot be added twice to a project."""
    return hashlib.sha256("|".join(normalize_text(p) for p in parts).encode("utf-8")).hexdigest()[:48]


def clamp_score(value: Any) -> int:
    try:
        number = round(float(value))
    except (TypeError, ValueError):
        return 0
    return max(0, min(MAX_SCORE, number))


def normalize_scores(raw: dict[str, Any] | None) -> dict[str, int]:
    raw = raw or {}
    return {dim: clamp_score(raw.get(dim, 0)) for dim in SCORE_DIMENSIONS}


def total_score(scores: dict[str, int]) -> int:
    """0–100, weighted. Weights encode product judgement, not model opinion."""
    weighted = sum(scores.get(dim, 0) * SCORE_WEIGHTS[dim] for dim in SCORE_DIMENSIONS)
    max_weighted = MAX_SCORE * sum(SCORE_WEIGHTS.values())
    return round(weighted / max_weighted * 100)


def effective_scores(proposal: dict[str, Any], override: dict[str, Any] | None) -> dict[str, int]:
    """Operator override wins per-dimension, not wholesale — a partial override keeps
    the model's judgement on the dimensions the operator did not touch."""
    base = normalize_scores(proposal)
    if not override:
        return base
    merged = dict(base)
    for dim in SCORE_DIMENSIONS:
        if dim in override and override[dim] is not None:
            merged[dim] = clamp_score(override[dim])
    return merged


def find_duplicate(candidate: str, existing: list[tuple[str, str]]) -> tuple[str | None, float]:
    """existing: [(id, title_with_angle)]. Returns (id, similarity) of the closest match."""
    best_id: str | None = None
    best = 0.0
    for item_id, text in existing:
        score = similarity(candidate, text)
        if score > best:
            best, best_id = score, item_id
    if best >= DUPLICATE_THRESHOLD:
        return best_id, best
    return None, best


_HOOK_TEMPLATES = {
    # Shape markers, not topic markers. The original four lists only recognised
    # centimetre-led hooks, so a batch where every hook used a different rhetorical
    # device (number, question, counter-claim, redefinition) was reported as "88% plain"
    # and the diversity warning cried wolf.
    "measure_closeup": ("量尺", "平铺", "特写", "实拍", "镜头贴", "细节"),
    "contrast": ("vs", "对比", "差别", "区别", "而不是", "不是…是", "不该是"),
    "number_led": ("cm", "厘米", "倍", "%", "成", "个数据", "三天", "一周", "一个月"),
    "reversal": ("其实", "恰恰", "反而", "并不是", "往往不是", "却发现"),
    "question": ("？", "?", "为什么", "怎么办", "能不能", "到底"),
    "redefinition": ("从来不是", "本质是", "真正需要", "买的不是"),
    "first_person": ("我发现", "我决定", "我做的", "我把", "我为什么"),
}

# "plain" is a real signal only when most hooks carry no recognisable shape at all.
# Below this share we report a concrete label instead of pretending it is plain.
_PLAIN_LABEL = "plain"


# The model prefixes hooks with a label of the shape it *intended* ("反差："、"具体场景：").
# Observed on a real batch: 7 of 30 hooks began this way, which both hides the real shape
# and reads badly if the line is used verbatim on camera.
_HOOK_LABEL_PREFIX = re.compile(
    r"^\s*(反差|反常识|反直觉|具体场景|场景还原|场景|数字|提问|悬念|对比|痛点|结论|观点|钩子)\s*[：:]\s*"
)


def strip_hook_label(hook: str) -> str:
    """Remove a leading "反差：" style label so the hook reads as a spoken line."""
    return _HOOK_LABEL_PREFIX.sub("", str(hook or "")).strip()


def hook_template(hook: str) -> str:
    """Coarse shape of a hook, e.g. '平铺+数字' — used to detect formulaic batches.

    Measured: a real batch had 5 of 6 hooks opening with a centimeter figure and a
    flat-lay shot, yet no pair scored above 0.3 on character similarity. Literal
    de-duplication cannot see a repeated formula; this can.
    """
    text = strip_hook_label(hook)
    tags = [name for name, markers in _HOOK_TEMPLATES.items() if any(m in text for m in markers)]
    return "+".join(sorted(tags)) or "plain"


def template_share(topics: list[dict[str, Any]]) -> dict[str, Any]:
    shapes: dict[str, int] = {}
    for t in topics:
        shape = hook_template(str(t.get("hook") or ""))
        shapes[shape] = shapes.get(shape, 0) + 1
    total = sum(shapes.values()) or 1
    dominant = max(shapes.items(), key=lambda kv: kv[1]) if shapes else ("plain", 0)
    return {
        "shapes": shapes,
        "dominant": dominant[0],
        "dominant_ratio": round(dominant[1] / total, 2),
    }


def diversity_report(topics: list[dict[str, Any]]) -> dict[str, Any]:
    """Flag a pool that is technically varied but thematically one-note.

    Checks: pillar coverage, format spread, and the share of near-duplicate titles.
    """
    warnings: list[str] = []
    if not topics:
        return {
            "ok": True,
            "warnings": warnings,
            "pillars": 0,
            "formats": 0,
            "duplicate_pairs": 0,
            "hook_shapes": {},
            "dominant_hook": "plain",
            "dominant_ratio": 0.0,
        }

    pillar_keys = {t.get("pillar_key") for t in topics if t.get("pillar_key")}
    formats = {t.get("format") for t in topics if t.get("format")}
    duplicate_pairs = 0
    for i in range(len(topics)):
        for j in range(i + 1, len(topics)):
            if similarity(str(topics[i].get("title")), str(topics[j].get("title"))) >= DUPLICATE_THRESHOLD:
                duplicate_pairs += 1

    if len(pillar_keys) < 2 and len(topics) >= 4:
        warnings.append("整批选题只覆盖 1 个内容支柱：会形成单一叙事，建议摊到多个支柱")
    if len(formats) < 2 and len(topics) >= 4:
        warnings.append("整批选题只有 1 种内容格式：短视频与图文混排更抗疲劳")
    if duplicate_pairs:
        warnings.append(f"存在 {duplicate_pairs} 组高度相似选题，已标记为疑似重复")

    shapes = template_share(topics)
    if shapes["dominant_ratio"] >= 0.6 and len(topics) >= 4:
        warnings.append(
            f"钩子结构过于单一：{int(shapes['dominant_ratio'] * 100)}% 的选题都是「{shapes['dominant']}」型开场，"
            "连续发布会让账号看起来像同一个模板在自动生成"
        )

    return {
        "ok": not duplicate_pairs and len(pillar_keys) >= 2 and shapes["dominant_ratio"] < 0.6,
        "warnings": warnings,
        "pillars": len(pillar_keys),
        "formats": len(formats),
        "duplicate_pairs": duplicate_pairs,
        "hook_shapes": shapes["shapes"],
        "dominant_hook": shapes["dominant"],
        "dominant_ratio": shapes["dominant_ratio"],
    }


def objective_of(text: str) -> str:
    return objective_code(str(text or ""))
