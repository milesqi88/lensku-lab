# 8 个纯 BSD 补丁、16 个开关与 JSONL 事件 Schema 全鉴

[English](patches-switches-and-schema.md) | [简体中文](patches-switches-and-schema.zh-CN.md)

本文档严格对照公开仓库真实源码，完整列出 Lensku Lab Wave 1 的 **8 个纯 BSD Chromium 149 引擎补丁**、**16 个 `--lensku-*` 启动开关**以及 **全部 12 类探针输出到 `trace.jsonl` 的精确字段 Schema 与真实样例**。

- **锁定上游基线**：纯净上游 Chromium `149.0.7827.200`（Linux Stable x64）+ 内置 V8 子仓
- **补丁许可纯洁性**：共触及 31 个唯一文件（**4 个新建 BSD-3-Clause** + **22 个上游 BSD-3-Clause** + **5 个上游 BSD-2-Clause**，**0 LGPL 文件**，详见 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)）
- **幂等性验证**：`scripts/apply-patches.sh` 在纯净上游 Chromium `149.0.7827.200` 上首次 8/8 零冲突应用，二次运行 8/8 幂等跳过。

---

## 1. 全部 8 个纯 BSD 引擎补丁（`patches/`）

### `0001-trace-common-core.patch` —— 公共 JSONL 落盘、调用栈抓取与控制文件
- **触及文件（4 个，全 BSD-3-Clause）**：
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/platform/BUILD.gn`
  - `third_party/blink/renderer/platform/bindings/lensku_trace_common.h` *（新建）*
  - `third_party/blink/renderer/platform/bindings/lensku_trace_common.cc` *（新建）*
- **核心原理**：
  - 在 `render_process_host_impl.cc` 的 `kSwitchNames` 数组末尾注册 `lensku-trace-out` 与 `lensku-trace-ctrl`，由浏览器进程自动转发至渲染进程。
  - 提供进程安全 `O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC` 写入器（`LenskuTraceWriteJsonl`）、JSON 转义与截断（默认 `max_len=2048`，超长追加 `...[truncated]`）、64 字节十六进制预览（`LenskuTraceBytesHexPreview`）、无副作用 V8 值预览（`LenskuTraceV8ValuePreview`）、V8 调用栈采集（`LenskuTraceCaptureStack`）、`.ctrl` 文件 epoch 检测（100 ms `stat()` 节流），以及供后续补丁共用的确定性 `SplitMix64` PRNG 与冻结时钟原语。

### `0002-trace-env-access.patch` —— WebIDL API 访问观测（`bind_gen`）
- **触及文件（5 个，全 BSD-3-Clause）**：
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/bindings/scripts/bind_gen/interface.py`
  - `third_party/blink/renderer/platform/BUILD.gn`
  - `third_party/blink/renderer/platform/bindings/lensku_trace_env.h` *（新建）*
  - `third_party/blink/renderer/platform/bindings/lensku_trace_env.cc` *（新建）*
- **核心原理**：
  - 在 Blink WebIDL 代码生成器 `bind_gen/interface.py` 的全部 6 处回调生成点（attribute getter/setter、constructor、exposed construct、legacy factory、operation）注入守卫调用 `blink::LenskuTraceEnvRecord(interface, member, access)`。
  - 抓取 1 层 JS 栈顶，自动跳过无 JS 调用者 URL 的引擎内部访问。
  - 默认按 `(caller_url, Interface.member, access)` 去重，并在 `.ctrl` 文件 epoch 变化时自动清空去重表；传入 `--lensku-trace-env-stream` 则改为全量按时序流式记录。

### `0003-trace-net-storage-bsd.patch` —— Fetch、WebSocket 与 Web Storage 观测（纯 BSD）
- **触及文件（4 个：3 BSD-3-Clause，1 BSD-2-Clause）**：
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/core/fetch/global_fetch.cc`
  - `third_party/blink/renderer/modules/websockets/dom_websocket.cc`
  - `third_party/blink/renderer/modules/storage/storage_area.cc` *（BSD-2）*
- **核心原理**：
  - `GlobalFetch::ScopedFetcher::Fetch`：记录请求方法、URL、完整 `HeaderList` 与请求体（字符串正文或 `[ArrayBufferView byteLength=N]` / `[ArrayBuffer byteLength=N]` 长度预览）。
  - `DOMWebSocket::send` 与 `DidReceiveTextMessage`：记录出站（`ws.send`，附 16 帧栈）与入站（`ws.recv`，无栈）文本消息。
  - `StorageArea::getItem` 与 `setItem`：区分 `localStorage` 与 `sessionStorage`，记录键名、键值与 16 帧 JS 调用栈。

### `0004-trace-script-wasm-dump.patch` —— 经典脚本、`eval`/`new Function` 与 Wasm 落盘
- **触及文件（4 个：3 BSD-3-Clause，1 BSD-2-Clause）**：
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/bindings/core/v8/v8_script_runner.cc` *（BSD-2）*
  - `v8/src/codegen/compiler.cc`
  - `v8/src/wasm/wasm-engine.cc`
