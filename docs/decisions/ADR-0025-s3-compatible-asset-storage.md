# ADR-0025：S3 兼容素材存储（§6.9 / §27.3）

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：素材上传/下载、启动校验、部署配置
- 相关文档：`docs/architecture/api-contract.md`、`.env.example`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`

## 背景

素材原本只能写本地磁盘，`STORAGE_BACKEND=s3` 仅是一个会拒绝启动的配置占位。单机试运营可用，但无法满足多副本部署、持久卷迁移与对象存储备份。蓝图要求资产存储可替换，ADR-0022 也把素材字节排除在业务导出之外，由对象存储承担。

## 决策

### 1. 统一存储门面

业务代码与 API 只调用 `app.storage` 门面，不直接选择后端：

- `local`：原有 HMAC 签名的 `/api/v1/storage/upload|file` 路由，文件落在 `STORAGE_ROOT`；
- `s3`：boto3 对 S3 兼容服务（AWS S3、MinIO、Cloudflare R2 等）发**预签名 PUT/GET URL**，字节不经过 API。

素材上传仍为三步：`POST assets/upload-url → PUT 预签名 URL → POST assets/{id}/complete`。complete 使用 S3 `HeadObject`（或本地文件 stat）确认对象存在并回填真实大小；未上传时返回 `409`，不伪造成功。

### 2. 下载地址

新增 `GET /workspaces/{id}/assets/{asset_id}/download-url`，`viewer+` 可读，返回 `{"download_url": "..."}`：

- S3 模式为 15 分钟预签名 URL，并带 `ResponseContentDisposition` 与原始 MIME；
- 本地模式为现有 15 分钟 HMAC 签名 URL。

素材列表本身不含 storage key 或文件 URL，下载链接只按工作区内的 asset ID 签发。

### 3. 启动 fail-closed

`STORAGE_BACKEND=s3` 时 `create_app()` 执行 `HeadBucket`：桶不存在、凭据错误、网络不可达均抛 `RuntimeError`，服务拒绝启动，不回退本地磁盘。`S3_BUCKET` 为空同样拒绝启动。`STORAGE_BACKEND=local` 时不创建 S3 客户端。

凭据仅来自服务端配置（`S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` 或运行环境的标准凭证链），绝不下发前端；也不允许在工作区里自建存储凭据。

### 4. 明确不做

- 不提供跨后端在线迁移脚本或双写；
- 不把对象存储权限下放给工作区成员，也不提供公开桶读取；
- 不实现 CDN 刷新、生命周期规则或病毒扫描，这些属于部署/运维策略；
- 不把素材文件字节纳入业务数据导出（ADR-0022 不变）。

## 测试边界

单元测试使用 boto3 的**离线签名**覆盖预签名 URL、path-style、HeadObject 缺失与异常、启动校验、S3 模式下本地路由不可用。本机因镜像拉取受限，尚未对真实 MinIO 容器跑端到端；部署时必须先在目标环境执行一次上传→complete→下载验证，再宣称该环境的 S3 能力可用。
