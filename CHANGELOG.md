# Changelog

## [1.0.0-rc14] — 2026-12-03

### Added — 资产中心预览与浏览模式
- 资产中心为图片、视频、音频和文档增加预览弹窗。
- 增加缩略图和卡片/列表两种浏览模式，默认使用紧凑列表。
- 卡片模式的操作改为半透明工具条和图标按钮，减少大面积按钮占用。

## [1.0.0-rc13] — 2026-12-03

### Changed — 界面中文化
- 将用户可见的 Agent、Skill、Provider、分段标签、token、角色说明等文案统一为中文。
- 脚本分段、角色、状态、API 字段与机器键保持英文原值，不影响前后端契约与系统稳定性。
- 修正本地 AI 动作与技能界面的中文显示细节。

## [1.0.0-rc12] — 2026-12-03

### Added — 版本信息与升级基线
- 新增根目录 `VERSION`，统一 API / Web / Docker 构建版本。
- `/healthz` 与「设置 → 系统状态」显示 API 与前端版本。
- 新增 `docs/runbooks/upgrade.md`，明确发布、升级、回滚与版本规则。
- 新增 `make version`，便于本地核对仓库、API 与前端版本。

## [1.0.0-rc11] — 2026-12-01

### Added — 蓝图对照审计与使用帮助
- `docs/BLUEPRINT-AUDIT-2026-12.md`：逐节对照蓝图，每一条结论来自实际命令输出。
- `docs/USER-GUIDE.md`：按真实操作顺序写，包含常见问题和当前已知缺口。
- `docs/decisions/ADR-0007-non-blueprint-tables.md`：登记 8 张此前未登记的表，
  解决宪法 §4 的合规缺口。

### Fixed — 分页参数完全未生效（High）
蓝图 §9 要求 `limit` 默认 20、最大 100。实测 `limit=2` 返回 **30 条**，
`limit=500` 返回 200——参数被忽略，且 `total` 用的是本页条数而非总数。

数据量小时看不出来；项目积累几百条选题时会一次拉全量。

新增 `app/api/pagination.py` 共享依赖，topics 接口接入，`total` 改为独立精确计数。
验证：`limit=5 → total=30 next=5`；`limit=500 → 422`。

### 审计结论
- 页面导航 ✅ 完整
- 状态机 ✅ 三套与蓝图逐条一致
- AI 不越权 ✅ 确认不直接改状态
- API 契约 ⚠️ 6 项功能缺失，集中在内容编辑精细化与分析概览

## [1.0.0-rc10] — 2026-11-30

### Fixed — 次要文字看不清楚（可读性）
实测深色下 `ink-500` 作为文字时对比度只有 **2.22**（WCAG AA 要求 4.5）。
根源是**同一组 token 既做边框又做文字**：边框要轻、文字要清，两者需求相反，
共用一套值注定有一边不对。

- 新增专用文字色 `fg-muted`（深色 `#8b93a1` / 浅色 `#6b655c`）与 `fg-faint`。
- 替换 201 处 `text-ink-500` / `text-ink-600` 为文字色；**86 处边框保持原样**。
- 实测对比度：深色 **2.22 → 6.28**；浅色 **5.34**。均超过 4.5。

## [1.0.0-rc9] — 2026-11-30

### Fixed — 脚本摘要把内容读丢了（High）
摘要组件读的是 `text` / `duration`，而 `ScriptDraft` schema 里的字段是
`voiceover` / `seconds`。**每一段都被渲染成 "hook ()："，实际内容全部丢失**——
数据一直在库里，只是没显示出来。

现按真实字段渲染：分段名 + 秒数 + 口播 + 画面，并给出总时长。

### Changed — 该页剩余英文
- 脚本分段：`hook / context / solution / proof / closing` → 开场钩子 / 情境铺陈 /
  解决方案 / 效果证明 / 收尾引导。
- 上下文装配：`product_rules / workspace / content_id / project_brief` →
  通用规则 / 工作区 / 内容标识 / 项目简报。
- 原始键保留在悬浮提示中。

### Lesson
「显示为空」和「数据为空」是两件事。这次是前者——如果只看界面就下结论，
会误判成模型输出质量问题。

## [1.0.0-rc8] — 2026-11-30

### Added — 浅色 / 深色 / 跟随系统
- 侧边栏底部新增主题切换，三态循环：跟随系统 → 浅色 → 深色。**默认跟随系统。**
- 用户手动选择后记住（localStorage），不再被系统改掉；选回「跟随系统」才恢复自动。

### 实现方式：只改 CSS 变量，不在组件里写 dark:
- 现有 token 是**按深色语境命名**的：`ink` = 背景层、`mist` = 前景层。
  浅色下不能简单反转（`ink-500` 边框会变深色、`ink-950` 底色会变白），
  否则语义全乱。`[data-theme="light"]` 按**角色**重新赋值，保持对比方向不变。
