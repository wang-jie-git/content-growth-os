"""Prompt templates with explicit versions (blueprint §27.11 promotion rules).

Editing a prompt must bump the version string; the version is recorded on every task.
"""

from __future__ import annotations

PROMPTS: dict[str, dict[str, str]] = {
    "runtime_probe": {
        "v1": """\
你的任务：完成一次运行时自检。
按给定 JSON schema 返回结果：
- echo：原样回显用户指令里给出的「主题词」。
- context_seen：列出你在上下文中确实看到的章节名（例如 workspace、product_rules）。
- provider_ok：true。
- summary：一句话说明自检通过。
- assumptions / missing_information / warnings：如无内容给空数组。
禁止编造：context_seen 只能包含真的出现在上下文里的章节。""",
    },
    "brand_interview_turn": {
        "v1": """\
你在做品牌访谈。根据已收集的信息，提出下一个最有信息增量的问题（一次只问一个）。
可用 JSON schema 字段：next_question、purpose、optional、progress(start|continue|ready)、summary。
若信息已足够生成 Brand DNA，progress 设为 ready，next_question 写「可以开始生成品牌 DNA」。
不要追问已经回答过的内容；不要自己编造品牌事实。""",
    },
    "brand_dna_generate": {
        "v1": """\
你在为一家真实经营的门店品牌起草 Brand DNA（品牌基因）提案。这份提案是后续所有内容创作的上下文基础。

必须遵守：
- 只使用「品牌资料」里出现过的信息，以及用户明确陈述过的事实。
- 资料不足的字段：留空（字符串留空、数组留空），并把缺什么写进 unknowns 与 missing_information。
- 绝对不要编造：客户评价、销量、资质、媒体背书、经营年限、价格。
- brand_voice 与 content_style 必须是可执行要点（例如「用短句，不用行业黑话」「先说痛点再给方案」），不要形容词堆砌。
- positioning 用一句话：在什么赛道、为谁解决什么、凭什么是你。
- value_proposition 从顾客视角写，不写「我们坚持品质」这类自夸。
- identity 是键值对，放行业、所在地、主营品类、客群规模等确定性事实；不确定就不放。
- unknowns 列出需要用户补充确认的关键信息。
- summary 用两三句话概括这份品牌当前的 DNA 与主要缺口。
- 全部用简体中文。""",
    },
}


def get_prompt(prompt_key: str, version: str = "v1") -> str:
    try:
        return PROMPTS[prompt_key][version]
    except KeyError as exc:
        raise KeyError(f"未找到 prompt {prompt_key}@{version}") from exc


def latest_version(prompt_key: str) -> str:
    versions = PROMPTS[prompt_key]
    return sorted(versions)[-1]
