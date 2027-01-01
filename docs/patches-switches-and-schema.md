# Engine Patches, Switches & JSONL Event Schema

[English](patches-switches-and-schema.md) | [简体中文](patches-switches-and-schema.zh-CN.md)

This document is the authoritative, source-verified reference for Lensku Lab Wave 1's **8 pure-BSD Chromium 149 patches**, **16 `--lensku-*` command-line switches**, and **exact JSONL schemas emitted by all 12 probes**.

- **Pinned Upstream Base:** Chromium `149.0.7827.200` (Linux Stable x64) + bundled V8 submodule
- **Patch License Purity:** 31 unique files touched (**4 newly created BSD-3-Clause**, **22 upstream BSD-3-Clause**, **5 upstream BSD-2-Clause**, **0 LGPL files** — see [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md))
- **Idempotency:** `scripts/apply-patches.sh` applies 8/8 patches cleanly on pure upstream Chromium `149.0.7827.200` and skips 8/8 on repeat invocation.

---

## 1. All 8 Pure-BSD Engine Patches (`patches/`)

### `0001-trace-common-core.patch` — Core JSONL Writer, Stack Capture & Control File
- **Files (4, all BSD-3-Clause):**
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/platform/BUILD.gn`
  - `third_party/blink/renderer/platform/bindings/lensku_trace_common.h` *(new)*
  - `third_party/blink/renderer/platform/bindings/lensku_trace_common.cc` *(new)*
- **Mechanism:**
  - Anchors `lensku-trace-out` and `lensku-trace-ctrl` at the end of `kSwitchNames` in `render_process_host_impl.cc` for automatic browser-to-renderer forwarding.
  - Implements process-safe `O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC` JSONL emission (`LenskuTraceWriteJsonl`), JSON string escaping with configurable truncation (`LenskuTraceJsonEscape`, default `max_len=2048`, appending `...[truncated]`), binary hex preview (`LenskuTraceBytesHexPreview`, default `64` bytes), side-effect-free V8 value preview (`LenskuTraceV8ValuePreview`), V8 stack capture (`LenskuTraceCaptureStack`), `.ctrl` file epoch tracking (`LenskuTraceCtrlEpoch`, 100 ms `stat()` throttle), and shared deterministic PRNG (`SplitMix64`) / frozen performance clock helpers.

### `0002-trace-env-access.patch` — WebIDL API Access Telemetry (`bind_gen`)
- **Files (5, all BSD-3-Clause):**
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/bindings/scripts/bind_gen/interface.py`
  - `third_party/blink/renderer/platform/BUILD.gn`
  - `third_party/blink/renderer/platform/bindings/lensku_trace_env.h` *(new)*
  - `third_party/blink/renderer/platform/bindings/lensku_trace_env.cc` *(new)*
- **Mechanism:**
  - Adds `make_lensku_trace_env(cg_context)` into Blink's WebIDL code generator across all 6 callback definition sites (`make_attribute_get_callback_def`, `make_attribute_set_callback_def`, `make_constructor_function_def`, `make_exposed_construct_callback_def`, `make_legacy_factory_function_property_callback_def`, `make_operation_function_def`).
  - Captures top JS frame (`max_frames=1`); skips internal engine accesses with no JS caller URL.
  - Default mode deduplicates per `(caller_url, Interface.member, access)` and clears the deduplication set whenever `LenskuTraceCtrlEpoch()` changes; `--lensku-trace-env-stream` disables deduplication.

### `0003-trace-net-storage-bsd.patch` — Fetch, WebSocket & Web Storage Telemetry (BSD)
- **Files (4: 3 BSD-3-Clause, 1 BSD-2-Clause):**
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/core/fetch/global_fetch.cc`
  - `third_party/blink/renderer/modules/websockets/dom_websocket.cc`
  - `third_party/blink/renderer/modules/storage/storage_area.cc` *(BSD-2)*
- **Mechanism:**
  - `GlobalFetch::ScopedFetcher::Fetch`: captures HTTP method, URL, full `HeaderList`, and request body (UTF-8 string or `[ArrayBufferView byteLength=N]` / `[ArrayBuffer byteLength=N]` preview).
  - `DOMWebSocket::send` & `DidReceiveTextMessage`: captures outbound (`ws.send`, with 16-frame stack) and inbound (`ws.recv`, no stack) text frames.
  - `StorageArea::getItem` & `setItem`: distinguishes `localStorage` vs. `sessionStorage` and logs key, value, and 16-frame JS call stack.

### `0004-trace-script-wasm-dump.patch` — Script, `eval`/`new Function` & Wasm Capture
- **Files (4: 3 BSD-3-Clause, 1 BSD-2-Clause):**
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/bindings/core/v8/v8_script_runner.cc` *(BSD-2)*
  - `v8/src/codegen/compiler.cc`
  - `v8/src/wasm/wasm-engine.cc`
