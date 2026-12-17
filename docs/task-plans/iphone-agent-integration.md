# 方案：接入 esp32-iphone-agent（让系统操作 iPhone）

> 状态：**读侧已落地**（见第七节）· 动作侧待拍板 · 2026-12-17
> 外部依据：`github.com/onehumanbeing/esp32-iphone-agent`（MIT，6.2k stars）README 实读
> 内部依据：CGOS 连接器守卫（`domains/connectors/`）、ADR-0042 红线 7

## 一、那个项目到底是什么（据 README）

不是「Mac 控制 iPhone」，而是**手机上的 App 当大脑，ESP32 当眼睛和手**：

```text
iPhone ──AirPlay 镜像(Wi-Fi)──▶ ESP32-S3（H.264 直转 TCP:7201）
  ▲                                        │
  └── BLE/USB HID 键鼠（点=轻点，拖=滑动）◀── 蓝牙指令 ◀── 手机 App 解码并决策
```

- 眼睛：AirPlay 接收端，不解码，直接转发画面流
- 手：标准 HID 键鼠，配合辅助触控实现点/滑/输入
- 大脑：手机本机 App（Manina AI），含指针校准、每步画面校验、轨迹回放
- 外部触发口：App 内 Start、Siri、快捷指令、小组件、以及 `manina` CLI / MCP server

## 二、能力边界

| 能做 | 做不到 |
|---|---|
| 点、滑、打字；看画面；听音频 | 绕过 iOS 沙箱取未上屏数据 |
| 人能点的 App 都能操作 | 后台静默运行（必须解锁、常亮、镜像常开） |
| iOS 16.4+ / iPhone 8 起 | 每步数秒，长流程易被来电与通知打断 |

## 三、三条接入路径

| 路径 | 形态 | 需改 CGOS | 风险 |
|---|---|---|---|
| **A. Manina CLI**（`npm i -g manina`） | Mac 上子进程 | 新增 CLI 连接器：命令白名单 + 结构化参数 + 禁 shell 拼接 | 中 |
| **B. Manina MCP server** | MCP 客户端 | 需先实现 MCP 传输层（当前没有） | **中高**：第三方代码 + 能操作手机，双重放大 |
| **C. 人工在手机上点 Start** | 不接入 | 零 | 低 |

**推荐：C 验证价值 → A 做自动化 → B 暂不碰。**
理由：为接一个「能操作手机」的 MCP server 去新建信任边界，投入产出比不成立；CLI 至少能被命令白名单框住。

## 四、第一步：硬件与手机（无需写代码，约 30 分钟）

1. Seeed **XIAO ESP32S3 标准版 + 外置天线**（非 Sense；Plus 需本地烧录）
2. Chrome/Edge 打开 `manina.ai/zh/install`，USB 一键刷固件（半分钟）
3. App Store 装 **Manina AI** → 蓝牙配对 → 控制中心「屏幕镜像」连 `ESP32 Agent` → 开辅助触控自动校准 → 选模型线路（可填自有 OpenAI 兼容 Key）
4. 手机设置：关自动锁屏、开辅助触控、保持解锁
5. 手动验证：App 输入「打开设置，进入无线局域网」点 Start

**安全**：只按仓库或 manina.ai 官方文档操作。**不运行** Issue / 评论区的第三方「一键安装」命令（仓库自身也警告了这一点）。

## 五、若走 A 路径，CGOS 要补什么

已有可复用：三道闸门（部署级急停 / 每连接器开关 / 熔断）、三级预算、审计、`assert_allowed`。

| 缺口 | 为什么要 |
|---|---|
| CLI 连接器类型 | 命令白名单（仅允许该工具子命令）、参数结构化传递、绝不拼接 shell 字符串 |
| **动作级人工确认（L7-5）** | 一直推迟的「人接管后自动动作让位」，到这里必须补：此连接器真能发内容、发消息、花钱 |
| 动作审计 | 记录坐标、目标描述、画面哈希、耗时，事后可回放 |
| 预算接入连接器调用 | Locate API 按次计费（$0.0003/次），防失控循环 |

## 六、战略建议：当眼睛，不要当手

**推荐用途（读侧）**：一台闲置 iPhone + 板子，每天自动打开小红书/抖音创作者中心，把播放/点赞/评论截图带回，替代手工导 CSV。这正好补上他之前问的「作品数据怎么收集」，且不碰发布红线。

**不推荐用途（写侧）**：自动发布内容。三个理由：

1. 违反 CGOS 宪法「无假自动发布」（属宪法级改动，须单独 ADR）
2. 平台风控：非官方客户端 + 异常行为模式 = 封号风险，账号是核心资产
3. 无人值守跑飞无法即刻停止（手机 App 的任务只能在该 App 内停）

## 七、待你决定

1. 主要做**取数**还是**发布**？（取数全力支持；发布需先改宪法，建议不改）
2. 是否有**闲置 iPhone** 可专机专用？（不要接主力机）
3. 板子是否已买 / 已刷好？（决定排期起点）

## 八、合规细节

该项目 NOTICE 要求：复制/移植其代码须保留 MIT 声明并在 README 与演示中公开注明出处。**通过 CLI/MCP 调用不触发**；若将来 vendor 固件或 App 代码，必须照做。


---

## 七、实测后改走的路径：本地 `serve` HTTP（2026-12-17）

上文推荐的是「CLI 子进程」，实测后发现这个方案在本环境**跑不通**，已改用第四种路径。

### 7.1 决定性实测（不是我猜的）

