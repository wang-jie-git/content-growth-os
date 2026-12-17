# 任务状态

状态取值：`TODO` / `IN_PROGRESS` / `DONE (verified <日期>)` / `BLOCKED`。
只有当验收标准有证据（测试输出、截图、命令回显）时才可标记 DONE。

## Phase 0 — 仓库、宪法与本地环境
| # | 任务 | 状态 |
|---|---|---|
| 0.1 | 独立仓库初始化（不依赖 ONE） | DONE (2026-11-29) |
| 0.2 | 宪法/架构/路线图/任务/AI 团队/工作流文档 | DONE (2026-11-29) |
| 0.3 | monorepo 布局（apps/web + apps/api） | DONE (2026-11-29) |
| 0.4 | .env.example / .gitignore / Makefile / docker-compose | DONE (2026-11-29) |
| 0.5 | lint / test / typecheck 命令 | DONE (2026-11-29) |
| 0.6 | PostgreSQL + Redis 独立容器 | DONE (2026-11-29) |
| 0.7 | 健康检查 `/healthz` | DONE (2026-11-29) |

## Phase 1 — 平台地基 + AI 运行时地基
| # | 任务 | 状态 |
|---|---|---|
| 1.1 | FastAPI 工厂、配置、结构化日志、统一错误格式 | DONE (2026-11-29) |
| 1.2 | SQLAlchemy 2 + Alembic 初始迁移（14 表） | DONE (2026-11-29) |
| 1.3 | 注册/登录/刷新轮换/登出 + Argon2id | DONE (2026-11-29) |
| 1.4 | 工作区与成员、workspace 作用域依赖 | DONE (2026-11-29) |
| 1.5 | 审计事件（workspace 创建/修改、状态转移） | DONE (2026-11-29) |
| 1.6 | Provider Adapter（OpenAI 兼容）+ 模型路由层 | DONE (2026-11-29) |
| 1.7 | Agent Registry（2 个可执行 Agent，23 个角色契约在 AI_TEAM.md） | DONE (2026-11-29) |
| 1.8 | Tool Registry + 策略门（拒绝默认） | DONE (2026-11-29) |
| 1.9 | 规范任务模型 agent_tasks / runs / events / usage | DONE (2026-11-29) |
| 1.10 | Context Builder（分区 + 优先级 + 快照） | DONE (2026-11-29) |
| 1.11 | 任务运行器：schema 校验 + 一次修复 + 重试 + 取消 | DONE (2026-11-29) |
| 1.12 | 前端：登录/工作台/AI 团队/任务详情/设置 | DONE (2026-11-29) |
| 1.13 | 真实 provider 端到端验证（agnes-3.0-flash） | DONE (2026-11-29) |

## Phase 2 — 品牌中心 + 品牌 Agent
| # | 任务 | 状态 |
|---|---|---|
| 2.1 | brands / brand_profiles / brand_interviews 模型与迁移 | DONE (2026-11-29) |
| 2.2 | 品牌访谈（8 问，可跳过）+ Brand Strategist DNA 生成任务 | DONE (2026-11-29) |
| 2.3 | 版本化、单正式版不变量、恢复=新版本、逐段 diff | DONE (2026-11-29) |
| 2.4 | 品牌中心 UI（列表 / 资料 / 访谈 / DNA 编辑 / 版本 / 上下文预览） | DONE (2026-11-29) |
| 2.5 | 工作流 A 验收（真实模型端到端） | DONE (2026-11-29) |
| 2.6 | Context Builder 正式接入 brand 分区（非仅指令拼装） | DONE (2026-11-29) |
| 2.7 | Agent 产出 → 领域工件落库（artifact sink） | DONE (2026-11-29) |
| 2.8 | 修复 provider 严格 schema 导致的静默空值缺陷 | DONE (2026-11-29) |