- **Mechanism:**
  - Hooks classic script compilation (`V8ScriptRunner::CompileScript`), dynamic JS evaluation (`Compiler::GetFunctionFromEval`, separating `eval` vs. `function` via `ONLY_SINGLE_FUNCTION_LITERAL`), and WebAssembly module compilation (`WasmEngine::GetOrCreateScript`, covering Sync/Async/Streaming/Cache paths).
  - Writes artifacts atomically with `O_WRONLY | O_CREAT | O_EXCL` under `<dir>/<event>_<fnv1a64_hex>_<bytes>.{js,wasm}` so identical sources are stored once on disk while every compilation event is logged to JSONL.
  - V8 hooks parse `/proc/self/cmdline` with PID-keyed caching (Zygote-safe).

### `0005-trace-crypto-ipc-fpread.patch` — SubtleCrypto, `postMessage` IPC & Readbacks
- **Files (8: 6 BSD-3-Clause, 2 BSD-2-Clause):**
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `third_party/blink/renderer/modules/crypto/subtle_crypto.cc`
  - `third_party/blink/renderer/core/frame/dom_window.cc`
  - `third_party/blink/renderer/core/workers/dedicated_worker.cc`
  - `third_party/blink/renderer/core/workers/dedicated_worker_global_scope.cc`
  - `third_party/blink/renderer/core/html/canvas/html_canvas_element.cc` *(BSD-2)*
  - `third_party/blink/renderer/modules/canvas/canvas2d/base_rendering_context_2d.cc`
  - `third_party/blink/renderer/modules/webgl/webgl_rendering_context_base.cc` *(BSD-2)*
- **Mechanism:**
  - **SubtleCrypto**: hooks `encrypt`, `decrypt`, `sign`, `digest`, and `importKey` (adding key `format`), logging algorithm name, input byte length, and up to 64 bytes of hex preview.
  - **IPC**: hooks `DOMWindow::postMessage` (with `targetOrigin`), `DedicatedWorker::postMessage`, and `DedicatedWorkerGlobalScope::postMessage` using side-effect-free `LenskuTraceV8ValuePreview`.
  - **Pixel Readbacks**: purely passive hooks on `HTMLCanvasElement::toDataURL`, `BaseRenderingContext2D::getImageDataInternal`, and `WebGLRenderingContextBase::ReadPixelsHelper` (zero pixel mutation).

### `0006-freeze-time-prng-bsd.patch` — Deterministic Clock & PRNG Replay (BSD)
- **Files (6: 5 BSD-3-Clause, 1 BSD-2-Clause):**
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `v8/src/numbers/math-random.cc`
  - `v8/src/objects/js-objects.cc`
  - `third_party/blink/renderer/core/dom/scripted_animation_controller.cc` *(BSD-2)*
  - `third_party/blink/renderer/core/timing/performance.cc`
  - `third_party/blink/renderer/modules/crypto/crypto.cc`
- **Mechanism:**
  - Freezes and steps `JSDate::CurrentTimeValue`, `Performance::now`, and `ScriptedAnimationController::ExecuteFrameCallbacks` (stepping only when real JS callbacks are queued).
  - Seeds V8 `MathRandom::RefillCache` (xorshift128+ state initialized from FNV-1a of `<seed>`) and Blink `Crypto::getRandomValues` / `Crypto::randomUUID` (SplitMix64).
  - Emits `entropy` JSONL events whenever `--lensku-trace-entropy` is enabled.

### `0007-trace-json-codec-beacon.patch` — JSON, Base64, TextEncoder/Decoder & Beacon
- **Files (6, all BSD-3-Clause):**
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `v8/src/builtins/builtins-json.cc`
  - `third_party/blink/renderer/core/frame/universal_global_scope.cc`
  - `third_party/blink/renderer/modules/encoding/text_encoder.cc`
  - `third_party/blink/renderer/modules/encoding/text_decoder.cc`
  - `third_party/blink/renderer/modules/beacon/navigator_beacon.cc`
