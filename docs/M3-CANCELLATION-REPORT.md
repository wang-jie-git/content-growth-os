# M-3 取消机制修复报告

时间：2026-11-29 · 决策依据：Phase 9 Decision — Approve M-3 Cancellation Fix

## 1. 原始根因

`provider` 用 `httpx.post(...)` 同步阻塞调用，**没有任何取消句柄**。
取消端点只写 `cancel_requested=True`，而 runner 只在任务开始时检查一次。
模型调用一旦发出，没有任何机制能中断它 —— 用户看到「已取消」，服务端仍在生成并计费。

## 2. 关键实测：同步 httpx 无法被外部中断

用本地延迟服务器（响应延迟 6 秒，服务端记录 `finished`）逐一验证：

| 尝试 | 服务端结果 | 是否真中断 |
|---|---|---|
| 线程轮询标志 + break | `finished=1` | ❌ 只停止等待 |
| `client.close()` | `finished=1`，线程仍存活 | ❌ 无效 |
| 强制 shutdown 底层 socket | `closed sockets: 0`（拿不到句柄） | ❌ 做不到 |
| `asyncio` 取消 task | **`finished=0`** | ✅ 真中断 |

结论：**原方案里的「线程轮询 + break」按你的标准是无效实现**，未采用。

## 3. 实际改动文件

| 文件 | 改动 |
|---|---|
| `app/ai/providers/base.py` | 接口增加 `should_cancel`；新增 `TaskCancelled`；新增 `cancel_capable` / `cancel_note` 能力声明 |
| `app/ai/providers/openai_compatible.py` | `_post` 改为 `asyncio.run(_post_async(...))`；`_post_async` 用 `create_task` + 200ms 轮询 + `task.cancel()` |
| `app/ai/orchestration/runner.py` | `_cancel_probe`（读 DB 而非内存对象）、`_raise_if_cancelled`、3 个检查点、`TaskCancelled → cancelled` 分支、**写入前最终防线** |
| `app/domains/orchestration/engine.py` | 删除 M-2 死代码 `and False` |

未改动：任务队列、状态机、调度架构、业务流程。

## 4. Cancellation propagation path

```
POST /ai-tasks/{id}/cancel
  → service 设置 cancel_requested（独立 session）
  → runner._cancel_probe 每次从 DB 读取（不是内存对象，跨进程可见）
     ① 调用前检查            _raise_if_cancelled
     ② 调用中每 200ms 轮询    should_cancel → asyncio task.cancel() → TaskCancelled
     ③ 修复重试前检查        _raise_if_cancelled
  → TaskCancelled → _finish('cancelled') → 不落库、不推进 plan
```

## 5. Provider 中断能力矩阵

| Provider | 能否真中断 | 依据 |
|---|---|---|
| `openai_compatible`（Agnes 生产路径） | ✅ 能 | `cancel_capable = True`；本地验证服务端 `finished=0` |
| `mock` / `demo` | 无需中断 | 无网络，读本地 fixture |
| 检索（wigolo 子进程） | 不在范围 | 不产生模型计费 |

## 6. 四条区分（按你的要求）

| 事实 | 本系统能否确认 |
|---|---|
| 取消信号已发出 | ✅ 能（`cancel_requested` + 事件） |
| 客户端请求已终止 | ✅ 能（服务端实测 `finished=0`） |
| 服务端停止生成 | ❌ 无法确认（Agnes 未提供接口） |
| 服务端停止计费 | ❌ 无法确认（Agnes 未提供接口） |

这两条「无法确认」写进了 `cancel_note` 与代码注释，**没有伪装成已停止**。

## 7. 竞态验证

| 场景 | 结果 |
|---|---|
| 取消 vs 完成 | `_finish` 只接受一次终态；已终止任务不再被改写 |
| 取消 vs 结果写入 | 写入前 `_raise_if_cancelled` 拦截（独立于 provider 是否中断成功） |
| 重复取消 | 幂等，无重复清理 |
| 已完成任务收到取消 | 无副作用 |
| 取消后推进 plan | `_absorb_task_result` 将 `cancelled` 节点置为 `cancelled`，不会当成 succeeded |

## 8. 新增测试（`test_phase9_cancellation.py`，7 个）

真实本地延迟服务器，**不是 mock**：

| 测试 | 验证内容 |
|---|---|
| `test_cancel_actually_terminates_the_request` | 服务端 `finished == 0`，且取消在 3 秒内生效 |
| `test_without_cancel_the_request_completes_normally` | 不取消时正常完成（防止一刀切） |
| `test_provider_declares_its_capability_honestly` | `cancel_note` 不得声称服务端已停止 |
| `test_runner_cancel_mid_flight_...` | 真实 runner：状态 `cancelled`、无 output、服务端未完成 |
| `test_final_guard_blocks_persistence_even_without_provider_abort` | 防线位置在写入之前 |
| `test_repeated_cancel_is_idempotent` | 重复取消不 5xx |
| `test_cancelled_task_never_advances_its_plan` | plan 引擎显式处理 cancelled |

全量：**141 passed**。

## 9. 仍然存在的限制

1. **服务端计费无法确认**：客户端断开后 Agnes 是否仍计费，本系统无从得知。
2. **`asyncio.run` 在已有事件循环内会走线程池**：FastAPI 同步端点无此问题，若未来改为 async 端点需复核。
3. **轮询间隔 200ms**：最长 200ms 的取消延迟，不影响正确性。
4. M-1（列表接口无法区分空数据与越权）按决策暂缓，已记录在审计报告。

## 10. 是否引入状态或架构变更

**没有。**

- 未新增任务状态（复用已有 `cancelled`）
- 未改调度架构、任务队列
- 未改业务流程
- `httpx` 仍是同一个库，只是使用其异步接口