## Phase 3 — 项目与策略 + 研究 Agent
| # | 任务 | 状态 |
|---|---|---|
| 3.1 | content_projects / project_strategies / content_pillars 迁移 | DONE (2026-11-29) |
| 3.2 | Content Strategist 策略生成（引用该品牌正式 DNA） | DONE (2026-11-29) |
| 3.3 | 有界任务图（agent_task_plans / nodes / approvals） | DONE (2026-11-29) |
| 3.4 | 项目详情 UI（概览 / 策略 / 支柱 / 执行计划） | DONE (2026-11-29) |
| 3.5 | 工作流 B 验收（真实模型三 Agent 编排） | DONE (2026-11-29) |
| 3.6 | 跨工件确定性校验（受众一致/合规词/指标可观测/支柱重叠） | DONE (2026-11-29) |
| 3.7 | 无检索工具时步骤"跳过并说明"而非伪造研究 | DONE (2026-11-29) |
| 3.8 | 计划心跳 + 停滞自动重驱（防永久挂起） | DONE (2026-11-29) |
| 3.9 | 接本机 wigolo 检索 + 相关度护栏 + 断言核对（ADR-0003） | DONE (2026-11-29) |
| 3.10 | 接入 Tavily（默认 provider）+ 查询模板实测定型 + 引用校验 + 来源台账 | DONE (2026-11-29) |
| 3.11 | demo_adapter 回放模式（零成本演示整条链路） | DONE (2026-11-29) |

## Phase 4 — 选题引擎 + 情报
| # | 任务 | 状态 |
|---|---|---|
| 4.1 | topics / topic_batches 表与状态机（idea → selected → converted） | DONE (2026-11-29) |
| 4.2 | Topic Planner 批量选题 + 五维加权评分 + 指纹去重 | DONE (2026-11-29) |
| 4.3 | 多样性体检：支柱覆盖 / 格式分布 / 重复对 / **钩子形态同质化** | DONE (2026-11-29) |
| 4.4 | 选题池 UI（筛选 / 评分调整 / 选中 / 淘汰 / 转内容 / 追踪） | DONE (2026-11-29) |
| 4.5 | 工作流 C（检索 → 选题）落地 | DONE (2026-11-29) |
| 4.6 | Trend Researcher / Competitor Analyst 独立 Agent | TODO |
| 4.7 | Calendar Planner 排期建议（补 `schedule` 上下文段：真实负载 + 积压 + 产能显式未知） | DONE (2026-12-17) |

## Phase 5 — 内容工作室
| # | 任务 | 状态 |
|---|---|---|
| 5.1 | contents / content_versions 表与内容状态机 | DONE (2026-11-29) |
| 5.2 | 选题 → 内容（自动置 converted，种子版本 v1） | DONE (2026-11-29) |
| 5.3 | Script Writer 结构化脚本（蓝图 11 字段） | DONE (2026-11-29) |
| 5.4 | 占位符与断言核对（待补事实可见、无来源不装权威） | DONE (2026-11-29) |
| 5.5 | 内容编辑器 UI + 版本对比（逐版 diff） | DONE (2026-11-29) |
| 5.6 | 工作流 D（写脚本，人工批准后执行） | DONE (2026-11-29) |
| 5.7 | 分镜 / 拍摄清单（production plan） | TODO (Phase 6) |
| 5.8 | 多平台改写（Repurposing） | TODO |

## Phase 6 — 生产与批量
| # | 任务 | 状态 |
|---|---|---|
| 6.1 | production_plans / production_checklist_items 表与迁移（蓝图 §7.12/§7.13） | DONE (2026-11-29) |
| 6.2 | Production Director：脚本 → 拍摄方案（9 字段 + 6 字段镜头） | DONE (2026-11-29) |
| 6.3 | 清单自动派生 + 可勾选（场地/道具/镜头/空镜/封面） | DONE (2026-11-29) |
| 6.4 | 完整性闸门 + 品牌边界冲突检测 | DONE (2026-11-29) |
| 6.5 | 拍摄方案 UI（镜头清单 / 场地道具 / 清单勾选） | DONE (2026-11-29) |
| 6.6 | 工作流 E | DONE (2026-11-29) |
| 6.7 | 批量拍摄场次编组 | TODO |
| 6.8 | 清单打印 / 导出 | TODO |

## Phase 7 — 日历 / 资产 / 发布准备
| # | 任务 | 状态 |
|---|---|---|
| 7.1 | assets / publishing_records / content_metrics（蓝图 §7.14–7.16） | DONE (2026-11-29) |
| 7.2 | 存储抽象：local 后端 + 签名上传/下载 URL + 路径越界防护 | DONE (2026-11-29) |
| 7.3 | 发布准备确定性检查（8 项，不做 AI 判断） | DONE (2026-11-29) |
| 7.4 | 手工发布记录（拒绝无凭据的「已发布」） | DONE (2026-11-29) |
| 7.5 | 日历 API + 月视图（拍摄/计划发布/实际发布三态分开） | DONE (2026-11-29) |
| 7.6 | 资产中心 UI（上传/筛选） | DONE (2026-11-29) |
| 7.7 | Platform Advisor / Publishing Readiness Agent 作为独立 Agent | TODO |

