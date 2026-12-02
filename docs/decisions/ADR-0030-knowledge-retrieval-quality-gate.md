# ADR-0030：V1.1 — 知识检索质量回归门槛

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：知识检索、Agent 上下文取用、发布前质量门禁
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.10、`docs/decisions/ADR-0005-knowledge-scope.md`、`docs/decisions/ADR-0016-knowledge-memory-admin.md`、`docs/decisions/ADR-0017-knowledge-reference-conflict-inspection.md`、`docs/decisions/ADR-0029-knowledge-retrieval-trace.md`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`

## 背景

§27.10 要求「Retrieval quality tests for known queries」，而此前测试分散在知识 CRUD 用例中，存在三个问题：

1. 没有固定语料同时覆盖作用域继承、批准状态、过期、跨品牌隔离与关键词 AND；
2. 缺少「固定查询 → 固定期望结果」的回归基线，后续修改排序或过滤条件时难以发现退化；
3. 「检索质量」容易被误解为语义检索或真实模型效果。当前实现只是 PostgreSQL 上的确定性字面检索，必须明确其能力边界。

## 决策

### 1. 固定黄金语料与 known queries

新增 `apps/api/app/tests/test_knowledge_retrieval_quality.py`。每个用例创建独立工作区，并插入固定语料：同工作区的 workspace / project / brand 三级知识，两个品牌及各自项目，以及 proposed、rejected、archived、已过期、即将过期、兄弟品牌与兄弟项目数据。语料通过 `service.create_item` 写入真实 PostgreSQL，不使用 mock 存储。

黄金查询与期望：

| known query | 必须命中 | 必须排除 |
|---|---|---|
| `通勤裤 配色` | 标题和正文分别命中的条目（两个 token 的 AND 语义） | 只命中一个 token 的条目 |
| `通勤裤 选色` | 精确字面命中 | 其余条目 |
| `hook` | 标题命中排正文命中之前 | 无语料的无关条目 |
| `配色`（仅 project_id） | 本项目、所属品牌、workspace 级条目 | 兄弟品牌与兄弟项目条目 |
| `完全不存在的词` | 空结果 | 任何回退为全量列表的行为 |
| `x`×201 / 9 个 token / 单 token 81 字 | 空结果 | 静默扩大检索 |
| `100%` / `通勤_裤` | 空结果 | 把 `%`、`_` 当 SQL 通配符 |

同时断言 `active_knowledge` 输出字段集合固定为 `id/scope_type/category/title/body/confidence/source_type/approved_at/expires_at`，`limit` 被夹在 1–100，且 `ranking_query` 只排序、不删掉合法知识。

### 2. 门槛触发时机

该套件属于后端 pytest 全量门禁的一部分。任何涉及知识过滤、作用域、排序、查询解析或上下文取用的改动，都必须让该套件与既有 `test_phase8_knowledge.py`、`test_knowledge_retrieval_trace.py` 同时通过，才可提交或发布。

### 3. 只证明确定性检索，不冒充语义评测

- 不计算召回率、NDCG、MRR 等语义相关性指标；
- 不使用嵌入向量、rerank 或 LLM 相关性判断；
- 不调用 live provider，不评价模型是否采纳知识；
- 不新增表、列或迁移，不改 API 契约。

若以后引入向量或混合检索，必须另立 ADR，提供独立的向量存储方案、数据迁移、召回/精度基线与成本评估；本 ADR 的通过不构成对该能力的授权。

### 4. 与 §27.10 其它缺口的关系

本阶段只关闭「known queries 的检索质量回归」这一项。以下仍明确未交付：

- 向量/语义检索与 keyword + vector + metadata 混合检索；
- Working / Project / Brand / Production / Growth 五类记忆的独立生命周期（现有实现只有 workspace / brand / project 三档作用域，分类可借 `category` 表达，但不等于独立记忆类型）；
- 模型采纳因果归因与批量记忆工作台；人工引用判断已由 ADR-0033 交付，但不能解释为模型采纳。

## 验收

- 新增 10 个用例（7 个场景 + 3 个非法查询参数化用例），全部在真实 PostgreSQL 上通过；
- 全量后端测试、ruff、alembic check 通过；
- 契约检查与前端门禁不受影响。
