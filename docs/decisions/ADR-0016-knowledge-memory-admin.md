# ADR-0016：V1.1 阶段 8 — 知识库的编辑、详情与归档闭环

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：`knowledge_items`、经验库页面、Context Builder 的取用口径
- 相关文档：`docs/BLUEPRINT-V1.0.md` §11.22、§27.10、§27.15、`docs/decisions/ADR-0005-knowledge-scope.md`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`

## 背景

ADR-0005 已落地三层作用域、出处必填与「批准后才可进入上下文」的审批门禁。当前这条链路仍有三个管理缺口：

1. 蓝图 §11.22 / §27.15 要求人能够 **review / edit / approve / archive / delete**，但现有 API 只有 `POST /knowledge` 与 `POST /knowledge/{id}/status`，没有详情、编辑与归档入口。
2. 已批准知识在界面上不可编辑。若直接修改正文而不重新审核，未经复核的新文本会立即进入 Context Builder，破坏审批门禁。
3. 经验库页面固定拉取 `limit=100` 且无分页，条目增长后会出现「看不见但仍在上下文里」的条目；有效期也无法在创建后调整。

## 决策

**Phase 8 交付知识库的管理闭环：详情、字段编辑、有效期调整、归档与分页。所有写入仍由 `editor+` 发起，批准仍是人工步骤，不新增表、不新增迁移。**

### 1. 详情与列表

- 新增 `GET /knowledge/{item_id}`：返回单条知识，必须属于当前工作区，跨工作区返回 `404`。
- 列表继续使用共享分页依赖（`limit` 默认 20、最大 100，带 `offset`），前端使用 `offset` 翻页并展示总数。
- 列表与详情都返回 `approved_at`、`expires_at`、`source_type`、`source_ids`，界面可显示「为什么相信它」与「何时失效」。
- 新增可选的 `active_only` 查询参数：仅返回 `approved` 且未过期的条目，用于页面回答「现在真正会进入 AI 上下文的有哪些」。它只是读取过滤，不绕过审批。

### 2. 可编辑字段

`PATCH /knowledge/{item_id}` 接受以下字段的部分更新：

| 字段 | 规则 |
|---|---|
| `title` / `body` | 非空；`title` 最长 240 |
| `category` | 必须是已登记的五个分类之一 |
| `confidence` | 自由短文本，写审计 |
| `expires_at` | 可设为新时间，也可显式设为 `null`（永久有效） |
| `scope_type` / `scope_id` | 成对校验；仍是 workspace 无 ID、brand/project 必须有 ID |

不可通过此接口修改：`workspace_id`、`source_type`、`source_ids`、`status`、`approved_at`、`approved_by`、`created_by`。状态只走 `POST /knowledge/{id}/status`，出处只能由产生它的服务写入，避免用编辑接口伪造来源或绕过审批。

部分更新语义：请求体只包含实际需要修改的字段；未出现的字段保持不变。前端表单显式提交全部可编辑字段。`expires_at: null` 表示取消过期时间，而不是「没传」。

### 3. 修改已批准内容必须重新审核

- 若条目当前为 `approved`，且 `title`、`body`、`category`、`scope_type`/`scope_id`、`expires_at` 或 `confidence` 中任一字段发生变化，则服务端在同一事务内把状态置回 `proposed`，并清空 `approved_at` / `approved_by`。
- 这样不会出现「旧审批覆盖新正文」的情况：未复核的新文本不会进入 AI 上下文。
- 若请求没有实际改变任何字段，不写审计、不改状态，直接返回当前条目。
- 只修改有效期也属于内容语义变化，必须重新批准。
- 审核动作仍由 `POST /knowledge/{id}/status` 完成，编辑接口不提供 `status` 字段。

### 4. 归档而非物理删除

- 新增 `POST /knowledge/{item_id}/archive`：将状态置为 `archived`，保留记录、出处与审计，永不进入上下文。
- 已归档条目再次归档是幂等操作，但仍写一条审计事件，便于观察重复操作。
- **不提供物理删除接口。** 蓝图中的 "delete" 在 Phase 8 由归档承担：知识可能已被历史 AI 任务引用，物理删除会破坏出处可追溯性。
- 由于 `source_ids` 是 JSON 字符串数组、没有数据库外键，无法可靠证明「没有被任务引用」；因此不实现「仅删除无引用条目」的部分删除。

### 5. 权限与审计

- 读取（列表/详情）：`viewer+`。
- 编辑、归档：`editor+`；只读成员返回 `403`。
- 编辑成功写 `knowledge.updated`，审计元数据包含变更字段名及修改前后的值；正文过长时审计记录保留完整字段名与新旧值的 SHA/长度，避免把整篇长文复制进审计表（有限上限，见实现）。
- 归档写 `knowledge.archived`。
- 跨工作区访问一律 `404`，不泄露条目是否存在。
- 审计写入与状态变更同一事务提交，不出现「改了但没记录」。

### 6. 界面

- 经验库支持服务端分页、状态/分类筛选，以及「仅看当前生效」开关。
- 每条条目可展开详情，显示出处、作用域、批准时间、有效期与是否已过期。
- 详情内可编辑标题、正文、分类、置信度与有效期，并一键归档。
- 编辑已批准条目时，界面明确提示「保存后需重新批准，期间不会进入 AI 上下文」。
- 界面不宣称向量检索、语义搜索或自动学习。

## 不在本 ADR 范围

- 向量索引、embedding、语义检索或知识图谱。
- AI 自动修改、自动批准、自动归档或从对话中自动学习。
- 将 `source_ids` 扩展为带外键的结构化出处表；当前仍由产生知识的服务负责写正确 ID。
- 物理删除、回收站或跨工作区移动知识。
- Workspace 级模型路由、AI Settings 控制台、23-Agent 完整团队、动态编排与 Workflow H。
- 完整 §27.15「Knowledge & Memory 管理台」的其余能力（实体关系图、冲突检测面板等）。

## 后果

- 蓝图要求的「review/edit/approve/archive」在经验库形成闭环；"delete" 以可追溯的归档代替，并在文档中说明原因。
- 已批准知识被修改后自动回到待批准，避免未经复核的内容污染后续 AI 产出。
- 不新增表和迁移；若未来需要结构化出处，应另立 ADR。
- ADR-0008 中「Knowledge & Memory 管理台」由 Phase 8 部分销账，但仍不宣称 §27.15 或 §27 完整交付。

## 验收

- 详情、编辑、归档接口均通过工作区隔离与 `editor+` 权限测试；`viewer` 写入返回 `403`，跨工作区返回 `404`。
- 修改已批准任一会影响语义的字段后，条目状态为 `proposed`，`approved_at`/`approved_by` 为空，且不再出现在 `active_knowledge` 中。
- 未改变任何字段的 PATCH 不改变状态、不写审计。
- 归档条目不出现在 `active_only` 结果中，且再次归档幂等。
- 列表分页返回正确的 `total` 与 `next_cursor`；`active_only` 排除过期与未批准条目。
- `pytest`、`ruff`、前端测试、`tsc -b`、oxlint、Vite build、API 类型契约与 `alembic check` 通过；无迁移。