- **核心原理**：
  - 覆盖经典脚本编译（`V8ScriptRunner::CompileScript`）、动态代码求值（`Compiler::GetFunctionFromEval`，通过 `ONLY_SINGLE_FUNCTION_LITERAL` 区分 `eval` 与 `function`）及 WebAssembly 全路径编译（`WasmEngine::GetOrCreateScript`，含同步/异步/流式/缓存）。
  - 使用 FNV-1a 64 位哈希 + 字节长度命名 `<dir>/<event>_<hash>_<bytes>.{js,wasm}`，通过 `O_CREAT | O_EXCL` 原子去重落盘，同时每次编译均写入 JSONL 索引。
  - V8 侧通过 `/proc/self/cmdline` + `::getpid()` 缓存解析参数（Zygote-safe）。

### `0005-trace-crypto-ipc-fpread.patch` —— SubtleCrypto、`postMessage` IPC 与像素读回
- **触及文件（8 个：6 BSD-3-Clause，2 BSD-2-Clause）**：
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/modules/crypto/subtle_crypto.cc`
  - `third_party/blink/renderer/core/frame/dom_window.cc`
  - `third_party/blink/renderer/core/workers/dedicated_worker.cc`
  - `third_party/blink/renderer/core/workers/dedicated_worker_global_scope.cc`
  - `third_party/blink/renderer/core/html/canvas/html_canvas_element.cc` *（BSD-2）*
  - `third_party/blink/renderer/modules/canvas/canvas2d/base_rendering_context_2d.cc`
  - `third_party/blink/renderer/modules/webgl/webgl_rendering_context_base.cc` *（BSD-2）*
- **核心原理**：
  - **SubtleCrypto**：追踪 `encrypt`、`decrypt`、`sign`、`digest`、`importKey`（附加 `format`），输出算法名、字节长度与前 64 字节 hex 预览。
  - **IPC**：追踪 `window.postMessage`（附加 `targetOrigin`）、`worker.postMessage` 与 `workerSelf.postMessage`，使用无副作用 `LenskuTraceV8ValuePreview` 预览消息内容。
  - **像素读回**：纯被动记录 `canvas.toDataURL`、`canvas.getImageData` 与 `webgl.readPixels` 的尺寸/坐标与调用栈，**不对任何像素数据做修改**。

### `0006-freeze-time-prng-bsd.patch` —— 确定性时钟冻结与随机数重放（纯 BSD）
- **触及文件（6 个：5 BSD-3-Clause，1 BSD-2-Clause）**：
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `v8/src/numbers/math-random.cc`
  - `v8/src/objects/js-objects.cc`
  - `third_party/blink/renderer/core/dom/scripted_animation_controller.cc` *（BSD-2）*
  - `third_party/blink/renderer/core/timing/performance.cc`
  - `third_party/blink/renderer/modules/crypto/crypto.cc`
- **核心原理**：
  - 冻结并可控步进 `JSDate::CurrentTimeValue`、`Performance::now` 以及存在真实 JS 回调时的 `requestAnimationFrame`。
  - 以 `<seed>` 的 64 位 FNV-1a 哈希确定性初始化 V8 `MathRandom::RefillCache` 与 Blink `Crypto::getRandomValues` / `Crypto::randomUUID`（RFC 4122 v4）。
  - 开启 `--lensku-trace-entropy` 时同步向 JSONL 输出熵流事件。

### `0007-trace-json-codec-beacon.patch` —— JSON、编解码与 Beacon 观测
- **触及文件（6 个，全 BSD-3-Clause）**：
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `v8/src/builtins/builtins-json.cc`
  - `third_party/blink/renderer/core/frame/universal_global_scope.cc`
  - `third_party/blink/renderer/modules/encoding/text_encoder.cc`
  - `third_party/blink/renderer/modules/encoding/text_decoder.cc`
  - `third_party/blink/renderer/modules/beacon/navigator_beacon.cc`
- **核心原理**：
  - 在 V8 内置函数 `BUILTIN(JsonParse)` / `BUILTIN(JsonStringify)` 层直接记录 JSON 序列化/反序列化明文。
  - 在 Blink 层记录 `btoa` / `atob`、`TextEncoder.encode`、`TextDecoder.decode` 与 `navigator.sendBeacon`（复用 `--lensku-trace-net` 开关）。

### `0008-trace-env-values-absent-desc.patch` —— V8 宿主真值、缺省探测与描述符检查
- **触及文件（3 个，全 BSD-3-Clause）**：
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `v8/src/objects/objects.cc`
  - `v8/src/objects/js-objects.cc`
- **核心原理**：
  - 仅针对宿主接收者（`JSGlobalProxy`、`JSGlobalObject` 及 Blink `JSApiWrapperObject`）。
  - 在 `Object::GetProperty` 缺失分支记录 `absent`（`exists: false`），在 `Object::GetPropertyWithAccessor` 返回点记录实际值 `get`（无副作用序列化基础类型与长度 <=16 的数组）。
  - 在 `JSReceiver::GetOwnPropertyDescriptor` 记录宿主对象与原型的属性描述符检查（`exists`、`configurable`、`enumerable`、`has_get`、`has_set`、`writable`）。
  - 去重表上限 `65,536` 条，`objects.cc` 同样响应 `.ctrl` epoch 重置。

---

## 2. 全部 16 个 `--lensku-*` 启动开关

| 开关 | 参数语法 | 过滤与行为语义 | 所属补丁 |
|---|---|---|---|
| `--lensku-trace-out` | `--lensku-trace-out=<path>` | 结构化 JSONL 落盘路径。未设时 Blink 探针退化为 `LOG(ERROR)`，V8 探针不写文件。 | `0001` |
| `--lensku-trace-ctrl` | `--lensku-trace-ctrl=<path>` | 控制文件路径（100 ms 节流 `stat()`）；mtime/size 变更时清空 `env` 与 `envval` 去重缓存。 | `0001` |
| `--lensku-trace-env` | `--lensku-trace-env[=<substr>]` | 开启 WebIDL `get`/`set`/`call` 追踪；带值按调用脚本 URL 子串过滤。 | `0002` |
| `--lensku-trace-env-stream` | `--lensku-trace-env-stream` | 布尔开关；关闭 `env` 去重，按时间顺序输出全部 WebIDL 访问。 | `0002` |
| `--lensku-trace-net` | `--lensku-trace-net[=<substr>]` | 追踪 `fetch`、`ws.send`、`ws.recv`、`navigator.sendBeacon`；带值匹配 URL、headers、body/data（或 `"sendBeacon"`）。 | `0003`, `0007` |
| `--lensku-trace-storage` | `--lensku-trace-storage[=<substr>]` | 追踪 `localStorage`/`sessionStorage` `getItem`/`setItem`；带值匹配 key 或 value。 | `0003` |
| `--lensku-trace-script` | `--lensku-trace-script=<dir>` | 落盘目录；自动创建并去重保存 `.js`（`compile`/`eval`/`function`）与 `.wasm` 产物。 | `0004` |
| `--lensku-trace-crypto` | `--lensku-trace-crypto[=<substr>]` | 追踪 `SubtleCrypto` 5 类操作；带值匹配操作名、算法名或 hex 预览。 | `0005` |
| `--lensku-trace-ipc` | `--lensku-trace-ipc[=<substr>]` | 追踪 `window`/`worker`/`workerSelf.postMessage`；带值匹配事件名、`targetOrigin` 或消息预览。 | `0005` |
| `--lensku-trace-readback` | `--lensku-trace-readback[=<substr>]` | 追踪 `canvas.toDataURL`、`canvas.getImageData`、`webgl.readPixels`；带值匹配事件名（`toDataURL` 同时匹配 MIME）。 | `0005` |
| `--lensku-freeze-time` | `--lensku-freeze-time=<ms[+step]>` | 冻结 `Date.now` 于 `<ms>` 每次递增 `<step>`（默认 `0` ms）；`performance.now` 与 `rAF` 从 `0.0` 起按 `<step>`（默认 `1.0` ms）递增。 | `0006` |
| `--lensku-prng-seed` | `--lensku-prng-seed=<seed>` | 非空种子字符串，经 64 位 FNV-1a 哈希后驱动 `Math.random`、`crypto.getRandomValues` 与 `crypto.randomUUID`。 | `0006` |
| `--lensku-trace-entropy` | `--lensku-trace-entropy[=<substr>]` | 追踪时间与随机源调用；带值过滤 `Date.now`（按 caller URL 或 `"Date.now"`）、`performance.now` 与 `crypto.*`（`Math.random.refill` 开启即记）。 | `0006` |
| `--lensku-trace-json` | `--lensku-trace-json[=<substr>]` | V8 层追踪 `JSON.parse` 与 `JSON.stringify`；带值按 JSON 文本子串过滤。 | `0007` |
| `--lensku-trace-codec` | `--lensku-trace-codec[=<substr>]` | 追踪 `btoa`、`atob`、`TextEncoder.encode`、`TextDecoder.decode`；带值匹配 API 名或输入/输出文本。 | `0007` |
| `--lensku-trace-env-values` | `--lensku-trace-env-values[=<substr>]` | V8 层追踪宿主属性返回值、缺省探测与描述符检查；带值匹配 caller URL 或 `Receiver.prop`。 | `0008` |

---

## 3. 全部 12 类探针精确 JSONL Schema 与样例

引擎写入 `--lensku-trace-out` 的每一行均为独立 JSON 对象，公共信封如下：

```json
{
  "ts": 1700000000123,
  "pid": 12345,
  "probe": "<probe_name>",
  "event": "<event_name>",
  "...probe_fields": "...",
  "stack": [{ "fn": "run", "url": "http://127.0.0.1:8000/app.js", "line": 42, "col": 10 }]
}
```

> **关于 `examples/sample-trace/` 的说明**：仓库内置的 [`examples/sample-trace/run-a.jsonl`](../examples/sample-trace/run-a.jsonl) 与 `run-b.jsonl` 是用于免编译 CLI 演示的极简合成夹具（省略了 `ts`/`pid`/`stack` 并简化了部分键名）。下文列出的是 **C++ 补丁在实机运行中实际输出的精确 Schema**。

### 3.1 `env`（补丁 `0002`）
- **事件**：`"get"` | `"set"` | `"call"` · **调用栈**：无（顶帧已平铺）
- **字段**：`interface`（<=128）、`member`（<=128）、`access`、`caller`（<=512）、`line`（int）、`col`（int）、可选 `fn`（<=128）
```json
{"ts":1798382380100,"pid":4210,"probe":"env","event":"get","interface":"Navigator","member":"userAgent","access":"get","caller":"http://127.0.0.1:8000/probe.html","line":25,"col":24,"fn":"runLenskuProbe"}
```

### 3.2 `envval`（补丁 `0008`）
- **事件**：`"get"` | `"absent"` | `"descriptor"` · **调用栈**：无
- **`get` / `absent` 字段**：`receiver`、`prop`、`exists`（bool）、`val_type`（`"undefined"|"null"|"boolean"|"number"|"string"|"array"|"function"|"object"|"absent"`）、`val`（基础值、<=16 元素数组、`"[Array]"`、`"[Function]"`、`"[Object]"` 或 `null`）、`url`、`line`
- **`descriptor` 字段**：`receiver`、`prop`、`exists`、`configurable`、`enumerable`、`has_get`、`has_set`、`writable`（均为 bool）、`url`、`line`
```json
{"ts":1798382380102,"pid":4210,"probe":"envval","event":"get","receiver":"Window","prop":"navigator","exists":true,"val_type":"object","val":"[Object]","url":"http://127.0.0.1:8000/probe.html","line":25}
{"ts":1798382380103,"pid":4210,"probe":"envval","event":"absent","receiver":"Window","prop":"_lensku_absent_probe","exists":false,"val_type":"absent","val":null,"url":"http://127.0.0.1:8000/probe.html","line":27}
{"ts":1798382380104,"pid":4210,"probe":"envval","event":"descriptor","receiver":"Navigator","prop":"userAgent","exists":true,"configurable":true,"enumerable":true,"has_get":true,"has_set":false,"writable":false,"url":"http://127.0.0.1:8000/probe.html","line":28}
```

### 3.3 `net`（补丁 `0003` 与 `0007`）
- **事件**：`"fetch"`（16 帧栈）| `"ws.send"`（16 帧栈）| `"ws.recv"`（无栈）| `"navigator.sendBeacon"`（16 帧栈）
- **字段**：
  - `fetch`：`method`（<=32）、`url`（<=2048）、`headers`（对象，键 <=128、值 <=512）、可选 `body`（<=1024）
  - `ws.send` / `ws.recv`：`url`（<=2048）、`type`（`"text"`）、`length`（int）、`data`（<=1024）
  - `navigator.sendBeacon`：`method`（`"POST"`）、`url`（<=2048）、`body`（<=1024）
```json
{"ts":1798382380120,"pid":4210,"probe":"net","event":"fetch","method":"POST","url":"http://127.0.0.1:8000/api/echo","headers":{"content-type":"application/json","x-lensku-demo":"wave1"},"body":"{\"hello\":\"lensku-fetch-body\"}","stack":[{"fn":"runLenskuProbe","url":"http://127.0.0.1:8000/probe.html","line":69,"col":29}]}
{"ts":1798382380125,"pid":4210,"probe":"net","event":"ws.send","url":"ws://127.0.0.1:8001/ws","type":"text","length":14,"data":"lensku-ws-ping","stack":[...]}
{"ts":1798382380128,"pid":4210,"probe":"net","event":"ws.recv","url":"ws://127.0.0.1:8001/ws","type":"text","length":19,"data":"echo:lensku-ws-ping"}
{"ts":1798382380130,"pid":4210,"probe":"net","event":"navigator.sendBeacon","method":"POST","url":"http://127.0.0.1:8000/api/beacon","body":"lensku-beacon-payload","stack":[...]}
```

### 3.4 `storage`（补丁 `0003`）
- **事件**：`"getItem"` | `"setItem"` · **调用栈**：16 帧
- **字段**：`area`（`"localStorage"` | `"sessionStorage"`）、`key`（<=256）、`value`（<=1024）
```json
{"ts":1798382380110,"pid":4210,"probe":"storage","event":"setItem","area":"localStorage","key":"lensku_demo_key","value":"lensku_demo_value","stack":[...]}
```

### 3.5 `script` 与 `wasm`（补丁 `0004`）
- **`script` 事件**：`"compile"` | `"eval"` | `"function"` · **调用栈**：12 帧
  - **字段**：可选 `url`（`compile` 事件附带，<=1024）、`hash`（16 位 FNV-1a hex）、`bytes`（int）、`file`（落盘绝对路径，<=1024）、`preview`（前 200 字节）
- **`wasm` 事件**：`"compile"` · **调用栈**：12 帧
  - **字段**：`url`（<=1024）、`hash`（16 位 hex）、`bytes`（int）、`file`（`.wasm` 落盘路径，<=1024）
```json
{"ts":1798382380115,"pid":4210,"probe":"script","event":"eval","hash":"8f1c9a0d12345678","bytes":7,"file":"/tmp/scripts/eval_8f1c9a0d12345678_7.js","preview":"21 + 21","stack":[...]}
{"ts":1798382380118,"pid":4210,"probe":"wasm","event":"compile","url":"","hash":"3a7b0e2198765432","bytes":8,"file":"/tmp/scripts/wasm_3a7b0e2198765432_8.wasm","stack":[...]}
```

### 3.6 `crypto`（补丁 `0005`）
- **事件**：`"encrypt"` | `"decrypt"` | `"sign"` | `"digest"` | `"importKey"` · **调用栈**：16 帧
- **字段**：`algorithm`（<=64）、`bytes`（int）、`hex`（前 64 字节 hex，超长带 `...`）；`importKey` 额外含 `format`（<=32，如 `"raw"`、`"jwk"`）
```json
{"ts":1798382380112,"pid":4210,"probe":"crypto","event":"digest","algorithm":"SHA-256","bytes":17,"hex":"6c656e736b752d746578742d636f646563","stack":[...]}
```

### 3.7 `ipc`（补丁 `0005`）
- **事件**：`"window.postMessage"` | `"worker.postMessage"` | `"workerSelf.postMessage"` · **调用栈**：16 帧
- **字段**：`message`（<=512，无副作用 V8 预览）；`window.postMessage` 额外含 `targetOrigin`（<=256）
```json
{"ts":1798382380113,"pid":4210,"probe":"ipc","event":"window.postMessage","targetOrigin":"*","message":"lensku-ipc-hello","stack":[...]}
```

### 3.8 `readback`（补丁 `0005`）
- **事件**：`"canvas.toDataURL"` | `"canvas.getImageData"` | `"webgl.readPixels"` · **调用栈**：16 帧
- **字段**：
  - `canvas.toDataURL`：`width`、`height`（int）、`mime`（<=64）
  - `canvas.getImageData`：`sx`、`sy`、`sw`、`sh`（int）
  - `webgl.readPixels`：`x`、`y`、`width`、`height`（int）
```json
{"ts":1798382380114,"pid":4210,"probe":"readback","event":"canvas.getImageData","sx":0,"sy":0,"sw":4,"sh":4,"stack":[...]}
```

### 3.9 `entropy`（补丁 `0006`）
- **事件与字段**：
  - `Date.now`（8 帧栈）：`value`（int64 毫秒）
  - `performance.now`（8 帧栈）：`value`（`%.6f` 浮点）
  - `Math.random.refill`（无栈）：`first`（缓存首批首个浮点值）、`seeded`（bool）
  - `crypto.getRandomValues`（12 帧栈）：`bytes`（int）、`hex`（<=64B hex）、`seeded`（bool）
  - `crypto.randomUUID`（12 帧栈）：`value`（UUID 字符串）、`seeded`（bool）
```json
{"ts":1798382380095,"pid":4210,"probe":"entropy","event":"Date.now","value":1700000000000,"stack":[...]}
{"ts":1798382380096,"pid":4210,"probe":"entropy","event":"Math.random.refill","first":0.1539221828894295,"seeded":true}
{"ts":1798382380097,"pid":4210,"probe":"entropy","event":"crypto.randomUUID","value":"263aaa1d-51ab-4abb-acf5-0621ab473c64","seeded":true,"stack":[...]}
```

### 3.10 `json`（补丁 `0007`）
- **事件**：`"JSON.parse"` | `"JSON.stringify"` · **调用栈**：16 帧
- **字段**：`bytes`（int）、`text`（<=1024）
```json
{"ts":1798382380111,"pid":4210,"probe":"json","event":"JSON.stringify","bytes":56,"text":"{\"marker\":\"lensku-json-demo\",\"uuid\":\"263aaa1d-...\"}","stack":[...]}
```

### 3.11 `codec`（补丁 `0007`）
- **事件**：`"btoa"` | `"atob"` | `"TextEncoder.encode"` | `"TextDecoder.decode"` · **调用栈**：16 帧
- **字段**：
  - `btoa` / `atob`：`input`（<=1024）、`output`（<=1024）
  - `TextEncoder.encode`：`bytes`（int）、`input`（<=1024）
  - `TextDecoder.decode`：`bytes`（int）、`output`（<=1024）
```json
{"ts":1798382380111,"pid":4210,"probe":"codec","event":"btoa","input":"lensku-codec-demo","output":"bGVuc2t1LWNvZGVjLWRlbW8=","stack":[...]}
```

---

## 4. Wave 1 公开边界与未包含能力规划

为确保 Wave 1 保持 **100% 纯 BSD（0 LGPL）**、独立适配纯净上游 Chromium `149.0.7827.200` 且聚焦纯被动观测与确定性重放，以下能力**明确不在 Wave 1 内**：

| 未纳入项 | Wave 1 排除原因 | 后续规划 |
|---|---|---|
| `document.cookie` 写栈（`document.cc`） | 上游文件许可为 **LGPL-2.0-or-later** | Wave 2 独立 `patches/lgpl/` 目录 |
| `XMLHttpRequest` 观测（`xml_http_request.cc`） | 上游文件许可为 **LGPL-2.0-or-later**（Wave 1 已覆盖纯 BSD 的 `fetch`/`WebSocket`/`sendBeacon`） | Wave 2 `patches/lgpl/` |
| `Event.timeStamp` 冻结（`dom/events/event.cc`） | 上游文件许可为 **LGPL-2.0-or-later**（Wave 1 已覆盖 `Date.now`/`performance.now`/`rAF`） | Wave 2 `patches/lgpl/` |
| 主动调试 / 编译期本地脚本覆盖补丁 | 属于主动干预而非纯被动遥测 | Wave 2 |
| 本地 `127.0.0.1` WebUI Inspector 与 MCP Server | 保持 Wave 1 纯标准库极简 CLI 形态 | Wave 2 |
| 预编译安装包与 `CREDITS.html` 发布流水线 | Wave 1 仅提供 Linux x64 源码构建脚手架 | Wave 3 |
