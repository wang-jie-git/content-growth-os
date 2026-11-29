# 交付证据 — Phase 3 项目、策略与多 Agent 编排

记录时间：2026-11-29（Asia/Shanghai） · 真实模型：`agnes-3.0-flash`
验收目标（蓝图 §27.16）：完整多 Agent 策略流程带任务图、证据、持久产物与审批门。

## 1. 数据

```
$ uv run alembic upgrade head
292f1e2b587a -> 1a1e9095090b (latest)
$ uv run alembic check      → No new upgrade operations detected.
$ psql \dt | grep -E 'content_|project_|agent_task_|agent_approval'
 content_pillars | content_projects | project_strategies
 agent_task_plans | agent_task_nodes | agent_approval_requests
```

## 2. 工作流 B 的真实回放

```
POST /projects/{id}/strategy/plan      → 201  status=awaiting_approval  (3 节点全 pending)
POST /plans/{id}/resume（未批准）       → 200  status 仍 awaiting_approval，节点仍 pending（不执行）
POST /plans/{id}/approve               → 200  status=succeeded
```

节点结果：

| 步骤 | Agent | 状态 | 说明 |
|---|---|---|---|
| research | content_researcher | **skipped** | 未配置外部检索 provider → 跳过并写明原因 |
| strategy | content_strategist | succeeded | 产出策略草稿版本 |
| review | content_auditor | succeeded | verdict = block（见下） |

策略质量摘录（真实产出）：

```
pillars: 版型改造实测 / 量体选衣流程 / 门店真实沉淀
cadence: 每周1条短视频 + 每周1篇图文（单人小店产能可执行）
metrics: 需建立基线：到店咨询数 / 到店转化率 / 客单价提升幅度
warnings: 未引用任何外部来源：本策略基于品牌资料与内部推断，不是联网研究结果
```

质检报告（auditor 真实产出，节选）：

```
verdict: block
goal 0/5：策略原句「最终支撑客单价提升30%目标」与项目核心目标「拉起到店咨询数」脱节
pillars 1/5：原句「梨形身材，为什么牛仔裤总卡胯？」同时出现在两个支柱的示例角度中
```

**这正是审计 Agent 该做的事**：它抓住了人眼容易漏掉的支柱重叠与目标指标错位，并给出可执行修改顺序。

## 3. 本轮修复的 4 个真实缺陷

| 缺陷 | 表现 | 根因 | 修复 |
|---|---|---|---|
| 模型嵌套 JSON | `pillars.0` 是 JSON 字符串，schema 永远失败 | Provider 偶发把对象/枚举再编码一层 | 校验前确定性解码；解不开才失败 |
| 合法内容被拒 | 「建立专业信任」填进 enum 字段 → 整份策略失败 | 字段过严 | 保留原话 + 归一化 `objective_code` |
| 计划永久挂起 | 计划停在 running，节点排队中 | 内联执行时完成钩子丢失 | 心跳 `last_progress_at` + 停滞重驱 + 回归测试 |
| 调试信息丢失 | 只能看到最后一次输出，看不到被判退的载荷 | 只存最终 raw_output | `task.validation_failed` 事件保存被拒载荷 |
| 假研究 | research 步骤用无工具的 Agent「成功」产出 | 可选步骤失败即跳过，但工具可用性未检查 | `requires_tools` + `unavailable_reason` → 跳过并注明 |

```
$ uv run pytest            → 38 passed
$ uv run ruff check app    → All checks passed
$ pnpm exec tsc -b         → 通过
$ pnpm exec oxlint src     → 0 errors
```

## 4. 浏览器 E2E

注册 → 品牌 → 访谈 → AI 生成 DNA → 批准 → 建项目 → 建立策略计划 → **批准计划** → 三节点执行 →
策略页查看质检报告 → 批准策略 → 支柱实体化 → 项目列表。控制台 **0 error**。

## 5. 刻意保留的设计取舍

- **固定工作流模板**，而不是让 Director 动态生成任务图。V1 需要可预测的成本与审批点；动态规划留到 V2（蓝图 §27.6 允许 V1 用有界模式）。
- **质检不阻断批准，只提示**。蓝图要求「AI 不能审批」，所以质检给出 block 建议，最终由人决定；若策略有确定性阻塞项（受众冲突、违规词、无指标）则后端强制拦截。
- **支柱重叠只能启发式检测**（描述相似度 + 示例角度完全重复）。语义级重叠检测留到 Phase 9 评估体系。

## 6. 已知限制

1. 检索能力仍为 `none`；`trend_researcher` / `competitor_analyst` 尚未实现（Phase 4 前需先接入真实检索或继续显式降级）。
2. 内容支柱只支持「策略批准时同步」；独立增删支柱的 UI 尚未做。
3. 计划模板只有 `build_strategy` 一种；后续工作流（C/D/E）需逐个定义模板。
4. 质检报告只存于节点 `output_json`，尚未沉淀为可检索的 `reviews` 表（Phase 9）。


---

## 7. 追加：接入 wigolo 后的实测（2026-11-29）

启用 `SEARCH_PROVIDER=wigolo`（后端 searxng）后跑同一工作流：

```
tool.search :: {"query": "试了十件没一件合适 视频号", "mode": "none", "sources": [], "latency_ms": 40485}
tool.search :: {"query": "38–50 岁职场女性…视频号 内容", "mode": "none", "sources": [], "latency_ms": 19385}
research.guard :: {"mode": "none", "violations": [], "allowed_sources": 0}
```

wigolo 对该查询的原始返回：Microsoft 首页 / YouTube「Karen」合集 / AOL / 微软登录页 / BuzzFeed。
相关度护栏全部拦下 → `mode=none` → 研究产物明确写"无可用来源，以下是头脑风暴"，
策略的 `research_refs` 为空且带警告。

**这是预期行为，不是失败**：系统现在能证明"没有研究"，而不是产出一份看起来像研究的幻觉。
详见 `docs/EVIDENCE-research-wigolo.md` 与 `docs/decisions/ADR-0003-research-provider.md`。
