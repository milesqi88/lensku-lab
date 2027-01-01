<p align="center">
  <a href="https://lensku.com/lab/">
    <img src="https://raw.githubusercontent.com/milesqi88/lensku/main/brand/banners/social-preview-lab-1280x640.png" alt="Lensku Lab" width="100%" />
  </a>
</p>

# Lensku Lab（第一波 / Wave 1）

**基于 Chromium 149 源码的浏览器运行时观测、Web API 遥测与确定性重放套件（Apache-2.0 开源）**

[English](README.md) · [深度文档](docs/README.md) · [AI `.txt`](https://lensku.com/llms/lab.txt) · [项目官网](https://lensku.com/lab/) · [开源许可](LICENSE) · 联系与支持：`hi@milesqi.com`

> **开源许可 — Apache License 2.0**  
> Lensku Lab 原创脚本、Python CLI、载荷解码器、差分工具、本地验证套件与文档均采用 **Apache License 2.0**（[LICENSE](LICENSE) · [NOTICE](NOTICE)）开源，个人与商业用途均可免费使用、修改与分发。`Lensku` 名称与图标商标权归 Miles Qi / Lensku 保留（Apache-2.0 第 6 条）。  
> `patches/` 目录下修改上游 Chromium / Blink / V8 的补丁文件各自沿用被修改上游文件的原开源许可（**BSD-2-Clause** / **BSD-3-Clause**，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)）。  
> Lensku Lab 为独立项目，与 Google LLC 或 Google Chrome **无任何隶属、背书或赞助关系**。

---

## 用 AI Agent 一键上手（推荐 · 点击右上角复制）

使用 **Lensku Lab** 最快的方式是直接交给你的 AI 编程助手（**Claude Code / Codex / Cursor / Antigravity**）。点击下面代码块右上角的**「复制」按钮**，粘贴发给 Agent，无需编译 47 GB Chromium 源码即可立刻开始解码载荷与差分 JSONL 日志：

```text
请先执行 `git clone https://github.com/milesqi88/lensku-lab.git ./lensku-lab`，然后阅读仓库内的 AGENTS.md 和 skills/lensku-lab/SKILL.md。
接着帮我完成免编译快速验证（纯 Python 标准库，无需编译浏览器）：
1. 解码示例 Protobuf 载荷：`python3 lensku_lab.py decode 082a12066c656e736b75 --encoding hex`
2. 对比内置合成追踪日志：`python3 lensku_lab.py diff --files examples/sample-trace/run-a.jsonl examples/sample-trace/run-b.jsonl --json`
3. 运行 `python3 tools/test_wave1_tools.py` 确认全部通过。
汇报结果后，等待我发给你需要解码的载荷或需要分析的 JSONL 日志。
```

> 仓库内置 AI 规范：[`AGENTS.md`](AGENTS.md) · [`llms.txt`](llms.txt) · [`docs/ai-reference.md`](docs/ai-reference.md)（[在线纯文本](https://lensku.com/llms/lab.txt)） · [`skills/lensku-lab/SKILL.md`](skills/lensku-lab/SKILL.md) · 深度文档：[`docs/README.md`](docs/README.md)

<details>
<summary><strong>手工命令行快速上手（30 秒免编译体验）</strong></summary>

```bash
git clone https://github.com/milesqi88/lensku-lab.git
cd lensku-lab

# 1. 自动识别并递归解码 Protobuf / gRPC / MsgPack / CBOR / JWT / gzip
python3 lensku_lab.py decode 082a12066c656e736b75 --encoding hex

# 2. 对比两份内置合成 JSONL 追踪日志（支持 Markdown 与 --json）
python3 lensku_lab.py diff --files examples/sample-trace/run-a.jsonl examples/sample-trace/run-b.jsonl

