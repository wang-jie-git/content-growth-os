# P9-9 发布评审 — V1.0 门禁

评审时间：2026-11-30
评审方式：**每一项都取自实际执行的命令输出**，不引用记忆。

## 四道门禁

| Gate | 标准 | 结果 |
|---|---|---|
| **A · 功能** | 核心工作流程全部可正常操作 | ✅ 通过 |
| **B · AI** | 输出结构、质量、上下文、安全边界经过验证 | ✅ 通过 |
| **C · 稳定性** | 任务异常、重试、权限、备份、恢复通过 | ✅ 通过 |
| **D · 飞行员** | 能真实运行日常内容运营，且无阻塞性问题 | ⚠️ 部分通过（见下） |

---

## Gate A · 功能

```
$ make check
All checks passed!                          # ruff
Found 19 warnings and 0 errors.             # oxlint
OK: frontend topic types match the API      # 契约检查
179 passed, 1 warning in 34.79s             # pytest
```

UI 全流程走查（真实浏览器，非直接调 API）：

```
$ python3 p9_walk.py
12/12 passed
  注册 → 工作台 / 侧边栏 9 个入口全部可到达 / 全程无 JS 错误
```

**说明**：这一轮之前，侧边栏「内容创作」指向 `/content` 而路由是 `/contents`，
Phase 5 的全部成果做完却完全打不开。12 项里有 9 项就是为此加的。

---

## Gate B · AI

```
$ pytest test_phase9_ai_quality.py test_phase9_context_security.py
21 passed
```

| 项 | 证据 |
|---|---|
| 10 个已观测 AI 缺陷全部有防护 | `docs/AI-QUALITY-EVALUATION.md` |
| 坏输出无法入数据库 | 13 个评测，喂真实畸形数据 |
| proposed / rejected / 过期知识不进上下文 | **检查真实 prompt_text**，不是只看服务层 |
| 兄弟品牌知识不泄漏 | 实测 A 品牌看不到 B 品牌 |
| AI 不能自行批准知识 | 默认 `proposed`，需人批准 |
| 分类字段不可被模型改写 | `insight_type` 已从模型 schema 移除 |

关键：上下文安全是**端到端**验证的——从数据库读出 `prompt_text` 与 `context_snapshot`，
确认 `SECRET-APPROVED` 出现 2 次、`SECRET-PROPOSED` / `SECRET-REJECTED` 均为 0 次。

---

## Gate C · 稳定性

```
$ pytest test_phase9_recovery.py test_phase9_security.py \
         test_phase9_health.py test_phase9_cancellation.py
24 passed

$ alembic check
No new upgrade operations detected.
```

| 项 | 结果 |
|---|---|
| 租户隔离（11 项越权探测） | 全部 404 / 空集 |
| 认证（无 token / 伪造 / 过期） | 全部 401 |
| viewer 只读 | 写操作全部 403 |
| 上传安全（危险 MIME / 超大 / 伪造签名） | 全部 422 |
| 并发批准 | 修复前执行两次，修复后 1 任务 1 批次 |
| 孤儿任务 | 15 分钟阈值回收，标 `WORKER_LOST` |
| 取消 | 真实终止 HTTP 请求（服务端 `finished=0`） |
| 备份恢复 | 35/35 表一致，删库后恢复数据基线逐字节相同 |
| 健康检查 | 数据库宕机返回 **503**（此前返回 200，探针会误判） |

---

## Gate D · 飞行员 — 部分通过

**已具备**：

- 远山如工作区：品牌 + 已批准 DNA（12 段）+ 已批准策略（5 支柱）
- **30 条完整选题**，全部有前提、受众痛点、钩子、3–5 个要点
- 账号 `523362775@qq.com` 已验证可登录并看到全部数据

**没有完成的部分**：

「能真实运行日常内容运营，且无阻塞性问题」这条要求**你本人连续走一遍**：
选题 → 转内容 → 生成脚本 → 拍摄方案 → 发布记录 → 录入指标 → 诊断 → 知识沉淀。

我无法代替这个判断。目前只验证到「入口可达、数据在位」。

---

## 本阶段发现并修复的缺陷

按发现顺序，全部有复现与回归测试：

| # | 缺陷 | 严重度 |
|---|---|---|
| 1 | 要求 1 条选题写入 2 条（`requested` 只记录不执行） | Critical |
| 2 | 并发批准导致计划重复执行（无行锁 + 无唯一约束） | High |
| 3 | 孤儿任务永久卡死计划（无任务级回收） | High |
| 4 | 取消只改状态不中断请求 | High |
| 5 | 数据库宕机 `/healthz` 仍返回 200 | High |
| 6 | 内容创作入口路径写错且被禁用 | High |
| 7 | DNA 生成用固定 `setTimeout`，超时不刷新且无提示 | High |
| 8 | `ListEditor` / `DictEditor` 对缺失字段白屏 | High |
| 9 | 选题池白屏（前端字段未随 ADR-0004 更新） | **Critical** |
| 10 | `retryable` 从未被消费，`max_attempts` 是死配置 | High |
| 11 | 拍摄方案时长解析 `int("5s")` 崩溃 | High |
| 12 | 钩子形态分类器误报（4 个关键词判 88% 为 plain） | Medium |
| 13 | 模型给钩子加 `反差：` 等标签前缀 | Medium |
| 14 | 备份清单记录时机错误 + 用估算值 | High |
| 15 | 手写索引未在模型声明，`alembic check` 永久漂移 | Medium |

**共 15 个，其中 3 个 Critical。**

---

## 距离真正上线还差什么

这些不是代码缺陷，是**部署与运营前提**，我做了但需要你确认：

1. **定时备份**：脚本已就绪并验证，但**没有调度**。生产需 cron 或 k8s CronJob。
2. **异地存放**：备份与服务同机，磁盘损坏会一起没。
3. **备份加密**：dump 含全部业务数据，当前明文。
4. **仓库私有**：`github.com/wang-jie-git/content-growth-os`，`.env` 未入库（已扫历史确认无密钥）。
5. **Docker 不稳定**：本机 Docker Desktop 多次自行退出，导致「连不上数据库」。
   这不是应用缺陷，但会直接打断你的使用。

---

## 结论

**Gate A / B / C 通过。Gate D 未完成——需要你实际操作一轮。**

我建议：
1. 你先走一遍真实流程（选题 → 脚本 → 拍摄方案），记录卡住的地方；
2. 我按你的反馈修完，Gate D 才算真正通过；
3. 补上定时备份后，可以对外承诺基础可用性。

**在此之前，不应声称 V1.0 已可交付给第三方使用。**