- 全站 645 处 `ink-*` / `mist-*` 用法无需改动；品牌色（ember/moss/gold）在浅底上压深以保证对比度。
- `index.html` 内联脚本在首屏绘制前写入 `data-theme`，避免刷新时闪一下深色。

### Verified
- 系统偏好为浅/深时，`auto` 分别解析为 light/dark（实测背景 `#f7f6f3` / `#0c0d10`）。
- 三态循环与 localStorage 持久化正常；刷新后保持。
- 项目详情、内容创作、AI 团队在浅色下 **0 个低对比元素**。

## [1.0.0-rc7] — 2026-11-30

### Fixed — 执行计划页的英文与信息过载
- 计划状态直接显示 `succeeded` / `awaiting_approval`，现为「已完成」「待你批准」，
  待批准的用金色标出。
- `write_script` 这类工作流键显示为「写脚本」。
- `objective` 里携带的 `内容ID：<uuid>` 是后端定位内容的标记，显示时剥掉。
- **17 个历史计划平铺成一整片**，刚生成的那个混在里面找不着。现默认只显示
  最近 4 个 + 全部待批准，其余收进「显示全部 N 个」。

### Verified
11 个页面全站扫描：**0 处残留英文**。

## [1.0.0-rc6] — 2026-11-30

### Fixed — 白色滚动条
深色界面上浏览器默认的白色滚动条是整页最亮的一处。全站此前没有滚动条样式。
现统一压暗：轨道透明、滑块用 `ink-600` 并内缩一圈，hover 时提亮。

### Changed — 「AI 会看到的品牌信息」改为可读分区
- 原来直接输出整段 JSON。但它存在的理由是让人确认「AI 拿到了什么、有没有被隐瞒」，
  JSON 能证明字段没少，却证明不了「AI 知道你的定位是什么」。
- 现按品牌 / 身份信息 / 各 DNA 段落 / AI 不知道的部分 / 访谈 / 事实分区展示。
- **空段落明确写「AI 不知道」**，比一串 `null` 有用。
- 原始 JSON 保留在「查看原始数据」折叠区，「没有隐藏字段」仍可验证。

## [1.0.0-rc5] — 2026-11-30

### Changed — 剩余英文全部中文化
在 10 个页面上做了全站扫描，逐处清除直接渲染的数据库键：

| 位置 | 原来 | 现在 |
|---|---|---|
| 品牌 DNA 段落标题右侧 | `platform_preferences` `value_proposition` | 移除（与中文标题重复） |
| 身份信息子项 | `industry` `location` `main_category` `audience_scale` | 行业 / 城市 / 主营品类 / 经营规模 |
| 侧边栏用户行 | `owner` | 所有者 |
| 设置页角色 / 模型接入 | `owner` / `openai_compatible` | 所有者 / 兼容接口 |
| 内容列表摘要 | `short_video · douyin` | 短视频 · 抖音 |

扫描结果：10 个页面 **0 处残留**（仅保留模型型号 `agnes-3.0-flash`，经确认属于必要技术标识）。
原始键仍保留在 `title` 悬浮提示中。

## [1.0.0-rc4] — 2026-11-30

### Changed — 去掉界面上的装饰性英文
- 侧边栏每项下方的英文对照（`DASHBOARD` / `BRAND CENTER` / `CONTENT STUDIO`…）与中文完全同义，
  对使用者没有任何信息量，大写宽字距反而抢注意力。已全部移除，`NavItem.en` 字段一并删除。
- 10 个页面标题上方的英文小字（`Dashboard` / `Projects` / `Calendar`…）同理移除。
- 验证：10 个页面正文均无残留英文，无 JS 错误。
- 品牌区的英文（登录页 `CONTENT GROWTH OS`、侧边栏标题）保留——那是门面，进入工作区才是效率优先。

## [1.0.0-rc3] — 2026-11-30

### Added — 界面中文词表（`src/lib/labels.ts`）
- AI 团队、工作台、任务详情、执行计划图原本直接显示 `agent_key` / `task_type` /
  `status` / `event_type` 等英文标识，运营者读不懂。
- 现统一映射为中文：选题策划、脚本撰写、已完成、任务排队…
- **原始值保留在 `title` 悬浮提示里**，开发排查时仍在；未登记的键回退为原值，不会白屏。

### Added — AI 任务输出的「人话」摘要
- 任务详情页原本用 `JSON.stringify` 摊开整个对象。对运营者是噪音。
- 现按产出物类型给出摘要（生成 N 条选题、脚本 N 段、诊断 N 个问题…），
  原始 JSON 收进可折叠的「查看原始数据（技术排查用）」。