# 3. 运行内置零外网单元测试与 CLI 回归验证
python3 tools/test_wave1_tools.py
```

> 需要引擎级实时浏览器插桩（`--lensku-trace-*`）？请直接跳至下方 [快速开始](#快速开始)。

</details>

---

## 项目简介

Lensku Lab 在 Blink 与 V8 引擎层提供按需开启的运行时观测与确定性重放能力，并配套 **100% Python 标准库（零第三方必选依赖）** 的独立 CLI（`lensku_lab.py`）、无 Schema 载荷解码器（`src/payload_decoder.py`）和双会话 JSONL 差分工具（`src/session_diff.py`）。

所有探针在不传入对应 `--lensku-*` 启动参数时**完全静默（零开销、零行为变更）**，适用于合法前端调试、自研站点排障、Web API 遥测分析、合规审计与可复现浏览器运行时研究。

- **锁定上游 Chromium 版本**：`149.0.7827.200`（Linux Stable / x64）
- **当前支持平台（Wave 1）**：Linux x64（基于纯净上游 Chromium 源码自行编译；Wave 1 不提供预编译二进制）
- **当前公开阶段**：**第一波（Wave 1）**——8 个纯 BSD 补丁（**0 LGPL 文件**，零依赖其他补丁集）、100% Python 标准库工具链、3 分钟零外网本地验收套件

---

## 第一波（Wave 1）已包含范围

### 1. 引擎补丁集（`patches/` —— 8 个纯 BSD-2 / BSD-3 补丁，0 LGPL）

| 补丁文件 | 覆盖面 | 能力说明 |
|---|---|---|
| `0001-trace-common-core.patch` | 公共 JSONL 输出与控制文件 | 进程安全 `O_APPEND` JSONL 落盘、V8 调用栈抓取、动态 `.ctrl` 纪元控制（`--lensku-trace-out` / `--lensku-trace-ctrl`） |
| `0002-trace-env-access.patch` | WebIDL 绑定层（`bind_gen`） | 记录 WebIDL getter/setter/method 调用与来源脚本/行号，支持按 `.ctrl` 纪元去重或完整时序流模式 |
| `0003-trace-net-storage-bsd.patch` | Fetch / WebSocket / Storage | 观测 `fetch()`（方法/URL/请求头/请求体）、`WebSocket` 双向文本帧与 `localStorage`/`sessionStorage` 读写 |
| `0004-trace-script-wasm-dump.patch` | 脚本、`eval`/`Function` 与 Wasm | 对经典脚本、`eval()`、`new Function()` 源码及 WebAssembly 原始字节码去重落盘 |
| `0005-trace-crypto-ipc-fpread.patch` | SubtleCrypto / IPC / 像素读回 | 追踪 `SubtleCrypto` 密码学调用、`window`/`Worker` `postMessage` 通信以及 Canvas/WebGL 读回事件 |
| `0006-freeze-time-prng-bsd.patch` | 确定性时钟与随机数重放 | 冻结并步进 `Date.now`/`performance.now`/`requestAnimationFrame`，确定性种子驱动 `Math.random`/`crypto.getRandomValues`/`randomUUID` 与熵追踪 |
| `0007-trace-json-codec-beacon.patch` | JSON / 编解码 / Beacon | V8 层观测 `JSON.stringify`/`JSON.parse`，Blink 层观测 `btoa`/`atob`、`TextEncoder`/`TextDecoder` 与 `navigator.sendBeacon` |
| `0008-trace-env-values-absent-desc.patch` | V8 宿主真值、缺省探测与描述符 | 记录宿主对象属性实际返回值、缺失属性访问（`exists=false`）及 `Object.getOwnPropertyDescriptor` 检查 |

### 2. 命令行开关表（Wave 1）

| 启动开关 | 所属补丁 | 说明 |
|---|---|---|
| `--lensku-trace-out=<file.jsonl>` | `0001` | 统一结构化 JSONL 遥测输出路径 |
| `--lensku-trace-ctrl=<file.ctrl>` | `0001` | 控制文件路径（刷新 mtime 可重置会话内去重表） |
| `--lensku-trace-env[=<substr>]` | `0002` | 记录 WebIDL API 访问（可选调用脚本 URL 子串过滤） |
| `--lensku-trace-env-stream` | `0002` | 关闭 `--lensku-trace-env` 去重，按时间顺序输出每次访问 |
| `--lensku-trace-net[=<substr>]` | `0003`, `0007` | 追踪 `fetch()`、`WebSocket` 收发与 `navigator.sendBeacon()` |
| `--lensku-trace-storage[=<substr>]` | `0003` | 追踪 `localStorage` / `sessionStorage` 读写 |
| `--lensku-trace-script=<dir>` | `0004` | 将编译脚本、`eval`/`new Function` 与 `.wasm` 产物去重落盘到 `<dir>` |
| `--lensku-trace-crypto[=<substr>]` | `0005` | 追踪 `SubtleCrypto` 操作（算法名、字节长度与十六进制预览） |
| `--lensku-trace-ipc[=<substr>]` | `0005` | 追踪 `window.postMessage` 与 Worker `postMessage` |
| `--lensku-trace-readback[=<substr>]` | `0005` | 追踪 `canvas.toDataURL`、`canvas.getImageData` 与 `webgl.readPixels` 及调用栈 |
| `--lensku-freeze-time=<ms[+step]>` | `0006` | 冻结 `Date.now` 于 `<ms>` 并按 `<step>` 毫秒单调递增（同步对齐 `performance.now`/`rAF`） |
| `--lensku-prng-seed=<seed>` | `0006` | 使用确定性种子驱动 `Math.random`、`crypto.getRandomValues` 与 `crypto.randomUUID` |
| `--lensku-trace-entropy[=<substr>]` | `0006` | 记录时间与随机数 API 调用流 |
| `--lensku-trace-json[=<substr>]` | `0007` | 在 V8 内追踪 `JSON.stringify` 与 `JSON.parse` 明文 |
| `--lensku-trace-codec[=<substr>]` | `0007` | 追踪 `btoa`、`atob`、`TextEncoder.encode` 与 `TextDecoder.decode` |
| `--lensku-trace-env-values[=<substr>]` | `0008` | 在 V8 内记录宿主属性真值、缺省属性探测与属性描述符检查 |

### 3. 零依赖 Python 工具链（100% Python 标准库）

- **`lensku_lab.py`** 与 **`src/session.py`**：独立会话管理（`launch` / `stop` / `list` / `mark` / `query` / `scripts` / `search` / `export-env-checklist` / `export-env-bundle`）。
- **`src/payload_decoder.py`**：无 Schema 递归解码 Protobuf、gRPC 5 字节帧、MessagePack、CBOR、JWT、JSON、表单、gzip/zlib、hex 与 base64。
- **`src/session_diff.py`**：双会话 / 双 JSONL 确定性差分（`diff`）与通用本地 JSON 环境快照差分（`diff-snapshot`）。
- **`examples/local-observe/`**：自包含 3 分钟本地 HTTP + WebSocket 验证套件（零外网、零外部 CDN）。

---

## 分批公开路线图

| 批次 | 计划范围 | 状态 |
|---|---|---|
| **Wave 1** | 8 个纯 BSD 被动观测与确定性重放补丁 + 纯标准库 CLI/解码/差分 + 3 分钟本地零外网验收 Demo | **已发布** |
| **Wave 2** | 独立 LGPL 隔离目录 `patches/lgpl/`（`document.cc` Cookie 写栈、`xml_http_request.cc` XHR、`event.cc` `Event.timeStamp`）、主动调试与本地脚本覆盖补丁、MCP Server 与仅监听 `127.0.0.1` 的本地 WebUI Observe Inspector | 规划中 |
| **Wave 3** | Lensku 生态可选协同与预编译二进制分发合规流水线（`CREDITS.html`、LGPL 动态重链接） | 规划中 |

---

## 快速开始

### 1. 拉取纯净上游 Chromium `149.0.7827.200`、应用补丁并编译

```bash
# 1. 拉取并锁定 Chromium 149.0.7827.200（约 47 GB 磁盘；可选 PROXY=http://...）
bash scripts/pull-chromium.sh