- **Mechanism:**
  - Hooks V8 `BUILTIN(JsonParse)` and `BUILTIN(JsonStringify)` directly inside V8.
  - Hooks `UniversalGlobalScope::btoa` / `atob`, `TextEncoder::encode`, and `TextDecoder::Decode`.
  - Hooks `NavigatorBeacon::SendBeaconImpl` under `--lensku-trace-net` (handling `USVString`, `URLSearchParams`, `ArrayBufferView`, `ArrayBuffer`, and `[Blob/FormData/Stream]` previews).

### `0008-trace-env-values-absent-desc.patch` — V8 Host Values, Absent Lookups & Descriptors
- **Files (3, all BSD-3-Clause):**
  - `content/browser/renderer_host/render_process_host_impl.cc`
  - `v8/src/objects/objects.cc`
  - `v8/src/objects/js-objects.cc`
- **Mechanism:**
  - Targets host receivers (`JSGlobalProxy`, `JSGlobalObject`, and Blink `JSApiWrapperObject` instances).
  - Hooks `Object::GetProperty` missing-property branch (`event: "absent"`, `exists: false`) and `Object::GetPropertyWithAccessor` return paths (`event: "get"`, serializing primitives/strings/small arrays without calling JS).
  - Hooks `JSReceiver::GetOwnPropertyDescriptor` (`event: "descriptor"`) for non-plain objects and host wrappers, recording `exists`, `configurable`, `enumerable`, `has_get`, `has_set`, and `writable`.
  - Deduplicates per `(event, Receiver.prop)` (capped at `65,536` entries) with `.ctrl` epoch reset on `objects.cc`.

---

## 2. All 16 `--lensku-*` Command-Line Switches

| Switch | Syntax | Filter / Value Semantics | Patch(es) |
|---|---|---|---|
| `--lensku-trace-out` | `--lensku-trace-out=<path>` | Required for JSONL file output. When omitted, Blink probes fall back to `LOG(ERROR)` and V8 probes do not write files. | `0001` |
| `--lensku-trace-ctrl` | `--lensku-trace-ctrl=<path>` | Control file polled via `stat()` (100 ms throttle); mtime/size change clears `env` and `envval` dedup sets. | `0001` |
| `--lensku-trace-env` | `--lensku-trace-env[=<substr>]` | Enables WebIDL `get`/`set`/`call` logging. Optional `<substr>` filters by JS caller URL substring. | `0002` |
| `--lensku-trace-env-stream` | `--lensku-trace-env-stream` | Boolean flag; disables `env` deduplication to stream every WebIDL call chronologically. | `0002` |
| `--lensku-trace-net` | `--lensku-trace-net[=<substr>]` | Enables `fetch`, `ws.send`, `ws.recv`, `navigator.sendBeacon`. Optional `<substr>` matches URL, headers, or body/data (or `"sendBeacon"`). | `0003`, `0007` |
| `--lensku-trace-storage` | `--lensku-trace-storage[=<substr>]` | Enables `localStorage`/`sessionStorage` `getItem`/`setItem`. Optional `<substr>` matches key or value. | `0003` |
| `--lensku-trace-script` | `--lensku-trace-script=<dir>` | Output directory for deduplicated `.js` (`compile`, `eval`, `function`) and `.wasm` artifacts. | `0004` |
| `--lensku-trace-crypto` | `--lensku-trace-crypto[=<substr>]` | Enables `SubtleCrypto` logging. Optional `<substr>` matches operation name, algorithm name, or hex preview. | `0005` |
| `--lensku-trace-ipc` | `--lensku-trace-ipc[=<substr>]` | Enables `window`/`worker`/`workerSelf.postMessage`. Optional `<substr>` matches event name, `targetOrigin`, or message preview. | `0005` |
| `--lensku-trace-readback` | `--lensku-trace-readback[=<substr>]` | Enables `canvas.toDataURL`, `canvas.getImageData`, `webgl.readPixels`. Optional `<substr>` matches event name (or MIME for `toDataURL`). | `0005` |
| `--lensku-freeze-time` | `--lensku-freeze-time=<ms[+step]>` | Freezes `Date.now` at `<ms>` stepping by `<step>` (default `0` ms) per call; `performance.now` & `rAF` start at `0.0` stepping by `<step>` (default `1.0` ms). | `0006` |
| `--lensku-prng-seed` | `--lensku-prng-seed=<seed>` | Non-empty string hashed with 64-bit FNV-1a to seed `Math.random`, `crypto.getRandomValues`, and `crypto.randomUUID`. | `0006` |
| `--lensku-trace-entropy` | `--lensku-trace-entropy[=<substr>]` | Enables entropy event logging. Optional `<substr>` filters `Date.now` (caller URL or `"Date.now"`), `performance.now`, and `crypto.*` events (`Math.random.refill` logs whenever enabled). | `0006` |
| `--lensku-trace-json` | `--lensku-trace-json[=<substr>]` | Enables V8 `JSON.parse` & `JSON.stringify` logging. Optional `<substr>` matches serialized JSON text. | `0007` |
| `--lensku-trace-codec` | `--lensku-trace-codec[=<substr>]` | Enables `btoa`, `atob`, `TextEncoder.encode`, `TextDecoder.decode`. Optional `<substr>` matches API name or input/output text. | `0007` |
| `--lensku-trace-env-values` | `--lensku-trace-env-values[=<substr>]` | Enables V8 host property value, absent lookup, and descriptor logging. Optional `<substr>` matches caller URL or `Receiver.prop`. | `0008` |