### Decision — ADR-0006 允许 AI 改写标题
- 实测改写质量更好（「新店员能否专业搭配」→「王牌导购明天离职」）。
- 约束：选题池标题不变、脚本页可编辑、来源可追溯。

## [1.0.0-rc2] — 2026-11-30

### Added — `make dev-up` / `make dev-down`
- 一条命令拉起 db + api + web，**逐项验证**而非只发命令。
- Docker 被手动退出后自动恢复；**同时重启 API**——只重启数据库不够，
  已运行的 API 连接池仍指向失效连接（这是页面报「无法连接到 15532」的真正原因）。
- 任一步失败说明是哪一环、看哪个日志。
- 实测：从零 12.5 秒；数据库中途停掉后恢复 11.6 秒；恢复后浏览器登录验证通过。

### Fixed
- `dev-up` 的后台进程未 `disown`，导致命令永不返回（占住 make 的管道）。
- `dev-down` 用 `pkill -f "vite.*--port"` 抓不到 vite（端口来自配置不在参数里），
  改为按端口占用者结束。

## [1.0.0-rc1] — 2026-11-30

### Phase 9 完成 — 生产就绪评审

Gate A / B / C 通过，Gate D 待用户实操验证。详见 `docs/P9-RELEASE-REVIEW.md`。

### Fixed — 备份清单时机错误（High）
- 恢复演练报 2/35 表不符，**数据本身完好**：清单在 `pg_dump` **之后**才写，
  期间的新写入让备份看起来损坏；且用的是 `pg_stat_user_tables.n_live_tup` 估算值。
- 现改为**从备份文件本身恢复一份副本**、用精确 `count(*)` 生成清单。
- 代价：每次备份多一次恢复动作；收益：清单描述的是文件内容，不是拍完之后的库。
- 新增 5 个测试防止回退。

### 汇总
- 本阶段共发现并修复 **15 个缺陷**（3 个 Critical），全部有复现与回归测试。
- 测试从 128 → **179**。
- 新增质量门：前后端字段契约检查（`scripts/check-api-types.py`）。

## [0.17.0] — 2026-11-29

### Added — Pilot 种子数据（远山如 30 天账号启动）
- 品牌 + 已批准 DNA（12 段）+ 项目 + 已批准策略（5 支柱）+ 30 条完整选题。
- 来源文档与取舍清单归档于 `docs/source/`。

### Fixed — 4 个真实缺陷（Pilot 过程中暴露）
- **选题池白屏**：前端仍用旧字段 `talking_points`，后端已改 `key_points`。
  新增 `scripts/check-api-types.py` 接入 `make check`，字段漂移立即失败。
- **重试标记从未被消费**：`retryable` 只被记录，`max_attempts` 形同虚设。
  现区分 `OUTPUT_EMPTY`（可重试）与 `OUTPUT_NOT_JSON`（不可重试）并做有界重试。
- **钩子形态分类器误报**：4 组关键词导致 88% 判为 plain，触发假警告。扩充为 8 类。
- **模型给钩子加标签前缀**：`反差：` / `具体场景：` 等，新增 `strip_hook_label()`。

## [0.16.0] — 2026-11-29

### Added — P9-7 备份与恢复
- `scripts/backup.sh`：pg_dump 自定义格式 + 可读性自检 + 校验清单（表清单/行数/SHA256）。
- `scripts/verify-backup.sh`：恢复到临时库逐表比对，**不碰生产库**。
- `docs/BACKUP-AND-DEPLOY.md`：灾难恢复的真实操作顺序与部署要求。

### Verified — 实际演练（非纸面流程）
- 备份 35 张表；恢复演练 35/35 一致。
- **删库 → 恢复**：数据基线逐字节一致，恢复后 `alembic check` 干净、170 测试全过。
- 从空库跑完迁移链：`agent_tasks` 索引集合与生产库完全相同。

### Fixed — 手写索引与模型不一致
- `uq_agent_tasks_workspace_idem` 只存在于迁移中，模型未声明，导致 `alembic check`
  每次都报「要删掉该索引」。现已在 `AgentTask.__table_args__` 中声明。
- 该问题在备份恢复后才暴露：恢复后的库与模型对不上，而平时既存库把报错当成了噪音。

## [0.15.0] — 2026-11-29

### Added — P9-1 AI 质量评测
- `app/tests/eval/cases.py`：10 条**来自真实失败**的缺陷目录（现象 → 根因 → 防护位置）。
- `test_phase9_ai_quality.py`：13 个评测，验证坏输出能否进入数据库。
- 防回归：防护代码被删除时测试失败（`test_every_documented_defect_has_a_guard_location`）。

