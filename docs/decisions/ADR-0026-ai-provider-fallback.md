# ADR-0026：AI Provider 有界自动降级（§27.8）

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：AI Provider 工厂、任务执行器、运行时配置、用量记录
- 相关文档：`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`.env.example`

## 背景

此前部署只配置一个 `LLM_PROVIDER`。主 Provider 出现可重试故障（5xx、超时、空响应）时，任务会按 `max_attempts` 重试同一端点；若故障持续，整个工作流的 AI 节点失败，没有部署级的备用通道。

工作区模型路由（ADR-0018）只允许在部署已登记的 `default/fast` 层级内切换，不能更换 provider、base URL 或凭据。因此备用端点必须由部署方独占配置，不能成为工作区可编辑项。

## 决策

### 1. 仅部署级配置，默认关闭

新增四个环境变量：

| 变量 | 含义 |
|---|---|
| `LLM_FALLBACK_PROVIDER` | `openai_compatible`、`mock` 或 `demo_adapter`；留空表示不降级 |
| `LLM_FALLBACK_BASE_URL` | 备用端点 base URL |
| `LLM_FALLBACK_API_KEY` | 备用端点密钥 |
| `LLM_FALLBACK_DEFAULT_MODEL` | 备用模型；留空时退回 `LLM_DEFAULT_MODEL` |

备用 Provider 不出现在工作区 API、AI Settings 或前端。`APP_ENV=prod` 时拒绝 `mock`/`demo_adapter` 作为备用，`openai_compatible` 缺少 base URL 或模型时视为配置错误。

### 2. 只对可重试故障切换，且只切换一次

`TaskRunner` 仅在以下条件全部满足时切换：

1. 异常为 `ProviderError_` 且 `retryable=True`；
2. 当前 Provider 不是调用方注入的 Provider（评测/测试的注入 Provider 不被替换）；
3. 本任务尚未切换过，且尚未执行过备用调用；
4. 任务仍为 `running` 且未收到取消。

认证错误、参数/协议校验错误、结构化输出解析失败、路由或预算拒绝等 `retryable=False` 的错误不触发切换，也不因备用配置存在而被掩盖。

切换后重新进入执行器处理同一任务：备用调用失败即任务终态失败，不再回到主 Provider 使用剩余 retry 预算，避免在两端点间反复循环。未配置备用时，原有同 Provider 重试语义完全不变。

### 3. 可观测性

切换时：

- 任务事件表写入 `task.fallback_switched`，含 `from_provider`、`to_provider`、触发错误码与尝试序号；
- `task.input_json._routing_snapshot.provider` 更新为实际执行的备用 Provider，并增加 `fallback{used,from_provider,to_provider,trigger_code,attempt}`；
- 任务 `warnings` 明确提示已切换；
- 成功的备用调用在 `agent_usage_records` 记 `fallback_used=true`，用量归因到备用模型，不伪装成主模型。

### 4. 明确不做

- 不做多级级联降级、熔断器、端点健康探测或自动恢复探测；
- 不做按工作区/Agent 选择备用凭据；
- 不改变预算语义：备用调用仍受工作区预算与 token 上限约束；
- 不在本 ADR 中实现动态 Plan-and-Execute 或新的工作流拓扑。

## 测试边界

离线测试使用可重试/不可重试的故障 Provider 与 Mock 备用 Provider，覆盖：切换一次后成功、不可重试不切换、备用也失败时恰好两次尝试、注入 Provider 不被替换、未配置备用时保留原重试语义、生产环境拒绝 mock 备用与缺少连接配置。

尚未做真实双 endpoint 故障演练；上线备用端点前，部署方需在目标环境确认备用 base URL、密钥、模型名与超时，并验证一次真实故障切换。该演练不写入自动化测试，避免测试依赖外部网络。
