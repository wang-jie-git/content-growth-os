# 方案：接入 ESP32 手机代理（**安卓**）

> 状态：读侧已落地 · 动作侧待拍板 · 2026-12-17
> 外部依据：`/Users/mac/Desktop/ESP-ANDROID`（上游 `onehumanbeing/esp32-iphone-agent`，MIT）实读代码
> 内部依据：CGOS 连接器守卫（`domains/connectors/`）、ADR-0042 红线 7

## 0. 目标手机是安卓，不是 iPhone（本文曾写错）

这份文档最初是照 iPhone 路线写的，**已改正**。错误来源：
上游 CLI 的 `--help` 第一行写着 "see and drive an iPhone"，MCP 工具描述也写着
"The iPhone's screen now"，仓库名还是 `esp32-iphone-agent` —— 我照抄了这些文案，
没去看仓库里的 `android/` 目录和 daemon 的 android 分支。

判据（`cli/internal/daemon/android.go:21`）：

> "An Android phone doesn't mirror to the board"

即：安卓**不走 AirPlay**。看下面这张表就清楚了。

## 1. 两条线，实现完全不同

| | iPhone | **安卓（我们这条）** |
|---|---|---|
| 眼睛 | AirPlay 镜像到板子，板子直转 H.264 | **手机 App 自己录屏（MediaProjection）**，经手机 Wi-Fi 传给电脑 |
| 手 | BLE HID + 系统「辅助触控」 | BLE 当**触控笔/鼠标/键盘**（`Android pen: it lands where it points`） |
| 板子固件 | iOS 固件 | **必须刷 `android/firmware`**（`firmware/build.sh <端口>`） |
| 需要 root/adb/无障碍 | 否 | **都不需要**（adb 只在 `android/harness/` 开发用） |
| 手机系统 | iOS 16.4+ | Android 6.0+（Play 版 7.0+） |
| 手机端 App | Manina AI（iOS） | Manina AI 安卓版（Google Play `ai.manina.agent` / 开源 APK） |

板子会自报身份：安卓固件状态里 `"abs":1`；也可用环境变量 `ESP32AGENT_SCREEN=airplay|android` 覆盖。

## 2. 接入形状：`esp32agent serve` 的本地 HTTP

### 2.1 为什么不用 CLI 子进程（实测否决）

```bash
$ /Users/mac/.npm-global/bin/esp32agent devices
{"status":"error","error":"bluetooth unavailable: timeout enabling CentralManager
 (is Bluetooth on, and allowed for this terminal?)"}
```

调用方进程**没有 macOS 蓝牙权限**。CGOS 的 API 由 launchd 托管，它和它拉起的子进程都拿不到授权
→ CLI 路线是**永久失败**，不是偶发。

`serve` 则不受影响：蓝牙由**你在能用的终端里**启动的那个进程持有，权限不跨进程传递。

### 2.2 实测（不是猜）

```bash
$ esp32agent serve --listen 127.0.0.1:7301       # 起得来
$ esp32agent serve token                          # 取 token
$ curl -X POST .../mcp -H "Authorization: Bearer <token>" \
    -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"device_info","arguments":{}}}'
{"result":{"content":[{"text":"board not found: no \"ESP32 Agent\" nearby ...","type":"text"}],
 "isError":true}}
$ curl -o /dev/null -w '%{http_code}' -X POST .../mcp   # 无 token → 401
```

| 维度 | CLI 子进程 | 本地 `serve` |
|---|---|---|
| 蓝牙权限 | 需调用方持有 → CGOS 拿不到 | 由操作者终端持有 |
| 并发 | 两个 agent 可同时点 | `serveMu` 保证同一时刻只跑一个工具调用 |
| 来源防护 | 无 | 拒绝非本机 `Origin`（防 DNS rebinding） |
| 鉴权 | 无 | Bearer token |
| 协议 | 解析 stdout | 单个 JSON-RPC POST → JSON，**无需 MCP 握手** |

## 3. 已落地（读侧）

| 项 | 位置 |
|---|---|
| 适配器：`device_info` / `screenshot` 两个视图 | `apps/api/app/domains/connectors/phone.py` |
| 注册表：`android_agent`，`kind=mcp`，`read_only=True`，默认关闭 | `domains/connectors/registry.py` |
| Agent 工具：`read_phone_status`（只读状态，无任何点击能力） | `ai/tool_registry.py` |
| 试跑入口：`POST /connectors/android_agent/try`，参数 `{"op":"status"}` | `endpoints/connectors.py` |

连接器 key 是 `android_agent`；UI 显示名是「手机操作代理（ESP32）」。
（上游仓库仍叫 `esp32-iphone-agent`，那是它的项目名，不是我们控的手机。）

错误映射（经真实 `serve` 端点验证）：

| 情况 | 结果 |
|---|---|
| 没填 token | `bad_request`，**不发任何请求** |
| token 错误 | `bad_request`：serve token 被拒绝（401） |
| 端点未监听 | `unavailable`：`[Errno 61] Connection refused` |
| 板子不在/掉线 | `unavailable`，**板子原话照抄** |
| `screenshot` 没返回图像 | `invalid_response`，不拿空图当屏幕 |
| 截图文字以 `STALE:` 开头 | `data.stale = true` |

## 4. 动作侧为什么还没做

`tap / longpress / swipe / type_text / press_key / press_button` 全未接入。三条理由：