### Fixed — 拍摄方案时长解析崩溃
- `_align_duration` 对模型返回的 `"5s"` / `"3 秒"` 直接 `int()` 会抛 `ValueError`，
  而它运行在归一化**之前**，绕过了 `normalize()` 里的 try/except。
- 现用防御性 `_secs()` 解析，数字与带单位字符串均可。

## [0.14.0] — 2026-11-29

### Fixed — H-3 数据库宕机时健康检查仍报 200（Phase 9）
- `/healthz` 检测到数据库不可用却返回 HTTP 200，编排探针会误判服务健康。
  现返回 **503** + `db_error`（仅异常类型名，不含连接串/密码）。
- 实测：停机 → 503 `degraded`；重启 → 200 `ok`。

### Verified — P9-3 知识库与上下文安全
- 8 项检查全部通过；**端到端**验证真实 `prompt_text` 与 `context_snapshot`：
  approved 知识进入上下文，proposed / rejected / 过期 / 兄弟品牌 均未进入。
- 新增 `test_phase9_context_security.py`（4 个测试，含审计追踪检查）。

### Verified — P9-4 安全与权限
- 14 项探测全部通过：认证、伪造 workspace、密钥泄漏、上传安全、签名校验、viewer 只读。
- 新增 `test_phase9_security.py`（9 个测试）。

### Verified — P9-5 性能与恢复
- 7 条热点查询全部走索引（执行计划验证，非字符串猜测）。
- 5 个列表接口 20–136ms；分页上限生效。

## [0.13.0] — 2026-11-29

### Fixed — M-3 取消不能真正中断模型请求（Phase 9）
- 根因：同步 `httpx.post` 无可取消句柄，取消只改数据库状态。
- 实测结论：线程轮询、`client.close()`、强制关 socket **都无法终止已发出的请求**
  （本地延迟服务器记录 `finished=1`）；只有 `asyncio` 取消 task 能真正断开连接
  （服务端 `finished=0`）。
- 改造：`openai_compatible` 的请求改用 `asyncio` + `httpx.AsyncClient`，
  每 200ms 检查取消标志并 `task.cancel()`；接口新增可选 `should_cancel`。
- `TaskCancelled` 独立于 `ProviderError`，任务标记 `cancelled` 而非 `failed`。
- **写入前最终防线**独立于 provider 能力：即使中断失败，取消后也不落库、不推进 plan。
- 新增 `cancel_capable` / `cancel_note` 能力声明，**不假装服务端已停止计费**。

### Removed
- M-2：`advance()` 中的 `and False` 死代码。

### Added
- `test_phase9_cancellation.py`：7 个基于**真实本地延迟服务器**的测试。

**未引入的状态或架构变更**：任务状态、队列、调度、业务流程均未改动。

## [0.12.0] — 2026-11-29

### Added — Phase 8 诊断与知识沉淀（ADR-0005）
- `knowledge_items`：三层作用域 `workspace / brand / project`，**继承式取用**。
  跨品牌共享落在 workspace 级——所有品牌可见，但兄弟品牌之间互不泄漏。
- **批准门禁**：AI 产出的知识默认 `proposed`，只有人批准后才进入模型上下文。
  过期知识保留记录但不注入。
- **出处必填**：AI 产出的知识必须关联 insight / review / content，没有出处直接拒绝。
- Diagnostician：症状 → 原因 → 验证方式，复用 `insights` 表，无新表。
- Knowledge Curator：从已采纳洞察提炼经验，默认项目级作用域（提升到品牌/工作区是人的动作）。
- 经验库 UI：新增、批准、拒绝、查看来源与过期状态。

### Fixed
- **模型自行改写 insight_type**：诊断产出被标成 `insufficient_data`，导致按类型查询失败。
  现在该字段由系统写入，不再出现在模型 schema 里。
- **项目查询看不到自己品牌的知识**：作用域解析只认显式传入的 brand_id，
  需从 project 反查 brand。

## [0.11.1] — 2026-11-29

### Fixed — 内容创作入口打不开
侧边栏「内容创作」指向 `/content`，实际路由是 `/contents`，而且该项被标记为
`ready: false`（不可点击）。**Phase 5 的成果全部做完却无法进入，等同于被跳过。**
现已修正路径并置为可用；另加校验确认 9 个导航项全部对应真实路由。

### Added — Phase 8 分析 UI
- `/analytics`：项目筛选、平台数据导入（先预览核对再入库）、充分性分级、每日播放条、
  增长复盘发起、洞察列表与人工 accept/dismiss/apply。
- 样本不足时趋势图下方明确标注「仅用于确认数据是否导入正确，不构成趋势判断」。

## [0.11.0] — 2026-11-29

### Added — Phase 8 指标与增长复盘
- `insights` / `reviews`（蓝图 §7.19/§7.20）。**没有自造 experiment 表**：蓝图 §7 未定义，
  实验以 `insights.recommendations` 的形式存在。
