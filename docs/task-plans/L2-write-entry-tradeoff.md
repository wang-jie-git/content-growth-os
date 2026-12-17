# 取舍分析：L2（红线 2 唯一写入口）该做到什么程度

> 状态：待决 · 2026-12-17 · 依据是对 `apps/api/app` 的实读，不是推测

## 结论先行

**只做 `expected_version`（并发覆盖检测），不做 LEPS 式统一写入口。**
理由：CGOS 真实会丢数据的地方只有两处，而 LEPS 式写入口的收益在 CGOS 这个形态下兑现不了。

## 一、LEPS 红线 2 的完整要求

四件套：结构化命令 + 实体级版本校验（`expected_version`）+ 内容绑定幂等键（`op_id` + `op_fingerprint`）+ 审计落账，四者缺一就不算合格写入口。

## 二、CGOS 现状（实测）

| 四件套 | CGOS 现状 |
|---|---|
| 审计落账 | ✅ 已有。`audit.record` 覆盖创建/编辑/批准/状态转移/发布登记 |
| 结构化命令 | ✅ 大体已有。写入走 domain service，不裸写表 |
| 实体级版本校验 | ❌ **没有**。全仓库 `expected_version` 零命中 |
| 幂等键 | ⚠️ 局部。内容支柱按 key 幂等、编排有 `idempotency_key`、两级版本有唯一约束；没有统一的 `op_id`/`op_fingerprint` |

## 三、真实的丢数据风险在哪（关键）

「后写覆盖前写」只会发生在**原地修改同一行**的地方。CGOS 的写入形态分两类：

**A. 追加式（天生安全）** — 每次编辑新建一行，旧行不动：
- 品牌 DNA 版本、策略版本、内容版本（`content_versions` + `UniqueConstraint(content_id, version)`）
- 审批、状态转移、发布登记（只改状态列，且有状态机约束）

这类写入**不存在丢更新**，加 `expected_version` 只是仪式。

**B. 原地修改（真实风险）** — 只有两处：
| 位置 | 场景 | 后果 |
|---|---|---|
| `projects.service.update_strategy_draft:304` | 两人同时编同一草稿策略 | 后保存的静默覆盖前者，无任何提示 |
| `brands.service.py:253`（草稿 DNA 编辑） | 两人同时编同一草稿 DNA | 同上，而且被覆盖的是全系统最上游的事实 |

这两处都**没有** `updated_at`，也没有 `revision` 列（`ProjectStrategy` / `BrandProfile` 均只定义 `created_at`），所以现在连检测都做不到。

## 四、为什么不做完整写入口

1. **收益兑现不了**：`op_id`/`op_fingerprint` 的价值在「重试同一请求不产生重复副作用」。CGOS 的写入口前面没有自动重试层（前端不重试、编排幂等键已单独处理、Celery 任务按 task_id 幂等）。加一层幂等键，没有重复请求来被它挡住。
2. **成本是四条路径**：品牌 DNA 版本化、内容状态转移、审批、发布记录都要改签名与调用方，改动面远大于收益。
3. **与已验收地基冲突**：统一写入口意味着把所有写入收敛到一个 dispatcher。Phase 1 已验收的是「domain service 各自负责 + 审计统一落账」，现在推翻它属于典型的重构冲动。

## 五、推荐方案（最小可验证）

**范围**：仅 A 类不动，只给 B 类两处加 `expected_version`。

1. 迁移：`project_strategies` 与 `brand_profiles` 各加 `revision int not null default 0`。
2. 编辑接口接收可选 `expected_revision`。传了且与当前不符 → `409 CONFLICT`，`details` 里带当前 revision 与最后修改人；不传 → 保持现状（向后兼容，不阻塞现有前端）。
3. 每次原地写成功后 `revision += 1`。
4. 测试：并发两次编辑，第二次带旧 revision → 409；不带 → 仍然成功（兼容）。

**不做**：统一 dispatcher、`op_id`/`op_fingerprint`、把追加式写入迁进写入口。

## 六、这件事什么时候必须升级

如果将来出现以下任一情况，再考虑完整写入口：
- 前端或外部系统开始**自动重试**写请求
- 出现第二条写入来源（MCP / webhook / 定时任务）且没有自己的幂等层
- 写入路径需要跨服务分布式部署

在那之前，做完整写入口是「为不可能发生的场景写防护」。