```bash
$ /Users/mac/.npm-global/bin/esp32agent devices
{"status":"error","error":"bluetooth unavailable: timeout enabling CentralManager
 (is Bluetooth on, and allowed for this terminal?)"}
```

含义：**调用方进程没有 macOS 蓝牙权限**。CGOS 的 API 由 launchd 托管运行，
它和它拉起的任何子进程都拿不到蓝牙授权 → CLI 路线会在运行时永久失败，
而不是偶发失败。这条推翻了「CLI 连接器」的可行性。

同时确认了另一条路是通的：

```bash
$ esp32agent serve --listen 127.0.0.1:7301     # 起得来，即使当前进程没蓝牙
$ esp32agent serve token                        # 取 token
$ curl -s -X POST .../mcp -H "Authorization: Bearer <token>" \
       -d '{"jsonrpc":"2.0","id":1,"method":"tools/call",
            "params":{"name":"device_info","arguments":{}}}'
{"result":{"content":[{"text":"board not found: no \"ESP32 Agent\" nearby ...",
 "type":"text"}],"isError":true}}
$ curl -s -o /dev/null -w '%{http_code}' -X POST .../mcp        # 无 token
401
```

### 7.2 为什么 `serve` 比 CLI 更合适

| 维度 | CLI 子进程 | 本地 `serve` HTTP |
|---|---|---|
| 蓝牙权限 | 需要调用方进程有 → CGOS 拿不到 | 由**你**在能用的终端里启动，权限不跨进程传递 |
| 调用方 | 每次 fork 一个进程 | 常驻，复用蓝牙连接 |
| 并发安全 | 两个 agent 可同时点屏幕 | 服务端 `serveMu` 保证**同一时刻只跑一个工具调用** |
| 来源防护 | 无 | 拒绝非本机 `Origin`（防 DNS rebinding） |
| 鉴权 | 无 | Bearer token（`esp32agent serve token`） |
| 协议 | 需解析 stdout JSON | 单个 JSON-RPC POST → JSON 回复，**无需 MCP 握手** |

`serve` 的实现我们已读代码确认（`cli/internal/app/serve.go`、`mcp.go`）：
`/mcp` 只接受 POST、校验 token、校验 Origin，然后直接进 `handleRPC`。

### 7.3 已落地（读侧）

| 项 | 位置 |
|---|---|
| 适配器：`device_info` / `screenshot` 两个视图 | `apps/api/app/domains/connectors/phone.py` |
| 注册表条目：`iphone_agent`，`kind=mcp`，**read_only=True**，默认关闭 | `domains/connectors/registry.py` |
| Agent 工具：`read_phone_status`（只读一个工具，无任何点击能力） | `ai/tool_registry.py` |
| 试跑入口：沿用 `POST /connectors/{key}/try`，参数 `{"op":"status"}` | `endpoints/connectors.py` |

错误映射（全部经真实端点验证）：

| 情况 | 结果 |
|---|---|
| 没填 token | `bad_request`，且**不发任何请求** |
| token 错误 | `bad_request`：serve token 被拒绝（401） |
| 端点未监听 | `unavailable`：`[Errno 61] Connection refused` |
| 板子不在/掉线 | `unavailable`，**板子原话照抄**（如 "the board dropped the link"） |
| `screenshot` 没返回图像 | `invalid_response`，不拿空图当屏幕 |
| 截图文字以 `STALE:` 开头 | `data.stale = true`（画面冻结时如实标注） |

### 7.4 动作侧为什么还没做（需要你一句话）

`tap / longpress / swipe / type_text / press_key / press_button` 全部**没有**接入。

理由不是工作量，是这三条：

1. **一个能点击的 Agent = 能干手指能干的一切**，包括发布、转账、删帖。它不该作为普通工具暴露给模型循环调用。
2. **L7-5「人接管后自动动作让位」一直空着**——之前没有自动对外动作，现在有了第一个候选，必须一起补。
3. 坐标是**整图像素**，屏幕旋转/分辨率变化会让点击落到别处，需要每次截图后重新定位，这套校验要先设计。

要做的话，形态我建议是：只读截图 → 人工在图上点/框 → 系统执行单次动作 → 立即回截图确认 →
动作写审计（含坐标、目标描述、截图哈希）。**不做「给一段脚本自动点 N 次」**。

### 7.5 你现在要做的三步（不改代码）

```bash
# 1) 在一块能用蓝牙的终端里启动（保持这个窗口开着）
esp32agent serve --listen 127.0.0.1:7300

# 2) 另开一个终端取 token（不要贴到聊天或仓库里）
esp32agent serve token

# 3) 给板子通电，3 分钟内配对；iPhone 打开辅助触控并镜像到 ESP32 Agent
esp32agent pair
esp32agent screenshot --output /tmp/esp32-phone.png
```

然后把 token 填进 CGOS「外部连接器 → 手机操作代理（ESP32）」的 API Key，地址留空用默认
`http://127.0.0.1:7300/mcp`，点「试跑一次」。
成功会返回板子状态；失败会明确说是没 token、token 错、端口没开、还是板子不在——不会给你一个假状态。

### 7.6 仍然诚实的边界

- 板子**当前未配对**（`devices` 在能取到状态时显示 paired=false），所以这条链路今天不可能有真实截图。
- 就算接通，`serve` 只能在本机回环；跨机要走 `--listen 0.0.0.0` + Tailscale，**不要公网裸奔**。
- 我们没有、也不会复制该项目代码；只经 HTTP 调用其公开接口。
