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
基于工作区提供的品牌资料与访谈记录，起草 Brand DNA 提案。
要求：
- 只使用资料中出现或被用户明确陈述的信息；没依据的字段留空并写入 unknowns。
- 不得编造客户评价、资质、销量、媒体背书。
- brand_voice / content_style 用简短可执行描述，不要形容词堆砌。
- missing_information 写还需要用户补充的关键信息。
按 JSON schema 返回。""",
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