---

## 3. Exact JSONL Event Schemas (All 12 Probes)

Every C++-emitted line in `--lensku-trace-out` is a self-contained JSON object with a shared envelope:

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

> **Note on `examples/sample-trace/`:** The bundled fixtures in [`examples/sample-trace/run-a.jsonl`](../examples/sample-trace/run-a.jsonl) and `run-b.jsonl` are minimal synthetic samples for zero-compile CLI demonstrations (omitting `ts`/`pid`/`stack` and using abbreviated fields). The tables and JSON examples below document the **exact live output emitted by the C++ patches**.

### 3.1 `env` (Patch `0002`)
- **Events:** `"get"` | `"set"` | `"call"` · **Stack:** omitted (top frame embedded directly)
- **Fields:** `interface` (str, <=128), `member` (str, <=128), `access` (str), `caller` (str, <=512), `line` (int), `col` (int), optional `fn` (str, <=128)
```json
{"ts":1798382380100,"pid":4210,"probe":"env","event":"get","interface":"Navigator","member":"userAgent","access":"get","caller":"http://127.0.0.1:8000/probe.html","line":25,"col":24,"fn":"runLenskuProbe"}
```

### 3.2 `envval` (Patch `0008`)
- **Events:** `"get"` | `"absent"` | `"descriptor"` · **Stack:** omitted
- **Fields (`get` / `absent`):** `receiver` (str), `prop` (str), `exists` (bool), `val_type` (`"undefined"|"null"|"boolean"|"number"|"string"|"array"|"function"|"object"|"absent"`), `val` (JSON primitive, small array <=16 items, `"[Array]"`, `"[Function]"`, `"[Object]"`, or `null`), `url` (str), `line` (int)
- **Fields (`descriptor`):** `receiver`, `prop`, `exists`, `configurable`, `enumerable`, `has_get`, `has_set`, `writable` (all bool), `url`, `line`
```json
{"ts":1798382380102,"pid":4210,"probe":"envval","event":"get","receiver":"Window","prop":"navigator","exists":true,"val_type":"object","val":"[Object]","url":"http://127.0.0.1:8000/probe.html","line":25}
{"ts":1798382380103,"pid":4210,"probe":"envval","event":"absent","receiver":"Window","prop":"_lensku_absent_probe","exists":false,"val_type":"absent","val":null,"url":"http://127.0.0.1:8000/probe.html","line":27}
{"ts":1798382380104,"pid":4210,"probe":"envval","event":"descriptor","receiver":"Navigator","prop":"userAgent","exists":true,"configurable":true,"enumerable":true,"has_get":true,"has_set":false,"writable":false,"url":"http://127.0.0.1:8000/probe.html","line":28}
```

