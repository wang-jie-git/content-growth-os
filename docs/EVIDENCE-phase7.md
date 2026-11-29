# 交付证据 — Phase 7 日历 / 资产 / 发布准备

记录时间：2026-11-29 · 蓝图 §7.14–§7.16 / Phase 7

验收：内容日期出现在日历；素材可上传并关联；发布记录可手工保存；**无假自动发布**。

## 1. 发布准备是确定性检查

真实返回（该内容处于 `ready` 状态）：

```
ready: False | publishing_supported: False
  OK  脚本要素完整（标题/钩子/文案/行动号召） | 齐全
  OK  有可执行的分段脚本 | 4 段
  NO  没有未填的事实占位符 | 待补：⟦待补：门店具体地址⟧
  NO  内容已通过审核 | 当前状态：ready
  NO  拍摄方案已完成 | 拍摄方案：draft
  NO  至少有一个视频或图片素材 | 0 个素材
  NO  有封面素材 | 未上传封面
  OK  发布平台已确认 | shipinhao
note: V1 不提供自动发布：请在所有项通过后手动发布，并回填发布链接。
```

关键设计：**这不是 AI 判断**。蓝图把这个职责给了一个 Agent，但一个纯函数更难被说服——
模型可以幻觉出「通过」，`if` 不行。

`publishing_supported: false` 写进返回值，任何调用方都无法把 `ready` 误读成 `published`。

## 2. 素材上传：与 S3 同构的三步式

```
POST /assets/upload-url   → 服务端生成 key，返回签名 URL（15 分钟有效）
PUT  /storage/upload?sig= → 校验签名后才写第一个字节
POST /assets/{id}/complete → 文件不存在则 409，不允许伪造完成
```

安全边界（有测试）：

| 攻击 | 结果 |
|---|---|
| `../../etc/passwd` 作为 key | 拒绝（路径越界） |
| `evil.exe` + `application/x-msdownload` | 拒绝（MIME 白名单） |
| 伪造签名 | 拒绝 |
| 上传前先调 complete | 409 |

文件名永远不参与路径拼接 —— key 由服务端生成。

## 3. 发布记录必须有凭据

| 场景 | 结果 |
|---|---|
| 内容未批准就登记发布 | 409 |
| 只填平台、不填链接也不填备注 | 422 |
| 已批准 + 有链接 | 201，内容状态转 published，回填 `actual_published_at` |

没有"系统帮你发"的路径。蓝图说「无假自动发布」，代码里也没有任何发布客户端。

## 4. 日历三态分开

`planned_shoot_at`、`planned_publish_at`、`actual_published_at` 是三个字段，
API 返回三种 `kind`（shoot / publish / published），界面分别着色。
测试断言 2 个日期 → 恰好 2 条 entry。

## 5. 这轮修掉的两个问题

1. **日期参数编码**：`+00:00` 在查询串里被解码成空格 → 422。现在统一用 params 传递，
   并给前端 `api-client` 加了 `params` 选项，避免在页面里重犯。
2. **存储路由需要会话**：原本挂在 `{workspace_id}` 下，上传还得带登录态。
   改为独立路由，凭签名 URL 自身鉴权——这才是签名 URL 的意义。

## 6. 测试

```
$ uv run pytest → 100 passed（24s，不联网）
新增 10 个：存储越界、MIME 白名单、签名校验、上传完成前置、readiness 全流程、
占位符阻断、发布记录凭据、日历三态、租户隔离
```

## 7. 已知限制

1. 日历只有月视图，无拖拽改期（蓝图允许 MVP 用表单改）。
2. Platform Advisor / Publishing Readiness Agent 未拆成独立 Agent（目前是确定性函数）。
3. `content_metrics` 表已建，录入与分析属 Phase 8。
