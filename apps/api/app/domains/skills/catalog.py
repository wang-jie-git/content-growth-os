"""Server-owned catalog of Blueprint §27.5 Skill keys (V1.1 Phase 2).

The catalog deliberately excludes a ``runtime_probe`` Skill. Every other listed key is
allowed for registration, but a binding is accepted only when its declared output shape
is compatible with the bound Agent's registry schema. Skills cannot introduce a new
output contract or a tool.
"""

from __future__ import annotations

from app.ai.schemas.agent_outputs import ContentStrategyDraft, PlatformCopyDraft, ScriptDraft, ScriptReviewDraft, TopicBatchDraft

ALLOWED_SKILL_KEYS: tuple[str, ...] = (
    "brand-dna-interview",
    "audience-painpoint-extraction",
    "content-pillar-design",
    "trend-research-with-sources",
    "reference-account-analysis",
    "topic-generation-and-scoring",
    "hook-pattern-analysis",
    "short-video-script-structure",
    "storytelling-structure",
    "product-demo-script",
    "educational-content-script",
    "founder-story-script",
    "wardrobe-style-transformation-script",
    "storyboard-generation",
    "shot-list-generation",
    "batch-shoot-planning",
    "caption-and-title-generation",
    "cover-copy-generation",
    "content-repurposing",
    "content-quality-review",
    "fact-check-and-source-review",
    "metric-diagnosis",
    "experiment-design",
    "experiment-evaluation",
    "knowledge-extraction",
    "tiktok-short-video-creation",
    "facebook-post-and-longform",
    "youtube-shorts-and-long-video",
    "instagram-reels-carousel",
    "reddit-community-post",
    "linkedin-b2b-post",
    "xiaohongshu-note",
    "douyin-shipinhao-short-video",
    "website-seo-article",
)

# The Blueprint specifies an output schema for every Skill, so exactly one of the Agent
# schemas that can be consumed by the current runtime is allowed. Schema-less content
# procedures would have no way to pass their contribution back into the workflow.
ALLOWED_OUTPUT_SCHEMAS: dict[str, type] = {
    "content_strategy": ContentStrategyDraft,
    "topic_batch": TopicBatchDraft,
    "script": ScriptDraft,
    "script_review": ScriptReviewDraft,
    "platform_copy": PlatformCopyDraft,
}

# Current task types that can consume each output schema. This is an explicit contract
# boundary: an unknown schema cannot be bound just because it is named in a request.
SKILL_COMPATIBLE_TASK_TYPES: dict[str, tuple[str, ...]] = {
    "content_strategy": ("strategy_generate",),
    "topic_batch": ("topic_generate",),
    "script": ("script_generate", "script_action", "script_variants"),
    "script_review": ("script_review",),
    "platform_copy": ("platform_format",),
}

assert set(SKILL_COMPATIBLE_TASK_TYPES) == set(ALLOWED_OUTPUT_SCHEMAS)
