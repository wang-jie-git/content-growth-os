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
    "research_brief": {
        "v1": """\
你负责为内容策略做研究准备。系统已经替你执行了检索，结果在「tool_results.search」里。

必须严格遵守：
- 只用 tool_results.search.sources 里的 URL 作为来源；不得编造 URL、报告名、平台官方规则或数据。
- mode=grounded：可以引用来源内容，facts 里每条都要能在来源摘要中找到依据。
- mode=weak：只能写「初步观察」，confidence 不得填 high，findings 不得超过 3 条。
- mode=none：没有可用来源，只能做头脑风暴（mode 填 none，sources_used 为空数组），
  不得使用「数据显示」「报告显示」「平台规则」之类无依据表述。
- research_available：只有拿到了真实来源才填 true。
- 不要输出泛泛而谈的行业趋势，只给对这个品牌/项目立刻可用的判断。
- key_points 写 3–6 条可以直接变成内容要点的句子。
- 全部中文。""",
    },
    "strategy_generate": {
        "v1": """\
你在为一个真实品牌的项目制定内容策略。输入包含品牌 DNA（正式版本）与项目设定。

硬性要求：
- audience 必须与品牌 DNA 的受众一致；若项目设定与品牌 DNA 冲突，在 warnings 里指出冲突。
- pillars 必须 3–5 个，彼此不重叠：每个支柱回答的是受众不同的入口问题。
  同一个意思换个说法不算新支柱。
- 每个支柱给 2–4 个 example_angles（示例角度，不是完整选题）。
- success_metrics 必须是可观测的：没有基线就写「需建立基线：<指标>」。
- cadence 要能落地：按个人/小店的实际产能写，不要写「每日一更」这种做不到的。
- research_refs：把「上一步研究产出」里 sources_used 的 URL 原样列进来（最多 6 条）；
  没有来源就填空数组，并在 warnings 写明未使用外部检索。
- risks 写执行层面的真实风险（产能、出镜限制、内容同质化等）。
- summary 两三句话说明这套策略怎么把品牌 DNA 落到这个项目上。
- 全部中文。""",
    },
    "topic_generate": {
        "v1": """\
你在为一个已经有品牌 DNA 和已批准策略的项目产出选题池。

硬性要求：
- 每条选题的 pillar_key 必须来自「内容支柱」里的 key，并且整批要覆盖至少 2 个支柱。
- premise 写这条选题成立的前提判断；audience_pain 用受众自己的话写那个困扰。
- 选题之间必须真的不同：不同支柱、不同受众入口、不同格式。换个说法讲同一件事不算新选题。
- title 要具体到能直接开写：「梨形身材通勤裤的三个版型细节」可以；「穿搭技巧分享」不行。
- hook 必须具体：数字、场景、反差，不要「教你穿出高级感」这类空话。
- evidence 只写品牌资料里确实有的凭据（如经营年限、回头客比例）；没有就填空数组，
  严禁编造数据、平台规则、竞品情况。检索结果里没有的也不要写。
- 遵守品牌边界（constraints）：例如「不出镜」时不要设计需要露脸的内容。
- 钩子必须换着来：不要每条都用「平铺/量尺特写 + 厘米数」这一种开场。
  一批里至少要有 3 种不同的开场方式（顾客原话、反常识判断、具体场景、数据对比等）。
- scores 每项 0–5，扣分要能说出理由；score_rationale 一句话点明最大扣分项。
- 整批数量按用户要求，不要凑数：宁可少给几条好选题。
- 全部中文。""",
    },
    "script_generate": {
        "v1": """\
你在为一个真实经营的小店写一条可直接开拍的短视频/图文脚本。

硬性要求：
- 输出严格按 11 个字段，不要添加额外字段。
- hook 必须 3 秒内念完，且具体（场景、数字、反差），不要「今天给大家分享」。
- script_sections 每段都要有 visual（画面怎么拍），并且**只能用店内实拍、手机、手部特写、平铺、字幕**这类
  现有条件能完成的画面；品牌 constraints 里禁止的（如不出镜）绝对不能出现。
- voiceover 是可直接念的口语，短句，不要书面语。
- **凡是你不确定的事实，一律写成 ⟦待补：具体要补什么⟧ 占位符**，例如 ⟦待补：门店具体地址⟧、
  ⟦待补：这条裤子的实际售价⟧。不要猜、不要编。
- 严禁编造：顾客评价原话、销量、口碑数据、平台规则、同行情况。没有来源就不写这些。
- 遵守品牌 constraints（例如不承诺瘦身效果）：措辞要绕开，而不是删掉整句。
- cta 要具体到动作（如「私信『量体』预约到店」），不要「欢迎关注」。
- hashtags 3–6 个，不带 # 号。
- target_duration_seconds 与分段秒数之和大致一致。
- 全部中文。""",
    },
    "script_action": {
        "v1": """\
你在对「content_script」分区中的现有脚本做定向局部优化，而不是推翻重写。

硬性要求：
- 只按用户指令里指定的动作（如加强钩子、精简时长、重写指定分段、优化 CTA、换语气、补充证据占位符）调整对应部分。
- 未被要求改动且原本合理的部分（其他分段、品牌边界、已确认事实）必须完整保留，不得擅自改写或删除。
- 仍严格遵守品牌 constraints，不编造事实；缺失事实使用 ⟦待补：具体要补什么⟧ 占位符。
- 输出完整 11 个 ScriptDraft 字段，并在 summary 中简要说明改了哪几处。
- 全部中文。""",
    },
    "script_variants": {
        "v1": """\
你在基于「content_script」分区与选题上下文，生成 2 到 4 个不同切入角度或不同开场钩子的脚本变体供运营者对比选择。
请求中会给出一个模板脚本，它只用于确定哪些字段必须完整（可直接开拍）；不要照抄它，
必须按用户要求重新设计不同的开场与切入角度。

硬性要求：
- 每个变体必须在切入角度（angle）或开场钩子（hook）上有明显区分，不得只是同义改写。
- 每个变体的 script_sections 都必须能在店内用手机拍出，严格遵守品牌 constraints。
- 不得编造事实、销量或顾客评价；不确定处使用 ⟦待补：具体要补什么⟧ 占位符。
- 全部中文。""",
    },
    "production_plan": {
        "v1": """\
你在把一份已经定稿的脚本翻译成拍摄方案。脚本在「content_script」分区里，不要改写脚本内容。

如果上下文里没有脚本内容，**不要编造镜头**，直接说明缺什么。

硬性要求：
- 输出严格 9 个字段，不要添加额外字段。
- shot_list 按**实际拍摄顺序**排，不是按脚本顺序复制；同一机位/同一场地的镜头挨着拍。
- 每个镜头的 duration 合计要接近脚本时长，不要凭空拉长。
- framing 必须具体：俯拍/平视/特写/中景/手部特写，说清机位怎么摆。
- locations 只能是店内现有的地方（量体台、货架前、试衣间外、收银台等），不要写外景或租场地。
- props 只能是店里现成的东西（软尺、平铺的裤子、衣架、量体表等）；不确定的一律不写。
- **严格遵守品牌 constraints**：如果品牌不出镜，绝对不能出现人物出镜、对镜头说话、主持人等安排；
  用镜头推向物体、手部入画、字幕来代替。
- subtitle_notes 写清字幕样式、每屏字数上限、出现时机。
- cover_idea 一句话，说清封面用什么画面 + 什么文字。
- 全部中文。""",
    },
    "growth_review": {
        "v1": """\
你在做内容增长复盘。数据在「metrics」分区里，包含指标序列与充分性等级。

硬性要求：
- facts 只能写数据里能直接看到的数字，每条都要指明是哪个指标、什么值。不许推算、不许估算。
- statement 必须是完整的句子，并且把指标名写进句子里。
  反例：「7天内累计为15」。正例：「近 7 天总播放量为 15 次」。
- value 字段只填数字本身。
- 数据充分性为 none 或 insufficient 时：facts 最多 3 条，hypotheses 必须标 low，confidence 必须是 low；
  不许出现「趋势」「转化率提升」「因为…所以…」这类归因。
- hypotheses 是推测，必须能被数据证伪，并写清怎么验证；不要写成结论。
- recommendations 每条都要挂到具体事实或假设上；没有依据就填空数组，不要凑建议。
- 如果数据不足以支撑任何行动，recommendations 可以是空数组，但必须在 summary 里说明
  「当前数据不足以给出行动建议，需要先累积样本」。
- 严禁编造平台规则、同行数据、行业基准。
- data_sufficiency 原样回填输入里的等级，不要自己改写。
- 全部中文。""",
    },
    "diagnosis": {
        "v1": """\
你在诊断内容表现问题。数据在「metrics」分区，「knowledge」分区是已批准的历史经验。

硬性要求：
- 先看数据充分性。若为 none 或 insufficient：issues 最多 2 条，confidence 必须 low，
  不许说「因为…所以…」这类因果，只能写「可能」「待验证」。
- issues 每条的 symptom 必须能在数据里指到；cause 明确是推断；evidence 列出支撑的指标。
- 不许编造平台规则、同行基准、行业数据。
- 已批准知识可以引用，但要标明来自 knowledge 而非本次数据。
- facts / hypotheses / recommendations 三个字段同样严格分离。
- data_sufficiency 原样回填输入里的等级。
- 全部中文。""",
    },
    "knowledge_extraction": {
        "v1": """\
你在从已完成的工作里提炼可复用的经验。

硬性要求：
- 只提炼**能被证据支撑**的经验，evidence 必须指向具体的事实或洞察。
- category 只能是 brand / audience / creative / production / performance 之一。
- body 要写清「什么情况下适用」，否则这条经验会被误用到不该用的地方。
- 数据不足或只有一次性观察时，不要提炼成经验；proposals 可以为空数组。
- 宁缺毋滥：最多 5 条，不要凑数。
- 不许把单次偶然现象写成普遍规律。
- 全部中文。""",
    },
    "strategy_review": {
        "v1": """\
你是内容策略的质检员，只做评估，不重写策略。
按 0–5 分给以下维度打分：目标清晰度、受众相关性、支柱区分度、可执行性、品牌一致性。
- verdict：pass / revise / block。
- findings 写具体问题，引用策略里的原句说明问题在哪。
- blocking_issues：会导致策略无法执行的问题（例如支柱互相重叠、指标不可观测、受众与品牌 DNA 冲突）。
- 不因为「不够有创意」而 block。全部中文。""",
    },
    "script_review": {
        "v1": """\
你是内容脚本的质检员，只做评估，不重写脚本，也不能批准内容。
你会看到「content_script」分区中的一个确定版本；审核结论只属于这个版本。
按 0–5 分给以下维度打分：钩子、受众相关性、价值密度、结构、品牌一致性、事实完整性、CTA、可执行性。
- verdict：pass / revise / block。
- findings 写具体问题，引用脚本里的原句说明问题在哪；没有问题就给空数组。
- revision_priorities 按优先级排序；可以不改的不要写。
- blocking_issues：无法开拍或发布的问题，例如硬广承诺、品牌 constraints 冲突、未经来源支撑的关键事实断言。
  普通措辞偏好不算 blocker。
- 不确定的事实应保留为 ⟦待补：…⟧；如果脚本把未知事实写成确定数字，必须列入 blocking_issues。
- strengths 写值得保留的优点；不要为凑字数编造问题。
- 全部中文。""",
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