1. 一个能点击的 Agent 能干手指能干的一切（发布、转账、删帖），不该作为普通工具给模型循环调用。
2. L7-5「人接管后自动动作让位」一直空着，现在有了第一个候选，必须一起补。
3. 坐标是**整图像素**；安卓上屏幕旋转、分辨率、DPI 变化都会让点击落到别处。每次动作后必须回截图校验。

建议形态：只读截图 → 人工在图上点/框 → 执行单次动作 → 立即回截图确认 → 写审计（坐标 / 目标描述 / 截图哈希）。
**不做「给一段脚本自动点 N 次」。**

## 5. 上手步骤（安卓）

```bash
# 1) 板子刷安卓固件（只需一次；<端口> 是串口，如 /dev/cu.usbmodem1101）
cd ~/Desktop/ESP-ANDROID/android && firmware/build.sh <端口>

# 2) 在一个能用蓝牙的终端里启动服务（窗口保持开着）
esp32agent serve --listen 127.0.0.1:7300

# 3) 另一个终端取 token（不要贴进聊天或仓库）
esp32agent serve token

# 4) 板子通电后 3 分钟内配对（配对的是这台 Mac 与板子）
esp32agent pair

# 5) 手机端：装 Manina AI（安卓版）→ 蓝牙配对板子
#    → App 内 Settings › Board → 打开 Share screen with the computer → Start sharing
#    （安卓每次都会问录屏权限，这是系统行为）
esp32agent screenshot --output /tmp/android-phone.png
```

看到 `/tmp/android-phone.png` 就是手机当前画面，说明「眼睛」通了。
然后把 token 填进 CGOS「外部连接器 → 手机操作代理（ESP32）」，地址留空用默认
`http://127.0.0.1:7300/mcp`，点「试跑一次」。

常见失败的原文对照：

| 板子原话 | 含义 |
|---|---|
| `no "ESP32 Agent" nearby` | 板子没通电，或两块蓝牙槽被占（手机一个、另一台电脑一个） |
| `the board dropped the link` | 链路掉，通常是距离/占用/板子重启 |
| `the Android phone isn't sharing its screen` | App 里 Share screen 没开或没点 Start sharing |
| `no frame from the Android phone yet` | 刚开始投屏，等一两秒重试 |
| `can't reach the Android phone's screen share` | 电脑和手机不在同一 Wi-Fi |

## 6. 本机当前真实状态（2026-12-17 实测）

```json
$ esp32agent devices
{"devices":[{"id":"80b54ec14edd","name":"CLI ESP32 Agent 4EDD",
             "platform":"ios","state":"online","paired":true,"connected":false}]}

$ esp32agent device info
{"status":"error","error":"connect to CLI ESP32 Agent 4EDD: the board dropped the link
 (busy, out of range, or no free Bluetooth slot). If this Mac lists the board in
 System Settings > Bluetooth, choose Forget This Device there: macOS may be holding its slot"}
```

**`platform:"ios"` 是陷阱，别信它**：`cli/internal/daemon/server.go:257` 对「扫描到但未连接」的设备
把 platform **硬编码成 "ios"**；真正的安卓判定在 `android.go:46`，要连上后读板子状态里的 `abs:1`。
所以在未连接状态下，这个字段不说明固件类型。

当前卡点：**板子已配对（paired=true）但链路没建立（connected=false）**，工具给出的修复是
在 macOS「系统设置 › 蓝牙」里对该板点「忘记此设备」，然后给板子断电重连，3 分钟内 `esp32agent pair`。

（这一步会动系统蓝牙配对，可能影响你 Codex 侧正在用的连接，所以我没自动执行。）

## 6.1 三个版本号是三个命名空间（别试图「对齐」它们）

排查时很容易误判成版本冲突，实际不是：

| 数字 | 是什么 | 实测值 |
|---|---|---|
| 0.1.9 | **Go 二进制版本**（daemon / mcp / serve 都是用它的，`-ldflags` 写死） | 最新发布就是 0.1.9 |
| 0.1.10 | npm 包装包 `package.json` 的版本 | 已是最新发布 |
| 0.1.11 | 仓库 `cli/npm/package.json`，**未发布** | 不能装 |

`daemon/client.go:44` 的 `ensure()` **只比较二进制版本**（daemon 自报 vs 客户端自报），
与 npm 包装版本无关。所以只要大家用同一份二进制，就不会互相 `stop`。

实测（2026-12-18）：

```
全局   /Users/mac/.npm-global/lib/node_modules/esp32agent/bin/esp32agent
npx 缓存 ~/.npm/_npx/1e9e79768fdfd446/node_modules/esp32agent/bin/esp32agent
shasum 两者完全相同（358c7481…），版本都报 0.1.9
```

**真正的风险不是版本号，而是「将来只升级了其中一份」**：那时两份会不同版本，
`ensure()` 就会互相踢。所以升级时要么 `npm i -g` 后重装 npx 缓存，要么把调用方
（如 Codex 的 `config.toml`）固定到绝对路径。

## 7. 仍然诚实的边界

- **本文档没有一次真实手机画面（本机也未连上，`connected:false`）。** 至今只验证到通道层与错误传递；`status`/`screenshot` 的成功路径要靠你刷好固件、配好 App 之后才能确认。
- `serve` 默认只听本机回环；跨机要 `--listen 0.0.0.0` + Tailscale，**不要公网裸奔**。
- 本机 CLI 自报 `0.1.9`（npm 包 0.1.10，仓库 `cli/npm` 0.1.11）；若安卓相关命令缺失，先 `esp32agent upgrade`。
- 我们只经 HTTP 调用其公开接口，未复制其代码，不触发 NOTICE 的署名要求。