- 指标导入：平台导出（xlsx/csv）→ **预览（不落库）→ 人工确认 → 入库**。
  同平台同日期同来源重复导入会覆盖而不是重复。
- 指标解析处理真实导出里的坑：中文千分位（`12,486` 不得变成 `12.486`）、`-` 表示无数据、
  带 `%`/`s` 单位、负数点赞。
- **数据充分性分级**（none/insufficient/weak/ok）：按总播放量而非行数判断，
  决定「能不能下结论」「能不能归因」。15 次播放的数据集明确返回 insufficient。
- 异常检测：0 播放却有完播率、点赞为负、百分比越界。
- `content_metrics.publishing_record_id` 改为可空：账号级日汇总无法归属到单条内容，
  宁可留空也不错误归因。
- Growth Analyst：严格分离 facts / hypotheses / recommendations；数据不足时强制 low 置信度。
- 洞察状态 new/accepted/dismissed/applied 只能由人改变。

### Fixed
- **提示词会让 provider 返回空内容**：prompt 里使用了 `✗`/`✓` 两个符号，Agnes 直接返回空体
  （`OUTPUT_NOT_JSON`）。复现确认后改为纯文本，并加了测试禁止 prompt 出现装饰性符号。
- **事实句丢失指标名**：模型输出「7天内累计为15」——数字在、指标没了，无法核对。
  提示词要求把指标写进句子，并加了确定性检查（缺指标的记录进 warnings）。
- 指标解析把「日期」映射成 values 的键，导致 `metric_date` 变成字典、日期全部丢失。

## [0.10.0] — 2026-11-29

### Added — Phase 7 日历 / 资产 / 发布准备
- `assets` / `publishing_records` / `content_metrics`（蓝图 §7.14–§7.16）。
- 存储抽象 `app/storage/local.py`：服务端生成 key、HMAC 签名 URL、有效期校验、
  **路径越界防护**（`../../etc/passwd` 直接拒绝）、MIME 白名单、200MB 上限。
- 上传是三步式（签名 URL → PUT 字节 → 确认），与 S3 同构，换后端不动业务代码。
- **发布准备是确定性检查，不是 LLM 判断**：8 项（脚本要素/分段/占位符/审核/拍摄/素材/封面/平台），
  返回值里显式带 `publishing_supported: false`，让任何调用方都无法把"ready"误读成"已发布"。
- 手工发布记录：必须已批准或已排期，且必须填链接或备注 —— 拒绝无凭据的"已发布"。
- 日历 API + 月视图：拍摄日、计划发布、实际发布三态分开显示。
- 资产中心 UI：上传、按类型筛选。

### Fixed
- 测试里把 `+00:00` 直接拼进 URL，服务端解码成空格导致 422。现统一用 params 传递，
  并给前端 `api-client` 增加了 `params` 支持（避免同类问题在页面里重犯）。
- 存储路由原本挂在 `{workspace_id}` 前缀下，需要会话上下文才能上传；改为独立路由，
  凭签名 URL 自身鉴权。

## [0.9.0] — 2026-11-29

### Added — Phase 6 生产与拍摄方案
- `production_plans` / `production_checklist_items`（蓝图 §7.12/§7.13）。
  `plan_json` 严格 9 个字段；`shot_list[]` 按蓝图 §6 的 6 个字段（shot / duration / dialogue / visual / framing / b_roll）。
- Production Director：脚本 → 拍摄方案，按**实际拍摄顺序**排镜头。
- 清单自动从方案派生（场地 / 道具 / 镜头数 / 空镜 / 封面），可逐项勾选。
- **完整性闸门**：缺拍摄方式、镜头少于 2 个、没有画面、没有场地 → 不允许标为待拍。
- **品牌边界冲突检测**：方案里出现「出镜」而品牌写着「不出镜」时直接报错。
- 工作流 E：脚本 → 拍摄方案，人工批准后执行。

### Fixed
- **方案拿不到脚本**：`production_director` 的 context 没包含脚本，模型只能回「脚本缺失」并产出空镜头。
  现新增 `content_script` 上下文分区。
- **空方案被当成成功**：0 镜头的方案原先会落库并标记 succeeded，现在直接失败并说明原因。
- **模型把镜头字段写成 JSON 对象**：Agnes 在 `shot` 里塞了自造的
  `{shot_type, camera_movement, subject, location, note}`，界面上原样显示成 JSON。
  现拍平为可读文本，只保留蓝图定义的 6 个字段，多余键丢弃。
- **方案自报时长与镜头矛盾**：声称 55s，镜头合计 15s。现在以镜头清单为准校正并给出警告。

## [0.8.0] — 2026-11-29