### 3.3 `net` (Patches `0003` & `0007`)
- **Events:** `"fetch"` (stack 16) | `"ws.send"` (stack 16) | `"ws.recv"` (no stack) | `"navigator.sendBeacon"` (stack 16)
- **Fields:**
  - `fetch`: `method` (<=32), `url` (<=2048), `headers` (object, key <=128, val <=512), optional `body` (<=1024)
  - `ws.send` / `ws.recv`: `url` (<=2048), `type` (`"text"`), `length` (int), `data` (<=1024)
  - `navigator.sendBeacon`: `method` (`"POST"`), `url` (<=2048), `body` (<=1024)
```json
{"ts":1798382380120,"pid":4210,"probe":"net","event":"fetch","method":"POST","url":"http://127.0.0.1:8000/api/echo","headers":{"content-type":"application/json","x-lensku-demo":"wave1"},"body":"{\"hello\":\"lensku-fetch-body\"}","stack":[{"fn":"runLenskuProbe","url":"http://127.0.0.1:8000/probe.html","line":69,"col":29}]}
{"ts":1798382380125,"pid":4210,"probe":"net","event":"ws.send","url":"ws://127.0.0.1:8001/ws","type":"text","length":14,"data":"lensku-ws-ping","stack":[...]}
{"ts":1798382380128,"pid":4210,"probe":"net","event":"ws.recv","url":"ws://127.0.0.1:8001/ws","type":"text","length":19,"data":"echo:lensku-ws-ping"}
{"ts":1798382380130,"pid":4210,"probe":"net","event":"navigator.sendBeacon","method":"POST","url":"http://127.0.0.1:8000/api/beacon","body":"lensku-beacon-payload","stack":[...]}
```

### 3.4 `storage` (Patch `0003`)
- **Events:** `"getItem"` | `"setItem"` · **Stack:** 16 frames
- **Fields:** `area` (`"localStorage"` | `"sessionStorage"`), `key` (<=256), `value` (<=1024)
```json
{"ts":1798382380110,"pid":4210,"probe":"storage","event":"setItem","area":"localStorage","key":"lensku_demo_key","value":"lensku_demo_value","stack":[...]}
```

### 3.5 `script` & `wasm` (Patch `0004`)
- **Events (`script`):** `"compile"` | `"eval"` | `"function"` · **Stack:** 12 frames
  - **Fields:** optional `url` (emitted on `"compile"`, <=1024), `hash` (16-char FNV-1a hex), `bytes` (int), `file` (full artifact path, <=1024), `preview` (first 200 bytes)
- **Events (`wasm`):** `"compile"` · **Stack:** 12 frames
  - **Fields:** `url` (<=1024), `hash` (16-char hex), `bytes` (int), `file` (`.wasm` path, <=1024)
```json
{"ts":1798382380115,"pid":4210,"probe":"script","event":"eval","hash":"8f1c9a0d12345678","bytes":7,"file":"/tmp/scripts/eval_8f1c9a0d12345678_7.js","preview":"21 + 21","stack":[...]}
{"ts":1798382380118,"pid":4210,"probe":"wasm","event":"compile","url":"","hash":"3a7b0e2198765432","bytes":8,"file":"/tmp/scripts/wasm_3a7b0e2198765432_8.wasm","stack":[...]}
```

### 3.6 `crypto` (Patch `0005`)
- **Events:** `"encrypt"` | `"decrypt"` | `"sign"` | `"digest"` | `"importKey"` · **Stack:** 16 frames
- **Fields:** `algorithm` (<=64), `bytes` (int), `hex` (first 64 bytes hex-encoded, suffix `...` if longer); `importKey` adds `format` (<=32, e.g. `"raw"`, `"jwk"`, `"pkcs8"`)
```json
{"ts":1798382380112,"pid":4210,"probe":"crypto","event":"digest","algorithm":"SHA-256","bytes":17,"hex":"6c656e736b752d746578742d636f646563","stack":[...]}
```

### 3.7 `ipc` (Patch `0005`)
- **Events:** `"window.postMessage"` | `"worker.postMessage"` | `"workerSelf.postMessage"` · **Stack:** 16 frames
- **Fields:** `message` (<=512, side-effect-free V8 preview); `window.postMessage` adds `targetOrigin` (<=256)
```json
{"ts":1798382380113,"pid":4210,"probe":"ipc","event":"window.postMessage","targetOrigin":"*","message":"lensku-ipc-hello","stack":[...]}
```