## Phase 8 — 指标与增长复盘
| # | 任务 | 状态 |
|---|---|---|
| 8.1 | insights / reviews 表与迁移（蓝图 §7.19/§7.20） | DONE (2026-11-29) |
| 8.2 | 指标导入（xlsx/csv 解析 + 预览 + 人工确认） | DONE (2026-11-29) |
| 8.3 | 数据充分性分级与异常检测 | DONE (2026-11-29) |
| 8.4 | 分析聚合接口（series / totals / sufficiency） | DONE (2026-11-29) |
| 8.5 | Growth Analyst（事实/假设/建议严格分离） | DONE (2026-11-29) |
| 8.6 | 洞察 accept / dismiss / apply（人工） | DONE (2026-11-29) |
| 8.7 | 分析 UI（指标导入、趋势、洞察列表） | DONE (2026-11-29) |
| 8.8 | Diagnostician（复用 insights，无新表） | DONE (2026-11-29) |
| 8.9 | knowledge_items + 三层作用域 + 批准门禁（ADR-0005） | DONE (2026-11-29) |
| 8.10 | Knowledge Curator（产出默认 proposed） | DONE (2026-11-29) |
| 8.11 | 经验库 UI | DONE (2026-11-29) |
| 8.12 | Experiment Planner（需先定数据模型，待 ADR-0006） | TODO |

## Phase 9 — 生产就绪（DONE，Gate D 待用户验证）
| # | 任务 | 状态 |
|---|---|---|
| P9-1 | AI 质量评测（10 个真实缺陷） | DONE |
| P9-2 | Agent/任务可靠性（并发、孤儿、取消、重试） | DONE |
| P9-3 | 知识库与上下文安全（端到端验证 prompt） | DONE |
| P9-4 | 安全与权限（14 项探测） | DONE |
| P9-5 | 性能与异常恢复（索引、健康检查） | DONE |
| P9-6 | UI 全流程（真实浏览器走查） | DONE |
| P9-7 | 备份、恢复与部署（删库演练） | DONE |
| P9-8 | Pilot 数据（远山如 30 天，30 条选题） | DONE |
| P9-9 | 发布评审（Gate A/B/C 通过，D 待验证） | DONE |

## Phase 10
见 `docs/product/mvp-scope.md`，按顺序逐段展开。

## 架构加固 — LEPS 红线补齐（ADR-0042）
跨 Phase 的存量加固。对照 LEPS v1.9 十三条红线，只补 CGOS 真实缺口，不改运行时形态。
优先级口径：P0 = 现在已经会痛；P3 = 有真实攻击面时才痛。

### P0 — 红线 12「外部变化未核对，过期内容不得发出」
| # | 任务 | 状态 |
|---|---|---|
| L12-1 | 外部事实变更事件模型（品牌 DNA 改版 / 平台规则更新 / 参考账号数据变更） | DONE (2026-12-17) |
| L12-2 | 沿引用链标记受影响对象 `needs_recheck`，记录「由哪一次变更触发」 | DONE (2026-12-17) |
| L12-3 | 审批与发布两处硬拦：未核对不得进 canonical、不得发出 | DONE (2026-12-17) |
| L12-4 | 核对留依据 + 禁止一键全清 + 旧标记不物理删除可回溯 | DONE (2026-12-17) |
| L12-5 | 前端 stale 徽标与核对入口（审批台 / 内容列表 / 日历） | DONE (2026-12-17) |