### Changed — Schema 严格对齐蓝图（ADR-0004）
- `topics` 字段名改回蓝图 §7.9：`premise` / `audience_pain` / `content_goal` / `hook_idea` /
  `key_points` / `evidence_notes` / `cta` / `score` / `source_refs`；补齐此前丢失的
  `audience_pain`、`cta`、`source_refs`。
- `brand_profiles` 恢复蓝图 §7.5 的 `approved BOOLEAN`，与 `status` 始终一致。
- Brand DNA 严格为蓝图 12 个 section：`brand_name` 回归 Brand 实体、`unknowns` 移出 DNA，
  `identity` 恢复为必填 section。
- 迁移 `c6fb4fe147cd` 先搬迁数据再删除旧列，10 条选题与 13 个品牌档案全部保留。

### Fixed
- 测试里仍用旧字段名（`angle`/`hook`）导致写入被静默丢弃，现已全部改名并验证。
- 迁移脚本初版漏填新增列 `audience_pain`，NOT NULL 约束当场拦下（这正是约束该起的作用）。

## [0.7.0] — 2026-11-29

### Added — Phase 5 内容工作室
- `contents` / `content_versions` 两表与迁移；内容状态机接 `WORKFLOW.md`（11 个状态）。
- **版本只增不改**：每次编辑生成新版本并移动 `current_version_id`，旧版本永远可回溯；
  改已批准内容会退回 draft，重新走审核，不会静默改掉已批准的东西。
- 选题 → 内容：只有 `selected` 的选题能转；成功后选题变 `converted`，并生成 v1 种子版本
  （带入标题与钩子，避免从空白页开始）。
- Script Writer：按蓝图 §7.11 的 11 个字段产出结构化脚本（标题/钩子/大纲/分段/口播/字幕/文案/
  标签/CTA/备注/时长），每段必须有「画面怎么拍」。
- **占位符机制**：模型不知道的事实必须写成 `⟦待补：…⟧`，界面和就绪检查都会列出来，
  没填满的脚本一眼可见，而不是看起来像成稿。
- **断言核对**：脚本里出现「数据显示/平台规则/据统计」等表述但没有真实来源时，自动记入备注待核。
- 就绪检查（blockers / warnings）：缺分段、缺画面、缺口播、缺时长直接拦住，不允许进入待生产。
- 工作流 D：AI 生成脚本需人工批准；产出的是一版新版本，不覆盖你改过的稿。
- 内容创作列表 + 脚本编辑器（分段/口播/画面/字幕）+ 版本对比（逐字段 diff）。

### Fixed
- **版本 diff 永远为空**：接口拿「当前版本」跟被查版本比，查最新版时等于自己跟自己比。
  改为与**上一版**比较，并保留 `diff` 语义为「这一版相对上一版的改动」。
- **模型输出机器占位符**：Agnes 对描述性字符串字段返回 `__beat_0`，会直接显示给人看。
  现在归一到「钩子/展开/证明/方法/行动」，并对已存数据做了一次纠正。
- 版本对比里分段脚本原本显示原始 JSON，现按脚本格式逐段渲染。

## [0.6.0] — 2026-11-29

### Added — Phase 4 选题引擎
- `topics` / `topic_batches` 两张表与迁移；选题状态机接 `WORKFLOW.md`（非法转移 409 并列出允许目标）。
- 五维加权评分（受众贴合 / 策略贴合 / 钩子强度 / 原创度 / 可执行），权重在代码里而非模型嘴里。
- **评分可改且分层**：模型分存在 `scores`，人工调整存在 `scores_override`，按维度合并后重算总分，
  界面上标「已人工调整」。AI 的判断不会被你的修改悄悄覆盖，反之亦然。
- 指纹去重：标题+角度归一化后哈希，同一选题进不了同一个项目两次；
  近重复（相似度 ≥ 0.62）**保留并标记**，交给人在界面上判断。
- 多样性体检：支柱覆盖、格式分布、重复对、**钩子形态同质化**。
- 工作流 C（检索 → 选题池），选题自动挂到已批准的策略版本上，可追溯。
- 选题池 UI：状态筛选、评分滑杆调整、选中/淘汰/转内容、生成任务追踪入口。

### Fixed
- **中文数字导致去重失效**：「三个」与「3个」是完全相同的选题，字符相似度却只有 0.64。
  现归一化中文数字后再比对，两者相似度 1.0。
- **字面去重看不见模板化**：真实批次 6 条中 5 条用「量尺/平铺特写 + 厘米数」开场，
  但 15 组两两相似度全部 < 0.3。新增钩子形态检测，该批次被正确判为「83% 同一模板」。
- mock provider 对 `topic_generate` 返回空数组（schema 合法但无内容），
  导致工作流 C 测试「成功却零产出」。现对关键任务类型使用真实形态的样例。

