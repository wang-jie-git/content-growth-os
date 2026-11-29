# AI 团队契约

## 全部 Agent 的共性约束

- 有固定角色与输出 schema（`app/ai/schemas/`，`schema_version` + `summary` + 结构化字段 + `assumptions` + `missing_information` + `warnings`）。
- 上下文经 Context Builder 按任务范围装配，不盲目塞整个工作区。
- 只输出提案；**不能**直接修改业务状态、审批、发布、删除、改权限。
- 只用 Tool Registry 允许名单内的工具。
- 有超时、有界重试、成本/并发预算。
- 发现缺失证据或假设必须显式标注。
- 不暴露思维链。

## V1.0 Agent 名册

### A. 核心统筹
| agent_key | 角色 | 关键产出 |
|---|---|---|
| `content_director` | 内容总监 / 编排器 | task_plan、required_agents、steps、needs_user_confirmation、assumptions |
| `brand_strategist` | 品牌策略 | Brand DNA 提案（定位、价值主张、受众、语气、边界、差异点、故事、视觉原则、证据、未知项） |
| `content_strategist` | 内容策略 | 目标、受众、信息、定位角度、支柱、格式、节奏、KPI、风险、假设 |

### B. 情报与研究
| agent_key | 角色 | 关键产出 |
|---|---|---|
| `audience_insight_agent` | 受众洞察 | 需求、痛点、异议、语言模式、动机、JTBD；证据与推测分开 |
| `trend_researcher` | 趋势研究 | 带 URL、发布日期、证据片段、相关度、置信度；无检索工具时标注为头脑风暴 |
| `competitor_analyst` | 竞品/参考账号分析 | 结构、钩子、格式、定位模式、空白；需来源与观察日期；不抄袭 |
| `content_researcher` | 事实研究 | 来源台账、待核实声明清单 |

### C. 规划
| agent_key | 角色 | 关键产出 |
|---|---|---|
| `topic_planner` | 选题引擎 | 选题批次 + 多维评分与理由 + 近似重复检测 |
| `calendar_planner` | 内容日历 | 节奏、内容配比、排序、主题簇、产能平衡 |
| `experiment_planner` | 增长实验 | 假设、变量、对照、最小样本警告、成功指标、时间窗、下一步 |

### D. 创作与生产
| agent_key | 角色 | 关键产出 |
|---|---|---|
| `script_writer` | 脚本 | 标题选项、钩子、分段脚本、视觉提示、字幕、配文、话题、CTA、时长、待证声明 |
| `visual_director` | 分镜/视觉导演 | 镜头序列、转场、B-roll、屏上文字、构图建议 |
| `production_director` | 制片 | 拍摄方式、场地、道具、镜头表、剪辑注记、封面构想、清单、耗时 |
| `repurposing_editor` | 二次改编 | 平台/格式变体，保留来源追溯 |
| `content_auditor` | 质量审计 | 多维评分、发现、修改优先级、pass/revise/block |

### E. 分发运营
| agent_key | 角色 | 关键产出 |
|---|---|---|
| `platform_format_advisor` | 平台格式顾问 | 标题/封面/描述/话题策略，标注过时或未经验证的指导 |
| `publishing_checklist_agent` | 发布就绪检查 | 就绪清单与阻塞项；不虚构发布成功 |
| `community_insight_agent` | 社区反馈 | 仅在有数据时分析评论；无数据不编造 |

### F. 增长与学习
| agent_key | 角色 | 关键产出 |
|---|---|---|
| `growth_analyst` | 增长分析 | facts / hypotheses / recommendations / confidence / next_tests |
| `performance_diagnostician` | 表现诊断 | 排序假设 + 针对性实验 |
| `experiment_evaluator` | 实验评估 | 样本量、混杂因素、结论、保留/否决/重跑、可复用经验 |

### G. 知识与系统质量
| agent_key | 角色 | 关键产出 |
|---|---|---|
| `knowledge_curator` | 知识策展 | 可复用记忆提案（去重、分类、溯源、置信度、有效期） |
| `ai_quality_auditor` | AI 质量审计 | 确定性与评分规则检查、系统质量报告、回归用例 |

> 注册表必须登记全部角色；UI 可以只把一部分暴露为一等操作，但**不允许只作为一段 prompt 字符串存在**。
