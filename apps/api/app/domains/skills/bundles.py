"""Server-owned starter bundles for platform creation skills.

A bundle installs only declarative, versioned Skill assets. It never changes tools,
permissions, approvals, or business data, and it does not bind/enable Skills by itself.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.domains.skills.models import AgentSkill
from app.domains.skills.schemas import SkillCreateIn
from app.domains.skills.service import create_skill

STARTER_CREATION_SKILLS_V1: tuple[dict, ...] = (
    {
        "skill_key": "fact-check-and-source-review",
        "version": 1,
        "title": "事实与来源核查",
        "instruction": (
            "对任何数字、认证、销量、评价、经营年限、价格、客户反馈或平台规则断言，"
            "先检查输入中是否有可核验来源。没有来源时保留 ⟦待补：需要什么证据⟧ 占位符或删除该断言。"
            "事实、建议、未核实必须分层；未核实的平台限制写“未核实”，不得写成官方规则。"
        ),
        "output_schema_name": "script",
        "input_schema": {
            "type": "object",
            "properties": {"content": {"type": "string"}, "sources": {"type": "array", "items": {"type": "string"}}},
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "internal",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["all"],
            "applicable_formats": ["all"],
            "claim_levels": {"facts": ["只使用已提供来源"], "advice": [], "unverified": []},
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["有来源才写事实", "未核实明确标注"],
            "reject": ["编造数据", "编造平台规则", "把建议写成事实"],
        },
        "examples": [],
    },
    {
        "skill_key": "short-video-script-structure",
        "version": 1,
        "title": "短视频脚本结构",
        "instruction": (
            "短视频按前几秒钩子、问题/场景、展开、证据或演示、结尾行动组织；每段说明口播、画面和屏幕文字。"
            "这是跨平台表达结构建议，不代表任何平台的算法偏好、流量池规则或审核事实；"
            "不确定平台限制时写“未核实”。"
        ),
        "output_schema_name": "script",
        "input_schema": {
            "type": "object",
            "properties": {"topic": {"type": "string"}, "platform": {"type": "string"}},
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["douyin", "tiktok", "reels", "shipinhao", "youtube_shorts"],
            "applicable_formats": ["short_video"],
            "claim_levels": {"facts": [], "advice": ["钩子、展开、证据、CTA 的表达结构"], "unverified": []},
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["前几秒有具体钩子", "口播和画面一致"],
            "reject": ["算法偏好断言", "固定时长或固定权重断言"],
        },
        "examples": [],
    },
    {
        "skill_key": "caption-and-title-generation",
        "version": 1,
        "title": "标题与发布说明生成",
        "instruction": (
            "标题与说明必须贴合已提供内容事实，先给可理解的价值点，再补场景、对象或限制条件。"
            "封面文字短于标题，避免无法兑现的承诺。话题词只选与内容直接相关的词，不堆砌；"
            "平台限制未核实时明确写“未核实”。"
        ),
        "output_schema_name": "script",
        "input_schema": {
            "type": "object",
            "properties": {"content": {"type": "string"}, "platform": {"type": "string"}},
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["all"],
            "applicable_formats": ["post", "article", "short_video", "carousel"],
            "claim_levels": {"facts": [], "advice": ["标题贴合内容", "封面短于标题", "话题不堆砌"], "unverified": []},
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["标题和封面不夸大", "说明可核验"],
            "reject": ["标题党", "无法兑现承诺", "无关话题堆砌"],
        },
        "examples": [],
    },
    {
        "skill_key": "content-repurposing",
        "version": 1,
        "title": "一稿多平台改写",
        "instruction": (
            "改写时保留事实、证据位置和限制条件，按目标格式重新组织结构，而不是只替换平台名。"
            "同一事实在不同平台可以有不同开头、标题、段落长度和 CTA；"
            "不得补造认证、销量、评价、年限、价格、客户反馈或平台规则。"
        ),
        "output_schema_name": "script",
        "input_schema": {
            "type": "object",
            "properties": {"source": {"type": "string"}, "target_platform": {"type": "string"}, "format": {"type": "string"}},
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "internal",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["all"],
            "applicable_formats": ["short_video", "carousel", "article", "post"],
            "claim_levels": {"facts": ["保留已确认事实"], "advice": ["按目标格式重组结构"], "unverified": []},
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["实质改写结构", "保留证据位置"],
            "reject": ["只换平台名", "新增未确认事实"],
        },
        "examples": [],
    },
    {
        "skill_key": "storytelling-structure",
        "version": 1,
        "title": "故事型内容结构",
        "instruction": (
            "故事型内容按情境、冲突/问题、转折、做法、结果与边界组织。"
            "没有真实结果时保留占位符，不得编造客户反馈、销量或收益。"
        ),
        "output_schema_name": "script",
        "input_schema": {
            "type": "object",
            "properties": {"topic": {"type": "string"}, "brand_facts": {"type": "array", "items": {"type": "string"}}},
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "internal",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["all"],
            "applicable_formats": ["short_video", "carousel", "article", "post"],
            "claim_levels": {"facts": [], "advice": ["情境—问题—转折—做法—结果—边界"], "unverified": []},
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["有真实情境", "结果有来源或留待补"],
            "reject": ["编造客户故事", "编造结果"],
        },
        "examples": [],
    },
    {
        "skill_key": "knowledge-extraction",
        "version": 1,
        "title": "品牌事实抽取",
        "instruction": (
            "从外部工作台或已批准资料中只抽取明确给出的事实，保留字段来源。"
            "认证、销量、评价、经营年限、价格、客户反馈和平台规则必须人工确认后才可进入生成；"
            "缺失信息写“未提供”，不得推测。"
        ),
        "output_schema_name": "script",
        "input_schema": {
            "type": "object",
            "properties": {"source_text": {"type": "string"}, "brand_id": {"type": "string"}},
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "internal",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["all"],
            "applicable_formats": ["all"],
            "claim_levels": {"facts": ["只抽取明确事实"], "advice": [], "unverified": []},
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["字段可追溯", "缺失写未提供"],
            "reject": ["推测认证/销量/评价/年限/价格", "编造平台规则"],
        },
        "examples": [],
    },
)

PLATFORM_SPECIFIC_CREATION_SKILLS_V1: tuple[dict, ...] = (
    {
        "skill_key": "tiktok-short-video-creation",
        "version": 1,
        "title": "TikTok 短视频创作",
        "instruction": (
            "为 TikTok 生成平台格式建议时，先确认目标受众、产品事实和可用素材。"
            "结构上建议给出开头钩子、口播、画面、屏幕文字、证据或演示、结尾行动；"
            "标题、说明、封面文字与话题词都要回到原始事实，不补造认证、销量、评价、年限、价格或客户反馈。"
            "平台限制、话题规则、推荐机制、审核偏好未核实，必须写“未核实”并保留人工复核，不得写成官方规则。"
        ),
        "output_schema_name": "platform_copy",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script": {"type": "string"},
                "brand_facts": {"type": "array", "items": {"type": "string"}},
                "target_audience": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["tiktok"],
            "applicable_formats": ["short_video"],
            "claim_levels": {
                "facts": ["只使用输入的品牌事实与已批准脚本"],
                "advice": ["开头钩子、口播、画面、屏幕文字、证据或演示、结尾行动的表达结构"],
                "unverified": ["平台限制", "话题规则", "推荐机制", "审核偏好"],
            },
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["有具体开头钩子", "标题和封面不夸大", "未核实规则明确标注"],
            "reject": ["编造品牌事实", "把建议写成官方规则", "承诺平台一定推荐"],
        },
        "examples": [],
    },
    {
        "skill_key": "facebook-post-and-longform",
        "version": 1,
        "title": "Facebook 图文与长文创作",
        "instruction": (
            "为 Facebook 生成帖子或长文格式建议时，先给清晰导语，再按易读段落组织价值点、证据位置和行动号召。"
            "长内容按导语、小标题、正文段落、证据位置与行动号召组织，不按固定字数或固定小节数设硬门槛。"
            "标题、说明、封面文字和话题词必须贴合已提供事实；平台限制、触达规则、审核规则未核实，写“未核实”。"
        ),
        "output_schema_name": "platform_copy",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script": {"type": "string"},
                "brand_facts": {"type": "array", "items": {"type": "string"}},
                "format": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["facebook"],
            "applicable_formats": ["post", "article"],
            "claim_levels": {
                "facts": ["只使用输入的品牌事实与已批准脚本"],
                "advice": ["清晰导语", "易读段落", "证据位置", "行动号召", "不按固定字数设硬门槛"],
                "unverified": ["平台限制", "触达规则", "审核规则"],
            },
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["导语清楚", "段落可读", "未核实规则明确标注"],
            "reject": ["编造数据或评价", "把建议写成官方规则", "承诺固定触达"],
        },
        "examples": [],
    },
    {
        "skill_key": "youtube-shorts-and-long-video",
        "version": 1,
        "title": "YouTube Shorts 与长视频创作",
        "instruction": (
            "为 YouTube 生成 Shorts 或长视频格式建议时，标题、封面文字与开头说明应相互兑现。"
            "长视频建议按开头承诺、看点或章节、证据或演示、结论与行动号召组织；"
            "Shorts 建议按短钩子、画面重点、证据或演示、结尾行动组织。"
            "平台限制、标签作用、推荐机制、审核偏好未核实，写“未核实”并要求人工复核。"
        ),
        "output_schema_name": "platform_copy",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script": {"type": "string"},
                "brand_facts": {"type": "array", "items": {"type": "string"}},
                "format": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["youtube"],
            "applicable_formats": ["short_video", "long_video"],
            "claim_levels": {
                "facts": ["只使用输入的品牌事实与已批准脚本"],
                "advice": ["标题与封面一致", "开头说明", "看点或章节", "证据或演示", "结论与行动号召"],
                "unverified": ["平台限制", "标签作用", "推荐机制", "审核偏好"],
            },
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["标题与封面不夸大", "开头承诺可在正文兑现", "未核实规则明确标注"],
            "reject": ["编造行业数据", "把建议写成官方规则", "承诺推荐结果"],
        },
        "examples": [],
    },
    {
        "skill_key": "instagram-reels-carousel",
        "version": 1,
        "title": "Instagram Reels 与轮播创作",
        "instruction": (
            "为 Instagram 生成 Reels 或 carousel 格式建议时，先确定视觉主线，再组织标题、说明、封面文字、话题词和平台适配说明。"
            "Reels 建议突出首帧钩子、画面切换和口播重点；carousel 建议突出首屏主题、逐页价值点与最后一页行动号召。"
            "品牌事实必须来自输入；格式权重、话题规则、审核规则未核实，写“未核实”。"
        ),
        "output_schema_name": "platform_copy",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script": {"type": "string"},
                "brand_facts": {"type": "array", "items": {"type": "string"}},
                "format": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["instagram"],
            "applicable_formats": ["short_video", "carousel"],
            "claim_levels": {
                "facts": ["只使用输入的品牌事实与已批准脚本"],
                "advice": ["首帧钩子", "画面切换", "逐页价值点", "最后一页行动号召", "视觉主线"],
                "unverified": ["格式权重", "话题规则", "审核规则"],
            },
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["视觉主线明确", "封面文字与内容一致", "未核实规则明确标注"],
            "reject": ["编造事实", "把建议写成官方规则", "承诺固定权重"],
        },
        "examples": [],
    },
    {
        "skill_key": "reddit-community-post",
        "version": 1,
        "title": "Reddit 社区帖子创作",
        "instruction": (
            "为 Reddit 生成帖子格式建议时，先判断目标社区是否允许该主题与商业身份，再把信息价值放在产品之前。"
            "建议用具体问题描述、经验或数据边界、可讨论的问题和透明身份说明组织正文；资料不足时保留占位符。"
            "具体社区规则、版主偏好、话题限制未核实，必须写“未核实”，不得按想象写成规定。"
        ),
        "output_schema_name": "platform_copy",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script": {"type": "string"},
                "brand_facts": {"type": "array", "items": {"type": "string"}},
                "community": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "internal",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["reddit"],
            "applicable_formats": ["post"],
            "claim_levels": {
                "facts": ["只使用输入的品牌事实与已批准脚本"],
                "advice": ["信息价值在前", "透明身份说明", "可讨论的问题", "数据边界"],
                "unverified": ["社区规则", "版主偏好", "话题限制"],
            },
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["先提供信息价值", "商业身份透明", "未核实规则明确标注"],
            "reject": ["硬广腔", "编造社区规则", "编造用户评价"],
        },
        "examples": [],
    },
    {
        "skill_key": "linkedin-b2b-post",
        "version": 1,
        "title": "LinkedIn B2B 帖子创作",
        "instruction": (
            "为 LinkedIn 生成采购决策者可读的帖子格式建议时，先给业务问题，再给方法、证据位置、适用场景和边界，"
            "最后给低压力行动号召。"
            "标题、说明、封面文字和话题词要围绕业务价值与可核验事实，不写营销腔。"
            "行业数据、权威背书、触达规则未核实，写“未核实”并保留人工复核。"
        ),
        "output_schema_name": "platform_copy",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script": {"type": "string"},
                "brand_facts": {"type": "array", "items": {"type": "string"}},
                "buyer_type": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["linkedin"],
            "applicable_formats": ["post", "article"],
            "claim_levels": {
                "facts": ["只使用输入的品牌事实与已批准脚本"],
                "advice": ["业务问题", "方法", "证据位置", "适用场景", "边界", "低压力行动号召"],
                "unverified": ["行业数据", "权威背书", "触达规则"],
            },
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["业务价值清楚", "证据可追溯", "未核实规则明确标注"],
            "reject": ["虚构行业数据", "虚构权威背书", "承诺平台触达"],
        },
        "examples": [],
    },
    {
        "skill_key": "xiaohongshu-note",
        "version": 1,
        "title": "小红书笔记创作",
        "instruction": (
            "为小红书生成笔记格式建议时，标题、封面文字、正文和话题词要围绕真实经验、清单或可保存要点组织。"
            "先给可理解的使用场景，再给步骤、注意事项和证据位置；不固定的字数和小节数不是硬门槛。"
            "关键词权重、推荐机制、违禁词清单未核实，写“未核实”，不得写成平台官方结论。"
        ),
        "output_schema_name": "platform_copy",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script": {"type": "string"},
                "brand_facts": {"type": "array", "items": {"type": "string"}},
                "note_type": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["xiaohongshu"],
            "applicable_formats": ["note", "carousel"],
            "claim_levels": {
                "facts": ["只使用输入的品牌事实与已批准脚本"],
                "advice": ["真实经验", "清单", "可保存要点", "使用场景", "注意事项", "证据位置"],
                "unverified": ["关键词权重", "推荐机制", "违禁词清单"],
            },
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["标题与封面不夸大", "正文有真实场景", "未核实规则明确标注"],
            "reject": ["编造使用体验", "编造评价", "把建议写成官方规则"],
        },
        "examples": [],
    },
    {
        "skill_key": "douyin-shipinhao-short-video",
        "version": 1,
        "title": "抖音与视频号短视频创作",
        "instruction": (
            "为抖音或视频号生成短视频格式建议时，按开头钩子、场景问题、口播、画面、字幕、证据或演示、结尾行动组织。"
            "标题、说明、封面文字和话题词必须贴合已批准脚本和品牌事实；不要补造认证、销量、评价、年限、价格或客户反馈。"
            "平台限制、审核规则、推荐机制未核实，写“未核实”并要求人工复核。"
        ),
        "output_schema_name": "platform_copy",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script": {"type": "string"},
                "brand_facts": {"type": "array", "items": {"type": "string"}},
                "platform": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["douyin", "shipinhao"],
            "applicable_formats": ["short_video"],
            "claim_levels": {
                "facts": ["只使用输入的品牌事实与已批准脚本"],
                "advice": ["开头钩子", "场景问题", "口播", "画面", "字幕", "证据或演示", "结尾行动"],
                "unverified": ["平台限制", "审核规则", "推荐机制"],
            },
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["口播与画面一致", "标题和封面不夸大", "未核实规则明确标注"],
            "reject": ["编造品牌事实", "把建议写成官方规则", "承诺流量结果"],
        },
        "examples": [],
    },
    {
        "skill_key": "website-seo-article",
        "version": 1,
        "title": "官网 SEO 文章创作",
        "instruction": (
            "为独立站或官网文章生成格式建议时，先判断搜索意图，再用标题、导语、小标题、正文段落、证据位置、FAQ 和行动号召组织。"
            "文章长度按问题复杂度决定，不按固定字数或固定小节数设硬门槛；内部链接和证据不足时保留占位符。"
            "排名规则、索引时间、关键词密度未核实，写“未核实”，不得写成官方结论。"
        ),
        "output_schema_name": "platform_copy",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script": {"type": "string"},
                "brand_facts": {"type": "array", "items": {"type": "string"}},
                "search_intent": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "rubric": {
            "source_type": "mixed",
            "source_urls": [],
            "last_checked_at": "2026-12-19",
            "applicable_platforms": ["website"],
            "applicable_formats": ["article", "faq", "landing_page"],
            "claim_levels": {
                "facts": ["只使用输入的品牌事实与已批准脚本"],
                "advice": ["搜索意图", "标题", "导语", "小标题", "正文段落", "证据位置", "FAQ", "行动号召"],
                "unverified": ["排名规则", "索引时间", "关键词密度"],
            },
            "requires_human_review": True,
            "evaluation_required": True,
            "must": ["搜索意图清楚", "结构可扫描", "未核实规则明确标注"],
            "reject": ["编造认证或客户案例", "把建议写成官方规则", "承诺排名结果"],
        },
        "examples": [],
    },
)

BUNDLES: dict[str, tuple[dict, ...]] = {
    "starter-creation-skills-v1": STARTER_CREATION_SKILLS_V1,
    "platform-specific-creation-skills-v1": PLATFORM_SPECIFIC_CREATION_SKILLS_V1,
}


def install_bundle(*, db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID, bundle: str) -> list:
    specs = BUNDLES[bundle]
    installed: list = []
    for spec in specs:
        payload = SkillCreateIn.model_validate(spec)
        try:
            installed.append(create_skill(db, workspace_id=workspace_id, user_id=user_id, data=payload))
        except Conflict:
            existing = db.scalar(
                select(AgentSkill).where(
                    AgentSkill.workspace_id == workspace_id,
                    AgentSkill.skill_key == payload.skill_key,
                    AgentSkill.version == payload.version,
                )
            )
            if existing is None:
                raise
            installed.append(existing)
    installed.sort(key=lambda s: s.skill_key)
    return installed