### Known limitations
- 选题转内容目前只改状态（`selected → converted`），实际内容实体在 Phase 5 创建。
- 钩子形态是粗粒度标签（3 类），语义级「换个说法讲同一件事」仍靠人判断。

## [0.5.0] — 2026-11-29

### Added — Tavily 检索（推荐 provider）+ demo 回放模式
- 检索门面 `app/ai/research/__init__.py`：tavily / wigolo / none 三选一，断路器、缓存、availability 统一。
- Tavily 适配器：使用**服务商自带的相关度分数**（阈值 0.35），中文查询实测 0.5–1.8s，返回知乎/Vogue/界面/36氪等对口来源。
- **查询模板经实测定型**：`视频号 服装 内容运营` 命中 0.74–0.77（36氪/腾讯营销学堂/人人都是产品经理）；
  对比 `通勤套装 wechat channels` 仅 0.30。平台优先 + 行业词 + 运营词成为默认模板。
- 引用核对：模型引用的 URL 若不在检索结果内，自动剔除并记录（实测模型曾编造 facebook/instagram 链接）。
- 来源台账 `project_strategies.sources`：以检索结果为准（origin=`research_step`），模型自己写的链接降级为 `model_cited`。
- 策略页展示来源台账，URL 可点击核对；无来源时显示"请勿当作行业事实引用"。
- `LLM_PROVIDER=demo_adapter`：回放历史真实产出的样例，零成本演示整条链路；生产环境启用会被拒绝。

### Fixed
- 观众/话题查询过长导致 Tavily 全线 0 分（长句拼接 vs 短关键词，差 0.3–0.4 分）。
- 受众关键词把数字带进查询（`38–50 岁` → `岁职场女`），现按主题词截取（`职场女性`）。
- 来源台账 origin 被模型引用覆盖，看不出真实来源（`setdefault` 顺序错误）。

## [0.4.0] — 2026-11-29

### Added — 外部检索接入（wigolo）
- 检索适配器 `app/ai/research/wigolo.py`：调本机 wigolo CLI，解析日志与结果混排的 stdout。
- 相关度护栏（bigram 重合度 ≥ 0.55）、三档结果标注（grounded/weak/none）、断路器、1 小时缓存、70s 超时。
- 工具在**构建 prompt 之前**执行，模型基于真实检索结果作答，而不是猜。
- 确定性断言核对：无来源时禁止「数据显示/平台规则/据统计」等表述；引用检索结果之外的 URL 记入警告。
- 计划 UI 新增研究面板：直接显示"有可靠来源 / 来源薄弱 / 无可用来源"，并逐条标注置信度。
- 检索事件写入任务追踪（`tool.search` / `tool.search_failed` / `research.guard`）。

### Fixed
- **测试会真的联网**：测试进程加载了开发 `.env`，把 `SEARCH_PROVIDER` 覆盖成 wigolo，单测耗时从 12s 涨到 40s 并可能真调外部检索。测试现在强制 mock provider + 关闭检索，并断言配置正确。
- **检索查询是垃圾**：三处叠加错误——计划前缀被当成查询、工具在品牌/项目上下文加载之前运行、`brand_context` 的键是 `current_dna` 而代码读 `dna`（静默返回 None）。现查询由品牌受众/痛点 + 平台构造，且最后兜底绝不为空。

### Known limitations
- 中文查询经 wigolo 基本拿不到可靠结果，研究步骤多会落为 `none`（诚实降级）。详见 `docs/decisions/ADR-0003-research-provider.md`。

## [0.3.0] — 2026-11-29

### Added — Phase 3 项目、策略与多 Agent 编排
- `content_projects` / `project_strategies` / `content_pillars` / `agent_task_plans` / `agent_task_nodes` / `agent_approval_requests` 六张表与迁移。
- 项目状态机（planning/active/paused/completed/archived），非法转移 409。
- 策略版本化：单正式版不变量、已批准只读、批准时实体化内容支柱（按 key 幂等，失去的支柱归档而非删除）。
- **有界编排引擎**：固定工作流模板（检索 → 策略 → 质检），节点依赖来自模板而非模型；每个节点是真实 `agent_tasks`，可在任务中心追踪/重试/取消。
- 计划必须人工批准才开始执行；未批准时 `resume` 也不会执行任何步骤。
- 无检索 provider 时，`content_researcher` 所需工具不可用 → 步骤**跳过并写明原因**，下游 prompt 明确告知"上一步已跳过"，禁止假装做过研究。
- 新增 3 个可执行 Agent：`content_researcher`、`content_strategist`、`content_auditor`。
- 跨工件确定性校验：策略受众须与已批准 Brand DNA 一致、绝对化违规词拦截、成功指标必须可观测、支柱必须互不重叠（含示例角度去重）、目标与指标用词一致性提示。
- 项目 UI：概览（下一步清单）、策略（版本/编辑/质检报告/强制批准）、内容支柱、执行计划（节点图 + 追踪入口 + 继续执行）。

