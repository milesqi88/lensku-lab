# 架构与设计原理

[English](architecture.md) | [简体中文](architecture.zh-CN.md)

Lensku Lab 源自一线数据采集与 Web 工程排障的真实痛点——以**实用优先**为出发点：当我们需要弄清楚一个复杂 Web 应用在浏览器运行时究竟读取了哪些环境属性、如何序列化载荷、又向哪里发出了数据时，脆弱的 JS 注入脚本和手工翻 DevTools 很快就会失灵。项目以 **Apache License 2.0** 开源，就是希望把这套长期沉淀的实用工具交到更多工程师与 AI Coding Agent 手里，而不是锁在个人硬盘里白白沉淀。

---

## 1. 设计初衷与双层解耦架构

绝大多数开发者和 AI Agent 并不想为了解码一段二进制请求体或对比两份抓包日志，先花一个小时编译 47 GB 的 Chromium；但反过来，一旦进入需要**引擎级真实观测**的场景，纯 JavaScript 层的 Hook 又存在天然死角。

因此，Lensku Lab 在架构上严格拆分为**两层解耦结构**：

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ 第一层：免编译纯 Python 标准库分析工具链（任意 OS · Python >= 3.11 · 0 依赖） │
│                                                                              │
│   lensku_lab.py          12 个子命令独立 CLI（支持人类 Markdown 与 --json）   │
│   src/payload_decoder.py 无 Schema 递归解码器                                │
│                          (gzip/zlib → JWT/JSON/表单 → gRPC/Protobuf/         │
│                           MsgPack/CBOR → hex/utf8 预览)                      │
│   src/session_diff.py    双会话 JSONL 差分 & 通用本地 JSON 环境快照差分       │
│                          （可直接对接 lensku-runtime 基线核验）               │
│   src/session.py         JSONL 查询引擎 & env-bundle.v1 环境包导出器          │
├──────────────────────────────────────────────────────────────────────────────┤
│                          标准化 JSONL 与落盘产物契约                          │
│        trace.jsonl (O_APPEND) · trace.ctrl (epoch) · scripts/*.{js,wasm}     │
├──────────────────────────────────────────────────────────────────────────────┤
│ 第二层：可选自编译 Chromium 149 观测引擎（Linux x64 · 8 个纯 BSD 补丁）       │
│                                                                              │
│   基于纯净上游 Chromium 149.0.7827.200（31 个唯一纯 BSD 文件，0 LGPL）         │
│   ├── Browser 转发：render_process_host_impl.cc（转发全部 16 个开关）         │
│   ├── Blink 渲染层：lensku_trace_common / lensku_trace_env / bind_gen        │
│   │                 Fetch · WebSocket · Storage · SubtleCrypto · postMessage │
│   │                 Canvas/WebGL 读回 · Performance/rAF/Crypto · 编解码       │
│   └── V8 引擎子仓： Compiler (eval/Function) · WasmEngine · MathRandom       │
│                     JSDate · Builtins JSON · Object GetProperty/Descriptor   │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 双层架构的实用收益

| 层级 | 运行条件与成本 | 典型工作流 |
|---|---|---|
| **第一层（免编译）** | Linux / macOS / Windows 任意平台；**0 第三方依赖**（`dependencies = []`）；克隆后 30 秒即可跑通 | 递归解码不透明请求/WS/存储载荷（`decode`）、双次 JSONL 轨迹差分（`diff --files`）、原始日志检索（`query --file`）、环境包导出与快照对比（`export-env-bundle --file`、`diff-snapshot`） |
| **第二层（引擎自编译）** | Linux x64；基于纯净上游 Chromium `149.0.7827.200` 源码自编译（`scripts/pull-chromium.sh`、`apply-patches.sh`、`build.sh`） | 实时捕获 WebIDL 调用、V8 宿主属性真值与缺失探测、网络/存储/密码学/IPC/像素读回、动态 `eval`/Wasm 落盘，以及位级一致的确定性时钟/随机数重放 |

---

## 2. 为什么选择 Blink / V8 源码级按需插桩，而非 JS 注入或纯 CDP？

面向实战场景，引擎级源码插桩相比 JS `Proxy`/原型链改写或纯 DevTools Protocol（CDP）有三个不可替代的优势：

1. **零 JavaScript 层原型链污染**：在页面内覆写 `window.fetch`、`JSON.stringify`、`Navigator.prototype` 或 `SubtleCrypto`，会改变属性描述符、破坏 `Function.prototype.toString()`、引入多余调用栈帧，甚至干扰冻结了全局对象的正常业务逻辑。Blink/V8 源码级探针完全运行在 C++ 引擎层，不修改任何 JS 对象或原型链。
2. **覆盖 JS 层无法干净拿到的观测盲区**：
   - **WebIDL 代码生成期统一插桩（`0002`）**：只需在 Blink 的 `bind_gen/interface.py` 中注入一行守卫，即可自动覆盖全部 WebIDL 接口的 `get`/`set`/`call`，无需手工逐个包装数百个 DOM/BOM 接口。
   - **V8 `Object::GetProperty` 与 `GetOwnPropertyDescriptor`（`0008`）**：能够准确区分宿主对象上「属性根本不存在（`exists: false`）」与「属性存在但值为 `undefined`」，并无侵入记录描述符完整性检查。
   - **V8 编译期捕获（`0004`）**：在 `Compiler::GetFunctionFromEval` 和 `WasmEngine::GetOrCreateScript` 入口直接捕获 `eval()`、`new Function()` 以及流式/缓存加载的 `.wasm` 原始字节码。
3. **未传开关时 100% 惰性**：所有探针入口都由进程级缓存布尔值 + `[[unlikely]]`（Blink）/ `V8_UNLIKELY`（V8）保护。不传入对应 `--lensku-*` 开关时，不产生任何格式化、文件 I/O 或行为改动。

---

## 3. 进程安全 `O_APPEND` 落盘、Zygote 感知与 `.ctrl` Epoch 机制

Chromium 是典型的多进程架构（Browser 主进程、Linux Zygote 派生出的多个 Renderer 渲染进程，以及 Renderer 内的 DedicatedWorker 线程）。Lensku Lab 的核心底座（`0001`、`0002`、`0004`、`0006`、`0007`、`0008`）针对多进程边界做了专门设计：

### 3.1 跨进程开关转发
`content/browser/renderer_host/render_process_host_impl.cc` 将 16 个 `lensku-*` 开关统一追加在 `kSwitchNames` 数组末尾（紧跟上游 ChromeOS 的 `switches::kSchedulerBoostUrgent` 之后），通过 `CopySwitchesFrom` 自动透传至所有渲染进程，且对其他任何补丁集零依赖。

### 3.2 进程安全 `O_APPEND` JSONL 写入与 V8 Zygote-safe 解析
- Blink 侧探针共用 `lensku_trace_common.cc` 中的 `GetTraceOutFd()`，以 `O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC`（权限 `0644`）打开 `--lensku-trace-out=<path>`。
- 每条事件先在内存中拼装为以 `\n` 结尾的完整 `std::string`，再通过单次 POSIX `::write()` 原子追加，多渲染进程并发写入不会互相撕裂，也无需常驻采集守护进程。
- **V8 侧 Zygote-safe `/proc/self/cmdline` 解析**：由于 `v8/` 为独立子仓、不直接依赖 Chromium `base::CommandLine`，V8 内探针（`0004`、`0006`、`0007`、`0008`）通过读取 `/proc/self/cmdline` 解析开关，并**按 `::getpid()` 缓存状态**。当 Linux Zygote `fork` 出渲染子进程时，首次调用检测到 PID 变化会自动重新解析当前子进程的真实启动参数。
- **无副作用值序列化**：`LenskuTraceV8ValuePreview` 与 `LenskuSerializeV8Val` 直接检查 V8 内部句柄，绝不触发用户态 JS 的 `toString()`、`valueOf()` 或 getter；`0008` 同时使用 `thread_local bool` 防重入守卫（`g_lensku_envval_busy`、`g_lensku_desc_busy`）。

### 3.3 `.ctrl` 文件 mtime 驱动的去重 Epoch 重置
真实网页往往每秒读取 `navigator.userAgent` 等属性成百上千次：完全不去重会导致日志爆炸，而永久去重又会漏掉点击按钮、切换页面等「第二阶段操作」之后触发的新一轮访问。

Lensku Lab 通过轻量级控制文件（`--lensku-trace-ctrl=<file.ctrl>`）解决这一矛盾：

```text
  启动会话 ──► env / envval 按 (caller, interface.member, access) 自动去重
                    │
  lensku_lab.py mark s1 ──┼──► 1. 在会话元数据中记录 trace.jsonl 当前字节偏移
  (--label after-click)   └──► 2. 重写 trace.ctrl（刷新 mtime 与文件大小）
                    │
  渲染进程 (<= 100ms) ────┴──► stat(ctrl_path) 检测到新的 (mtime_ns, size) epoch
                               ──► 清空去重集合，新阶段访问重新完整记录
```

- Blink 侧 `LenskuTraceCtrlEpoch()` 与 V8 侧 `GetLenskuEnvValCfg()` 均以 **100 ms** 为周期节流 `::stat()`，避免热路径频繁系统调用。
- `0008` 对内存去重集合设置 **65,536 条**上限，防止长会话内存无限增长。
- 若需保留每次 WebIDL 访问的完整时间序列，可传入 `--lensku-trace-env-stream` 关闭去重。

---

## 4. 确定性时钟冻结与可复现 PRNG 原理（`0006`）

在做双次运行对比或排查偶发行为时，时间戳、动画帧回调与随机数是最大的非确定性噪声来源。补丁 `0006-freeze-time-prng-bsd.patch` 在 V8 与 Blink 双侧实现了协同可控的确定性重放：

| 熵源 API | 引擎实现位置 | 确定性机制 |
|---|---|---|
| `Date.now()` / `new Date()` | `v8/src/objects/js-objects.cc`（`JSDate::CurrentTimeValue`） | 由 `--lensku-freeze-time=<ms[+step]>` 开启；通过 `std::atomic<int64_t>` 计数返回 `base_ms + idx * step_ms`（未指定 `+step` 时步长为 `0`）。 |
| `performance.now()` | `third_party/blink/renderer/core/timing/performance.cc` | 调用带锁的 `LenskuNextFrozenPerfNow()`，从 `0.0` 起按 `<step>`（默认 `1.0` ms）单调递增。 |
| `requestAnimationFrame` | `third_party/blink/renderer/core/dom/scripted_animation_controller.cc` | **仅当 `callback_collection_.HasFrameCallback()` 为真**（即确实注册了 JS 回调）时才步进冻结时钟，避免空帧刷屏导致时钟漂移。 |
| `Math.random()` | `v8/src/numbers/math-random.cc`（`MathRandom::RefillCache`） | 由 `--lensku-prng-seed=<seed>` 开启；对 `<seed>` 做 64 位 FNV-1a 哈希并在首次 refill 时注入 V8 xorshift128+ 初始状态。 |
| `crypto.getRandomValues()` | `third_party/blink/renderer/modules/crypto/crypto.cc` | 由带锁 SplitMix64（`LenskuFillDeterministicRandom`）确定性填充字节序列，种子同样来自 `<seed>` 的 FNV-1a 哈希。 |
| `crypto.randomUUID()` | `third_party/blink/renderer/modules/crypto/crypto.cc` | 从 `LenskuFillDeterministicRandom` 取 16 字节，写入 RFC 4122 v4 版本位与变体位后输出标准小写 UUID 字符串。 |

`examples/local-observe/run_demo.py` 已实测验证：使用相同 `--lensku-freeze-time=1700000000000+10 --lensku-prng-seed=lensku-wave1-seed` 启动两次独立 Chromium 进程，产出的时间、随机数、UUID 与熵事件流 100% 逐位一致（`entropy_identical: true`）。

---

## 5. 许可纯洁性、构建合规与安全边界

### 5.1 Apache-2.0 与纯 BSD 补丁边界（0 LGPL）
- Lensku Lab 自研脚本、Python 模块与文档采用 **Apache License 2.0**（见 [`LICENSE`](../LICENSE) 与 [`NOTICE`](../NOTICE)），个人与商业均可自由使用、修改与分发。
- `patches/` 下修改上游 Chromium / Blink / V8 的补丁严格沿用各自原文件的开源许可：Wave 1 共 8 个补丁、触及 **31 个唯一文件**（**4 个新建 BSD-3-Clause** + **22 个上游 BSD-3-Clause** + **5 个上游 BSD-2-Clause**，**0 LGPL 文件**，完整清单见 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)）。
- 涉及 LGPL-2.0-or-later 上游文件（`document.cc`、`xml_http_request.cc`、`dom/events/event.cc`）的 3 个可选探针已刻意移出 Wave 1，确保 Wave 1 零 Copyleft 污染。

### 5.2 自由编解码器与无 DRM 默认构建（`scripts/build.sh`）
`scripts/build.sh` 固化了合规默认 GN 参数：
- `is_chrome_branded=false`、`is_official_build=false`、`is_component_build=true`
- `proprietary_codecs=false`、`ffmpeg_branding="Chromium"`（默认仅启用免专利费编解码器，且 `libffmpeg.so` 动态链接）
- `enable_widevine=false`（不包含、不分发 Widevine CDM）

如需本地自编译 H.264/AAC，可通过环境变量 `ENABLE_PROPRIETARY_CODECS=1` 自行开启并自行承担相应专利合规责任。

### 5.3 安全与使用边界（[`SECURITY.md`](../SECURITY.md)）
- **合法授权范围**：仅用于您拥有或已获明确授权的站点与应用的前端调试、自研排障、Web API 遥测、合规审计及可复现浏览器运行时研究。
- **会话隔离**：`src/session.py` 将每个会话的 UDD、JSONL 与脚本落盘隔离保存在 `LENSKU_LAB_HOME`（默认 `~/.lensku-lab`，目录权限 `0700`、会话元数据 `0600`），并默认附带 `--disable-background-networking`、`--disable-component-update` 与 `--disable-field-trial-config`。
- **数据与沙箱安全**：抓包日志可能包含敏感 Header、Storage 或业务载荷，严禁将真实目标抓包或第三方脚本提交进代码仓；`--no-sandbox` 仅用于缺少用户命名空间权限的受控 Linux 容器，日常宿主机环境应保持 Chromium 沙箱开启。

---

## 6. 在 Lensku 四件套中的协同定位

Lensku Lab 承担 Lensku 生态中的**运行时观测与证据采集**环节，与其他三个开源工具通过标准化文件无缝衔接：

```text
  [1] lensku-lab（运行时观测、解码与差分）
        │  产出动态 JS/Wasm（0004）、JSONL 轨迹、env-bundle.v1（0002 + 0008）、
        │  协议解码结果（decode）与双会话/快照差分报告（diff / diff-snapshot）
        ├──► 捕获的混淆 JS 产物 ──► [2] lensku-ast（AST 反混淆与可执行等价验证）
        ├──► env-bundle.json   ──► [3] lensku-runtime（离线 Node.js 沙箱复现）
        └──► 多档案实机执行     ──► [4] lensku-browser（隔离档案管理与 MCP 自动化）
```
