# ADR-0032：§27.10 有界语义重排与显式向量回填

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：知识/记忆上下文检索、嵌入配置、向量覆盖状态、运维脚本、经验库与记忆控制台
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.10、`docs/decisions/ADR-0005-knowledge-scope.md`、`docs/decisions/ADR-0016-knowledge-approval.md`、`docs/decisions/ADR-0029-knowledge-retrieval-trace.md`、`docs/decisions/ADR-0030-knowledge-retrieval-quality-gate.md`、`docs/decisions/ADR-0031-memory-lifecycle.md`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`

## 背景

Phase 26/27 的知识与记忆检索是确定性的字面匹配：先按工作区、作用域、批准状态、有效期和显式关键词过滤，再按标题命中数排序。这种方式可审计且不会泄露未批准内容，但计划描述里“客户在意通勤场景”和一条写着“早高峰地铁穿搭更受欢迎”的已批准经验可能没有一个共享字面词，因而仅靠关键词无法排序。

§27.10 要求长期记忆可被检索。直接引入 pgvector 或外部向量数据库会增加部署扩展、索引迁移和相似度阈值治理，而当前上下文最多只带入 100 条已授权候选与 8 条引用。先做**有界候选集内的语义重排**，可以在不改变权限边界的前提下获得真实向量能力，同时保留可回退的词法路径。

## 决策

### 1. 先授权后重排；语义不扩大检索范围

调用顺序固定为：

1. `active_knowledge` 执行作用域、批准、未过期、显式 `query` 的 AND 过滤，查询上限 100；
2. `retrieval_rows` 只返回已批准、未过期、同作用域的四类持久记忆，上限 100；
3. `semantic.rank` 只在上述候选中比较**已存向量**与查询向量的余弦相似度。

字面关键词命中数仍然是第一排序键；只有关键词命中数相同时，余弦相似度才参与排序。显式 `user_instruction` 作为严格过滤条件，仍由 SQL 完成，语义不会“找回”被过滤的条目。未批准、已归档、已过期、兄弟品牌或其他工作区的条目从不会进入嵌入候选。

### 2. 向量存在 PostgreSQL JSONB，不引入 pgvector

`knowledge_items` 与 `agent_memories` 新增可空 `embedding`（JSONB）和 `embedding_model`（String(80)）。这便于回填、状态审计和旧数据兼容，代价是**没有 ANN 索引**。100 条以内的 Python 余弦计算是当前上限的一部分，不声称支持无界向量检索；若未来候选规模或延迟要求超出此边界，应另立 ADR 评估 pgvector/独立向量服务。

原始向量只在服务端内部参与比较。知识/记忆 API 只返回 `embedding_status`，不返回 `embedding`；Prompt、快照与引用摘要也不包含向量。

### 3. 检索不实时调用模型

读取已批准候选时，只对查询文本生成一次查询向量；文档向量必须来自显式回填。列表 GET、页面加载、审批和编辑都不会隐式调用外部 provider。这样知识检索的延迟与外部服务耦合受控，并且“有向量列”不会伪装成“每次都有实时语义搜索”。

`embedding_status` 的语义：

| 状态 | 含义 |
|---|---|
| `ready` | 当前部署后端和模型与已存向量匹配，可用于重排 |
| `missing` | 该条目有资格但尚未生成向量 |
| `stale` | 已存向量来自另一个模型/后端，需重新回填 |
| `unavailable` | 部署未启用嵌入，走词法检索 |
| `not_eligible` | 分类不适合嵌入（如 `creative` / `audience` 知识、working 记忆） |

引用轨迹仅在**至少一条候选的已存向量实际参与比较**时标记 `retrieval=hybrid` / `mode=keyword_plus_semantic`。只有词法命中或没有可用向量时为 `lexical`；provider 传输故障回退词法时为 `lexical_semantic_unavailable`。部署配置错误（例如启用 `openai_compatible` 但缺少 URL/model）不会静默退化为“语义暂不可用”，而是 fail closed。

### 4. 部署级嵌入配置与脱敏

新增配置：`EMBEDDING_BACKEND=disabled|hash|openai_compatible`、`EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL`、`EMBEDDING_DIMENSIONS`、`EMBEDDING_TIMEOUT_SECONDS`。

- 默认 `disabled`，保持现有词法行为。
- `openai_compatible` 使用部署方拥有的 `/embeddings` 兼容端点；生产环境缺少 key 时启动配置校验失败。
- `hash` 是确定性 bigram 哈希，仅用于离线测试和流水线验证。它**不能**被宣称为真实语义质量或用于生产效果承诺。
- 发送前去除颜色码、分辨率/格式/帧率、SKU 与常见投放缩写。脱敏不是通用 DLP；含有商业机密的自由文本仍应由部署方评估是否允许发送到嵌入供应商。
- Workspace 不保存嵌入 Provider 凭据；配置完全属于部署面。

### 5. 显式、有限、可审计的回填

`POST /workspaces/{id}/knowledge-embeddings/backfill` 要求 `admin+`，最多处理 100 条已批准未过期的知识 + 持久记忆；运维也可执行：

```bash
cd apps/api
uv run python scripts/backfill_embeddings.py --workspace <uuid> --limit 100
```

回填按批次发送脱敏后的标题/正文，写入向量与模型标识，并记录 `embedding.backfilled` 审计事件。它不会批准、创建、归档或删除任何条目。编辑已批准知识会按 ADR-0016 退回 `proposed`，因此其旧向量不会进入检索；重新批准后需再次显式回填。记忆编辑同样退回审批或保持不可检索状态。

`GET /workspaces/{id}/knowledge-embeddings/status` 只返回当前部署后端、模型、候选数量与 `ready/missing/stale/unavailable` 统计，绝不返回向量或密钥。`missing` 是覆盖状态，不是 provider 故障；UI 只显示这个状态，不能把它写成“语义搜索已开启”。

### 6. 只对稳定分类生成向量

知识只对 `brand`、`production`、`performance` 三类生成向量；记忆只对 `project`、`brand`、`production`、`growth` 四类持久记忆生成。`creative` 与 `audience` 知识、`working` 记忆保持字面检索/不进入长期上下文。若需开放更多分类，应在质量回归集与策略上先证明收益，而不是默认扩大范围。

### 7. 不改变现有审批与引用契约

ADR-0005/0016/0029/0030/0031 的门禁与引用摘要仍有效。`hybrid` 只描述排序证据，不能证明模型采纳了某条经验，也不能证明一条经验提升了业务结果。语义相似不是事实一致性：冲突检测仍按 ADR-0017 的确定性证据规则进行，不把余弦相似度当作“冲突”判断。

## 后果

- 部署 `EMBEDDING_BACKEND=disabled` 时行为与之前一致；新增列和状态只是透明的覆盖信息。
- 启用真实嵌入后，文件和知识检索可在无共享关键词时排序更合理，但依赖显式回填和查询调用，且会有额外延迟/供应商费用。
- JSONB 与 Python 余弦不适用于大规模全库搜索。当前限制是安全边界，不是未来架构承诺。
- 回归门禁覆盖：同关键词命中时语义决定顺序、显式过滤不被扩大、provider 故障保留词法结果、配置错误 fail closed、回填仅覆盖已批准且不泄露向量。