### P1 — 红线 13「配置先校验后生效」+ 红线 2「唯一写入口」
> 红线 13 已按 ADR-0042「实测修正」收窄：写入校验已存在（Pydantic + 部署上限对照），
> 真实缺口只有「版本标记 / 未知版本拒绝 / 可回放快照」。不要新建校验层。
| # | 任务 | 状态 |
|---|---|---|
| L13-1 | 受管对象（工作区 AI 设置）带 `schema_version`；未知版本拒绝静默解读 | DONE (2026-12-17) |
| L13-2 | 加载前校验 + 快照；校验不过拒绝覆盖当前生效状态 | TODO |
| L13-3 | 故障回落最后一份通过校验的快照，不静默用默认值 | TODO |
| L2-1 | `expected_version`（并发覆盖检测）：草稿策略 + 草稿品牌 DNA 两处 | DONE (2026-12-17) |
| L2-2 | 单事务原子性；冲突返回显式 `409` 而非静默覆盖 | DONE (2026-12-17) |
| L2-3 | 范围决策：只做原地修改的两处，追加式写入不加版本校验 | DONE (2026-12-17) |
| L2-4 | `op_id` / `op_fingerprint` 幂等键 | **不做**（理由见 `docs/task-plans/L2-write-entry-tradeoff.md`） |
| L2-5 | 统一写入口 dispatcher | **不做**（同上；出现自动重试或第二条写入来源时再评估） |

### P2 — V1.1 连接器开工前必须补（红线 7 / 红线 8）
| # | 任务 | 状态 |
|---|---|---|
| L7-1 | per-连接器开关（`settings.connectors.<key>.enabled`，默认关闭） | DONE (2026-12-17) |
| L7-2 | 全局紧急停止（部署级 `CONNECTORS_KILL_SWITCH`，不依赖数据库） | DONE (2026-12-17) |
| L7-3 | 连接器通用熔断器（`domains/connectors/policy.py`）；搜索保留自有熔断待迁移 | DONE (2026-12-17) |
| L8-1 | 三级额度 `per_call` / `per_agent_day` / `global_day` | DONE (2026-12-17) |
| L8-2 | 超限返回明确拦截（`AI_BUDGET_*_LIMIT`），不做无限重试 | DONE (2026-12-17) |
| L7-4 | 把 `web_search` 现有 `_Circuit` 迁到通用熔断器（需 workspace 上下文） | TODO |
| L7-5 | 人接管后自动动作让位（尚未有自动对外动作，随第一个写连接器实现） | TODO |

### 连接器第二步：只读适配层（2026-12-17 完成）
| # | 任务 | 状态 |
|---|---|---|
| C1 | 统一返回结构 `{ok, data, error_kind, message, source_url, fetched_at}`，四种失败类别 | DONE |
| C2 | 天气适配器（Open-Meteo，无需 key，需坐标） | DONE |
| C3 | 汇率适配器（open.er-api.com，无需 key，货币白名单防 RMB 类笔误） | DONE |
| C4 | `runner.run()` 守卫先行 + 结果反馈熔断器 | DONE |
| C5 | API：`GET /connectors`、`PUT /connectors/{key}`（admin）、`POST /connectors/{key}/try`（editor+） | DONE |
| C6 | 真实联网验证：上海 6.0℃/湿度 63%；CNY→USD 0.14899 | DONE |
| C7 | 配置页：手填 API 地址 / API Key（加密存储，只回 `has_api_key`）/ 启用开关 / 试跑 | DONE |
| C8 | 位置获取：城市名 → 候选列表（不让系统猜）、浏览器定位、手填坐标 | DONE |
| C9 | 加密凭据表 `connector_secrets`（复用 ADR-0036 部署密钥） | DONE |
| C10 | 逐日预报适配器（7 天上限）+ `GET /connectors/weather/forecast` | DONE |
| C11 | 日历「未来 7 天 · 外景参考」：规则显式（降水≥50% 或大雨/雷暴→不宜；30–50%→谨慎） | DONE |
| C12 | 真实验证：杭州 12-17~19 降水 96–100% → 不宜；12-20 起 → 可拍 | DONE |

### P3 — 接外部连接器时（红线 6 输入侧）
| # | 任务 | 状态 |
|---|---|---|
| L6-1 | 外部文本（评论/标题/上传文件）显式标记为待分析数据，不得作为指令执行 | TODO |
| L6-2 | 外部文本不得触发高权限工具或改写系统规则/知识库 | TODO |

### 已满足，不回改
红线 1（单一事实源）、4（审批门禁）、5（三态可区分）、10（记忆只沉淀）。
详见 `docs/decisions/ADR-0042-leps-redline-adoption.md`「已满足」表。
