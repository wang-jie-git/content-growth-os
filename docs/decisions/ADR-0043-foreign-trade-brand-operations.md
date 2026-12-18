# ADR-0043：内贸/外贸双模式品牌运营与 Workbench 只读边界

- 状态：Accepted
- 日期：2026-12-18
- 影响范围：项目设定、平台枚举、AI 语言规则、连接器白名单、外贸品牌运营
- 相关文档：`docs/product/mvp-scope.md`、`docs/architecture/api-contract.md`、`docs/architecture/data-model.md`

## 背景

CGOS 原先只按国内内容平台和简体中文设计。外贸品牌运营需要同一套 Brand DNA、策略、选题、脚本、审核、日历、资产、发布准备与复盘流程，同时支持 TikTok、Facebook、YouTube、Instagram、Reddit、LinkedIn 与独立站，面向亚洲、非洲、拉丁美洲与中东买家。

CGOS 与智能外贸工作台的分工不变：

- 智能外贸工作台：客户、询盘、报价、订单、审批、外发执行与归因；Workbench 审批是权威。
- CGOS：品牌事实、内容策略与生产、审核、日历、资产、发布准备和复盘。
- 共用概念：一个产品线映射一个 `brand`；不共用数据库、登录或审批状态。
- Workbench 只读能力作为外部连接器接入；不得从 CGOS 自动派任务、审批、安装技能或发布。

## 决策

1. **双模式并存**：保留国内平台与默认简体中文；新增外贸平台 canonical code：`tiktok`、`facebook`、`youtube`、`instagram`、`reddit`、`linkedin`、`website`。无真实连接器时发布准备仍必须 `blocked/no_connector`，不得伪装成功。
2. **项目显示字段**：`content_projects` 新增可空列 `market`、`locale`、`buyer_type`。老项目为空时保持原有中文国内行为，不做数据回填猜测。值由后端 allowlist 校验并以迁移落地。
3. **上下文优先**：策略、选题和脚本上下文携带上述字段；prompt 默认简体中文，当项目提供 `locale` 或外贸 `market` 时按目标语言/本地语言输出，并要求本地化单位、货币、日期与文化/宗教敏感性；认证、销量、评价、年限、价格一律不得编造。
4. **连接器白名单**：新增 `smart_trade_workbench`（`kind=mcp`、`read_only=true`、默认关闭）。只允许 `wb_state`、`wb_skills_list`、`wb_skill_preview`、`wb_skill_run`；明确禁止 `dispatch_task`、`propose_action`、`wb_skill_install` 与 `*`。发请求前拒绝 forbidden tool，错误必须诚实映射为失败。
5. **Workbench 身份**：在 Workbench `config/mcp-clients.json` 新增 `cgos` 客户端，仅绑定上述四个只读工具；token 值只存 `data/auth/mcp-tokens.json`（0600），不入仓库。
6. **人工审批与非自动发布**：AI 只提案；内容导入 Workbench 必须为 `source=import,status=draft`，审批和发布归属 Workbench；CGOS 不自动发布、不自主审批。
7. **品牌事实人工入口**：外贸 Brand DNA 依赖 `brands.facts`，在品牌详情页提供「品牌事实」页签人工维护真实卖点、认证、主要市场、典型买家、价格/MOQ 口径、证据来源、禁区与备注。AI 只读取这些事实起草，不得补造认证、销量、评价、年限、价格或客户反馈。该页签调用已存在的 `PATCH /brands/{id}` 合并写入，空值以 `null` 删除对应键且保留其他自定义键；创建品牌时 `POST /brands` 也接受人工确认过的 `facts` 初值。Workbench 品牌来源只能映射为「事实草稿」并默认留空真实性字段，必须人工确认后才写入。以上都不新增迁移、不引入自动批准。
8. **平台格式按目标平台生成**：`platform_format@v2` 按 TikTok、Facebook、YouTube、Instagram、Reddit、LinkedIn、网站和国内平台给出不同表达结构提案。平台细节只作为表达建议，不代表推荐算法、流量池、审核机制或禁词清单事实；未核实规则必须写作「未核实」并提示用户核对后台或官方文档。输出仍是人工审批前提案，不得声称自动发布或发布成功。旧任务保留其记录的 `v1` 版本，不被追溯改写。
9. **生成阶段使用人工确认事实**：`brand_dna_generate@v2` 将外部工作台原始字段明确降级为线索；模型只能使用人工确认的品牌事实和用户明确陈述，不能把工作台描述、市场、语言、渠道或策略信息反向补造成认证、销量、评价、年限、价格、客户画像或已验证卖点。脚本生成任务继续通过 Context Builder 读取 `brands.facts` 与已批准 Brand DNA，执行前后都不触发 Workbench 写入。端到端测试覆盖「工作台来源事实人工确认 → 品牌 DNA 批准 → 外贸项目/策略批准 → 脚本生成计划人工批准 → 脚本版本落库」链路，并验证任务快照确实携带这些事实。

## 明确不做

- 不新增 Workbench 写入工具给 CGOS。
- 不把 Workbench 数据库或认证合入 CGOS。
- 不把国内平台替换为外贸平台；不破坏现有项目和测试。
- 不在无连接器时创建假回执、假发送状态或假平台数据。

## 后果

- 旧项目、默认简体中文和国内流程保持兼容；外贸项目可通过结构化字段驱动本地化内容。
- 外贸平台可以进入发布准备并被诚实标记为无连接器阻塞。
- Workbench 只读接入可审计、可撤销，且无法通过 MCP 越过人工审批。