### 3.8 `readback` (Patch `0005`)
- **Events:** `"canvas.toDataURL"` | `"canvas.getImageData"` | `"webgl.readPixels"` · **Stack:** 16 frames
- **Fields:**
  - `canvas.toDataURL`: `width` (int), `height` (int), `mime` (<=64)
  - `canvas.getImageData`: `sx`, `sy`, `sw`, `sh` (all int)
  - `webgl.readPixels`: `x`, `y`, `width`, `height` (all int)
```json
{"ts":1798382380114,"pid":4210,"probe":"readback","event":"canvas.getImageData","sx":0,"sy":0,"sw":4,"sh":4,"stack":[...]}
```

### 3.9 `entropy` (Patch `0006`)
- **Events & Fields:**
  - `Date.now` (stack 8): `value` (int64 ms)
  - `performance.now` (stack 8): `value` (float formatted `%.6f`)
  - `Math.random.refill` (no stack): `first` (float, first value of refilled 64-entry cache), `seeded` (bool)
  - `crypto.getRandomValues` (stack 12): `bytes` (int), `hex` (<=64B hex), `seeded` (bool)
  - `crypto.randomUUID` (stack 12): `value` (UUID string), `seeded` (bool)
```json
{"ts":1798382380095,"pid":4210,"probe":"entropy","event":"Date.now","value":1700000000000,"stack":[...]}
{"ts":1798382380096,"pid":4210,"probe":"entropy","event":"Math.random.refill","first":0.1539221828894295,"seeded":true}
{"ts":1798382380097,"pid":4210,"probe":"entropy","event":"crypto.randomUUID","value":"263aaa1d-51ab-4abb-acf5-0621ab473c64","seeded":true,"stack":[...]}
```

### 3.10 `json` (Patch `0007`)
- **Events:** `"JSON.parse"` | `"JSON.stringify"` · **Stack:** 16 frames
- **Fields:** `bytes` (int), `text` (<=1024)
```json
{"ts":1798382380111,"pid":4210,"probe":"json","event":"JSON.stringify","bytes":56,"text":"{\"marker\":\"lensku-json-demo\",\"uuid\":\"263aaa1d-...\"}","stack":[...]}
```

### 3.11 `codec` (Patch `0007`)
- **Events:** `"btoa"` | `"atob"` | `"TextEncoder.encode"` | `"TextDecoder.decode"` · **Stack:** 16 frames
- **Fields:**
  - `btoa` / `atob`: `input` (<=1024), `output` (<=1024)
  - `TextEncoder.encode`: `bytes` (int), `input` (<=1024)
  - `TextDecoder.decode`: `bytes` (int), `output` (<=1024)
```json
{"ts":1798382380111,"pid":4210,"probe":"codec","event":"btoa","input":"lensku-codec-demo","output":"bGVuc2t1LWNvZGVjLWRlbW8=","stack":[...]}
```

---

## 4. Wave 1 Scope Boundaries & Roadmap

To keep Wave 1 **100% pure BSD (0 LGPL)**, standalone on pure upstream Chromium `149.0.7827.200`, and strictly passive-observability focused, the following items are **intentionally NOT included in Wave 1**:

| Excluded Item | Reason for Exclusion in Wave 1 | Planned Wave |
|---|---|---|
| `document.cookie` write stack (`document.cc`) | Upstream file is **LGPL-2.0-or-later** | Wave 2 (`patches/lgpl/` isolated directory) |
| `XMLHttpRequest` (`xml_http_request.cc`) | Upstream file is **LGPL-2.0-or-later** (Wave 1 covers BSD `fetch`, `WebSocket`, `sendBeacon`) | Wave 2 (`patches/lgpl/`) |
| `Event.timeStamp` freeze (`dom/events/event.cc`) | Upstream file is **LGPL-2.0-or-later** (Wave 1 covers `Date.now`, `performance.now`, `rAF`) | Wave 2 (`patches/lgpl/`) |
| Active debugging / local script override patches | Active intervention rather than passive telemetry | Wave 2 |
| Local `127.0.0.1` WebUI Inspector & MCP Server | Deferred to keep Wave 1 zero-dependency stdlib CLI only | Wave 2 |
| Prebuilt binaries / `CREDITS.html` release pipeline | Wave 1 is source-only on Linux x64 | Wave 3 |