### Fixed
- **模型把 JSON 嵌套编码**：Provider 偶发把列表元素编码成 JSON 字符串（`"{\"key\":...}"`），或把枚举字段编码成 `"\"sales\""`。现在在校验前做确定性修复，修复不了才失败。
- **把合法内容当非法拒收**：模型用「建立专业信任」这类自然语言填 `objective` 字段。现保留原话并归一化为 `objective_code`，不再因此让整条策略失败。
- **计划永久挂起**：内联执行时若完成钩子丢失，计划会停在 running。新增心跳 `last_progress_at` + 停滞自动重驱 + 回归测试。

### Changed
- 校验失败会保存**被拒的完整载荷**到 `task.validation_failed` 事件，不再只有最终一次的输出，便于定位真实原因。

## [0.2.0] — 2026-11-29

### Added — Phase 2 品牌中心
- `brands` / `brand_profiles` / `brand_interviews` 三张表与迁移（`f49807b56a1c`）。
- Brand DNA 契约：14 个分区，其中 5 个为核心段落（品牌名 / 定位 / 受众 / 价值主张 / 品牌语气），完整度逐项可查。
- 品牌访谈：8 个问题，任何一条可跳过；跳过会变成 DNA 的「待确认项」而不是被 AI 编造。
- Brand Strategist 生成任务：读取品牌资料 + 访谈回答 + 当前正式版本，产出新草稿版本。
- 版本不变量：同一时刻只有一个「正式版本」；批准新版自动把旧版标为「已被取代」；已批准版本只读；恢复 = 新建版本。
- 审批门：核心段落缺失时需填写理由强制批准，理由写入 `audit_events` 与档案 meta。
- 品牌中心 UI：品牌列表（完整度/版本状态）、品牌详情（访谈 / DNA 编辑 / 版本时间线 / AI 上下文预览 + 草稿与正式版逐段 diff）。
- Context Builder 正式接入 `brand` 分区；上下文快照可证明 Agent 实际读到什么。
- Agent 产出经 artifact sink 落库为领域工件（AI 不直接写业务表）。

### Fixed
- **Provider 严格 schema 缺陷（严重）**：非严格 schema 下 Agnes 会省略带默认值的字段并返回 `null`，pydantic 随即套用空默认值，导致「看起来算出来了、其实空着」的假数据。现改为：所有属性必填且可空 + 落库前 null 归一。真实复测：完整度 4/14 → 13/14，受众与语气由空变为正确内容。回归测试见 `test_schema_strictness.py`。

### Changed
- Mock provider 支持 union（`["string","null"]`）类型，与新的严格 schema 一致。
- 状态徽标支持自定义文案，版本状态显示为「正式版本 / 草稿 / 已被取代」。

## [0.1.0] — 2026-11-29

### Added
- 独立仓库 `content-growth-os`，Phase 0 全量地基。
- 后端：FastAPI 工厂、配置、JSON 日志、统一错误信封、`/healthz`。
- 数据：Alembic 初始迁移，14 张表（identity / ai_runtime）。
- 认证：注册、登录、刷新令牌轮换、登出、Argon2id。
- 工作区：CRUD、成员、workspace 作用域校验（越权返回 404，不泄露存在性）。
- AI 运行时：Provider Adapter（OpenAI 兼容，首个真实 provider = Agnes）、Agent Registry、Tool Registry + 策略门、Context Builder、任务运行器（schema 校验 + 一次修复 + 有界重试 + 取消）。
- 任务追踪：`agent_tasks` / `agent_task_runs` / `agent_events` / `agent_usage_records`，前端任务中心与任务详情页可见上下文、事件、尝试记录、token 与耗时。
- 前端：登录/注册、工作台、AI 团队（任务/Agent/工具）、任务详情、设置。深色工作室视觉，未交付页面明确标注 Phase 而非留空。
- 测试：18 项（认证与轮换、工作区隔离、任务 allowlist、任务生命周期与幂等、工具拒绝、状态机全量转移）。

### Fixed
- 刷新令牌把 `sub` 当作 `jti` 写库，导致第二次调用登录时唯一约束冲突（由测试发现）。

### Known limitations
- 可执行 Agent 仍是 2 个（runtime_probe / brand_strategist）；其余 21 个角色只有契约，按 Phase 3–8 逐个实现。
- `TASK_EXECUTION=inline` 为默认；Celery 代码路径已就位但未在试点中启用。
- 资产存储、日历、分析、实验等页面尚未交付（标注 Phase）。