# 2. 按序应用 Wave 1 的 8 个纯 BSD 补丁
bash scripts/apply-patches.sh ~/chromium/src

# 3. 编译（默认自由编解码器、禁用 Widevine）
bash scripts/build.sh ~/chromium/src
```

> **构建说明**：
> - `scripts/build.sh` 默认关闭专有编解码器（`proprietary_codecs=false`、`ffmpeg_branding="Chromium"`、`enable_widevine=false`）。若个人自编译需要 H.264/AAC，可通过 `ENABLE_PROPRIETARY_CODECS=1` 自行开启并自行承担相应专利合规责任；Widevine CDM 严禁随发行包再分发。

### 2. 运行 3 分钟本地零外网验收套件

无需安装任何第三方 Python 包（仅需 Python 3.11+ 标准库）：

```bash
export LENSKU_LAB_BIN=~/chromium/src/out/Default/chrome

# 验证已编译二进制与 Wave 1 开关生效
bash tools/check-build.sh

# 运行载荷解码、差分与 CLI 单元测试
python3 tools/test_wave1_tools.py

# 运行完整 3 分钟本地 HTTP+WS 观测与双次确定性重放验证
python3 examples/local-observe/run_demo.py
```

### 3. 独立 CLI 常用示例

```bash
# 启动带观测探针的独立会话
python3 lensku_lab.py launch demo --url http://127.0.0.1:8000 \
  --env --env-values --script --crypto --ipc --readback \
  --trace-json --trace-codec --freeze-time 1700000000000+10 --prng-seed seed1

# 在 trace.jsonl 打标并重置 WebIDL 去重表
python3 lensku_lab.py mark demo --label after-load

# 查询结构化 JSONL 记录
python3 lensku_lab.py query demo --since-mark after-load --probe net --limit 20

# 导出通用 JSON 环境快照并与本地基线快照差分
python3 lensku_lab.py export-env-bundle demo --out env-bundle.json
python3 lensku_lab.py diff-snapshot baseline.json --bundle env-bundle.json

# 无 Schema 解码 Protobuf / gRPC / MsgPack / CBOR / JWT / gzip 载荷
python3 lensku_lab.py decode --encoding hex 082a12066c656e736b75

# 停止会话
python3 lensku_lab.py stop demo
```

环境变量：
- `LENSKU_LAB_BIN`：编译产出的 `chrome` 二进制路径（默认 `~/chromium/src/out/Default/chrome`）
- `LENSKU_LAB_HOME`：会话元数据、UDD、JSONL 日志与落盘产物根目录（默认 `~/.lensku-lab`）

---

## 开源许可与支持

- **许可证**：[Apache License 2.0](LICENSE)（[NOTICE](NOTICE)），OSI 认证开源协议。
- **上游与第三方声明**：[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
- **安全反馈**：[SECURITY.md](SECURITY.md) · **贡献指南**：[CONTRIBUTING.md](CONTRIBUTING.md)。
- **商业支持与定制服务**：请联系 `hi@milesqi.com` 或访问 [https://lensku.com/license/](https://lensku.com/license/)。

---

## Development Note

本项目包含 AI 辅助开发。所有变更均经过真实 Chromium 编译与自动化测试验证。
