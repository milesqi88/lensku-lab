# Architecture & Design Principles

[English](architecture.md) | [简体中文](architecture.zh-CN.md)

Lensku Lab was created from a practical data-engineering and web-diagnostics perspective: when you need to understand what a complex web application is actually computing, reading, serializing, and transmitting at runtime, fragile monkey-patches and ad-hoc DevTools clicking break down quickly. Open-sourced under **Apache License 2.0**, Lensku Lab puts a clean, inspectable **two-tier observability and deterministic replay architecture** into the hands of both human engineers and AI coding agents.

---

## 1. Design Ethos & Two-Tier Architecture

Most developers and AI agents do **not** want to spend an hour compiling Chromium just to inspect a binary payload or diff two trace captures—yet when they *do* need engine-level visibility into live browser execution, JavaScript-layer hooks are fundamentally incomplete.

Lensku Lab resolves this tension by splitting the repository into **two strictly decoupled layers**:

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ Tier 1: Zero-Compile Analysis Toolchain (Any OS · Python >= 3.11 stdlib)     │
│                                                                              │
│   lensku_lab.py          12-subcommand CLI (JSON & Markdown output)          │
│   src/payload_decoder.py Schema-less recursive decoder                       │
│                          (gzip/zlib -> JWT/JSON/form -> gRPC/Protobuf/       │
│                           MsgPack/CBOR -> hex/utf8 preview)                  │
│   src/session_diff.py    Two-session JSONL diff & generic JSON env snapshot  │
│                          diff (hands off cleanly to lensku-runtime)          │
│   src/session.py         JSONL query engine & env-bundle.v1 exporter         │
├──────────────────────────────────────────────────────────────────────────────┤
│                        Structured JSONL & Disk Artifacts                     │
│        trace.jsonl (O_APPEND) · trace.ctrl (epoch) · scripts/*.{js,wasm}     │
├──────────────────────────────────────────────────────────────────────────────┤
│ Tier 2: Optional Instrumented Chromium 149 Engine (Linux x64 · Self-Build)   │
│                                                                              │
│   8 Pure-BSD Patches (0001–0008, 31 files, 0 LGPL) on Chromium 149.0.7827.200│
│   ├── Browser IPC:  render_process_host_impl.cc (switch forwarding)          │
│   ├── Blink Core:   lensku_trace_common / lensku_trace_env / bind_gen        │
│   │                 Fetch · WebSocket · Storage · SubtleCrypto · postMessage │
│   │                 Canvas/WebGL readbacks · Performance/rAF/Crypto · Codecs │
│   └── V8 Submodule: Compiler (eval/Function) · WasmEngine · MathRandom       │
│                     JSDate · Builtins JSON · Object GetProperty/Descriptor   │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Practical Consequence of the Two-Tier Split

| Tier | Platform & Build Cost | Primary Workflow |
|---|---|---|
| **Tier 1 (Zero-Compile)** | Linux, macOS, Windows; **0 third-party dependencies** (`dependencies = []`); runs in seconds | Decode opaque request/WebSocket/storage payloads (`decode`), diff two captured JSONL runs (`diff --files`), filter raw JSONL (`query --file`), extract & compare environment bundles (`export-env-bundle --file`, `diff-snapshot`) |
| **Tier 2 (Instrumented Engine)** | Linux x64; self-built from pure upstream Chromium `149.0.7827.200` (`scripts/pull-chromium.sh`, `apply-patches.sh`, `build.sh`) | Capture live runtime WebIDL calls, V8 host property values/absent lookups, network/storage/crypto/IPC/readback events, dynamically evaluated JS & Wasm binaries, and run bit-identical deterministic time/PRNG replays |

---

## 2. Why Blink / V8 Engine-Level Hooks Instead of JS Injection or CDP?

Three pragmatic limitations drive the decision to instrument Blink and V8 directly rather than relying solely on JavaScript `Proxy`/prototype wrapping or Chrome DevTools Protocol (CDP):

1. **Zero JavaScript-layer footprint**: Monkey-patching `window.fetch`, `JSON.stringify`, `Navigator.prototype`, or `SubtleCrypto` mutates JavaScript descriptors, alters `Function.prototype.toString()`, adds synthetic stack frames, and can break page code that inspects prototypes or freezes globals. Engine-level hooks observe inside Blink C++ and V8 internals without touching a single JS object or prototype chain.
2. **Coverage that JS hooks cannot easily match**:
   - **WebIDL binding code generation (`0002`)** instruments every WebIDL getter, setter, and operation uniformly by injecting a single guarded call in `bind_gen/interface.py`, rather than hand-wrapping hundreds of DOM/BOM interfaces.
   - **V8 `Object::GetProperty` & `GetOwnPropertyDescriptor` (`0008`)** distinguish *absent* host property lookups (`exists: false`) from properties that exist and happen to return `undefined`, and capture descriptor integrity inspections without installing JS Proxies.
   - **V8 `Compiler::GetFunctionFromEval` & `WasmEngine::GetOrCreateScript` (`0004`)** dump dynamically generated `eval()`, `new Function()`, and streaming/cached `.wasm` wire bytes at the exact moment V8 compiles them.
3. **100% inert by default**: Every single hook sits behind a process-cached boolean check annotated with `[[unlikely]]` (Blink) or `V8_UNLIKELY` (V8). When a `--lensku-*` switch is not passed, the browser executes zero formatting, zero file I/O, and zero behavioral changes.

---

## 3. Process-Safe JSONL Logging, Zygote Safety & `.ctrl` Epoch Control

Chromium runs a multi-process architecture: the browser process spawns renderer processes (often forked from a Linux Zygote process), plus dedicated worker threads inside renderers. Lensku Lab's core telemetry design (`0001`, `0002`, `0004`, `0006`, `0007`, `0008`) explicitly accounts for every process boundary:

### 3.1 Switch Forwarding Across Processes
`content/browser/renderer_host/render_process_host_impl.cc` appends all 16 `lensku-*` switches at the end of `kSwitchNames` (anchored directly after upstream ChromeOS `switches::kSchedulerBoostUrgent`), so `renderer_cmd->CopySwitchesFrom(browser_cmd, kSwitchNames)` forwards them cleanly from the browser process into every renderer without depending on any other patch set.

### 3.2 Atomic `O_APPEND` JSONL Emission
- Blink probes share `GetTraceOutFd()` in `third_party/blink/renderer/platform/bindings/lensku_trace_common.cc`, opening `--lensku-trace-out=<path>` once with `O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC` (mode `0644`).
- Each event is formatted into a single contiguous `std::string` ending with `\n` and flushed with a single POSIX `::write(fd, line.data(), line.size())`. Under POSIX `O_APPEND`, single-buffer writes from multiple renderer processes append atomically without requiring cross-process file locks or an external collector daemon.
- **V8 Zygote-safe `/proc/self/cmdline` discovery**: Because V8 lives in its own submodule (`v8/`) without direct headers into Chromium `base::CommandLine`, V8-side hooks (`0004`, `0006`, `0007`, `0008`) read `/proc/self/cmdline` and cache parsed switch state **keyed by `::getpid()`**. When a Linux Zygote forks a renderer child, `::getpid()` changes on the first call in the child, automatically invalidating any pre-fork Zygote cache and opening the renderer's true command-line flags.
- **Side-effect-free value serialization**: `LenskuTraceV8ValuePreview` and `LenskuSerializeV8Val` inspect V8 primitive/array/buffer handles directly without ever invoking user-defined JS `toString()`, `valueOf()`, or getters—and `0008` guards against re-entrancy with `thread_local bool` flags (`g_lensku_envval_busy`, `g_lensku_desc_busy`).

### 3.3 Dynamic `.ctrl` File Epoch & Deduplication Reset
A real web page can read `navigator.userAgent` or `window.innerWidth` thousands of times per second. Emitting every duplicate access floods traces, while permanently deduplicating hides accesses that happen *after* a user interaction (such as clicking a button or submitting a form).

Lensku Lab solves this with a lightweight file-based control plane (`--lensku-trace-ctrl=<file.ctrl>`):

```text
  Session start ──► env / envval deduplicate (caller, interface.member, access)
                           │
  lensku_lab.py mark s1 ───┼──► 1. Records current byte offset of trace.jsonl
  (--label after-click)    └──► 2. Rewrites trace.ctrl (bumping mtime + size)
                           │
  Renderer (<= 100ms) ─────┴──► stat(ctrl_path) detects new (mtime_ns, size) epoch
                                ──► Clears seen-set cache; next phase logs freshly
```

- Both `LenskuTraceCtrlEpoch()` (Blink `0001`/`0002`) and `GetLenskuEnvValCfg()` (V8 `0008`) throttle `::stat()` calls to at most once every **100 ms**, keeping hot-path overhead negligible.
- `0008` additionally caps its in-memory `seen` set at **65,536 entries** to prevent unbounded renderer memory growth during long-running sessions.
- If you want every chronological WebIDL access without deduplication, pass `--lensku-trace-env-stream`.

---

## 4. Deterministic Clock & PRNG Replay Architecture (`0006`)

Comparing two browser runs—or aligning browser execution with an offline reproduction script—is notoriously noisy because timestamps, animation frames, `Math.random()`, and UUIDs change on every run. Patch `0006-freeze-time-prng-bsd.patch` provides opt-in deterministic control across both V8 and Blink:

| Source | Engine Location | Deterministic Mechanism |
|---|---|---|
| `Date.now()` / `new Date()` | `v8/src/objects/js-objects.cc` (`JSDate::CurrentTimeValue`) | Enabled by `--lensku-freeze-time=<ms[+step]>`. Uses `std::atomic<int64_t>` counter returning `base_ms + idx * step_ms` (`step_ms` defaults to `0`). |
| `performance.now()` | `third_party/blink/renderer/core/timing/performance.cc` | Shares `LenskuNextFrozenPerfNow()` (locked monotonic double starting at `0.0`, stepping by `<step>` or default `1.0` ms per call). |
| `requestAnimationFrame` | `third_party/blink/renderer/core/dom/scripted_animation_controller.cc` | Steps `LenskuNextFrozenPerfNow()` **only when `callback_collection_.HasFrameCallback()` is true**, preventing background frame ticks from drifting the frozen clock when no JS callback is registered. |
| `Math.random()` | `v8/src/numbers/math-random.cc` (`MathRandom::RefillCache`) | Enabled by `--lensku-prng-seed=<seed>`. Hashes `<seed>` with 64-bit FNV-1a and injects it directly into V8's xorshift128+ initial state on first refill. |
| `crypto.getRandomValues()` | `third_party/blink/renderer/modules/crypto/crypto.cc` | Fills the output `base::span<uint8_t>` via locked SplitMix64 (`LenskuFillDeterministicRandom`), seeded from FNV-1a of `<seed>`. |
| `crypto.randomUUID()` | `third_party/blink/renderer/modules/crypto/crypto.cc` | Draws 16 deterministic bytes from `LenskuFillDeterministicRandom`, stamps RFC 4122 version 4 (`raw[6]`) and variant (`raw[8]`) bits, and formats the canonical lowercase UUID string. |

Verified by `examples/local-observe/run_demo.py`: two fresh Chromium processes launched with `--lensku-freeze-time=1700000000000+10 --lensku-prng-seed=lensku-wave1-seed` produce bit-for-bit identical `Date.now`, `performance.now`, `rAF`, `Math.random`, `crypto.getRandomValues`, `crypto.randomUUID`, and entropy JSONL sequences (`entropy_identical: true`).

---

## 5. Build Compliance, License Purity & Security Boundaries

### 5.1 Pure-BSD Wave 1 Patch Boundary (0 LGPL)
Lensku Lab's own scripts, Python modules, and documentation are licensed under **Apache License 2.0** (`LICENSE` + `NOTICE`). Upstream Chromium/Blink/V8 modifications under `patches/` remain governed strictly by each modified upstream file's original license:
- Wave 1 touches **31 unique files** across 8 patches: **4 newly created BSD-3-Clause files**, **22 upstream BSD-3-Clause files**, **5 upstream BSD-2-Clause files**, and **0 LGPL files** (see [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)).
- Three optional probes that touch LGPL-2.0-or-later Blink files (`document.cc`, `xml_http_request.cc`, `dom/events/event.cc`) are intentionally excluded from Wave 1 so Wave 1 builds cleanly with zero copyleft patch surface.

### 5.2 Royalty-Free Codec & No-DRM Build Defaults (`scripts/build.sh`)
`scripts/build.sh` locks canonical GN arguments for self-builds:
- `is_chrome_branded=false`, `is_official_build=false`, `is_component_build=true`
- `proprietary_codecs=false`, `ffmpeg_branding="Chromium"` (royalty-free codecs only; `libffmpeg.so` dynamically linked in component builds)
- `enable_widevine=false` (Widevine CDM is never included or redistributed)

Users may opt into `ENABLE_PROPRIETARY_CODECS=1` for local self-builds at their own patent-licensing responsibility.

### 5.3 Security & Operational Boundaries (`SECURITY.md`)
- **Authorized use only**: Lensku Lab is intended for frontend debugging, own-site diagnostics, Web API telemetry, compliance auditing, and reproducible research on systems you own or have explicit permission to inspect.
- **Session isolation**: `src/session.py` stores per-session user-data directories, traces, and script dumps under `LENSKU_LAB_HOME` (`~/.lensku-lab`, mode `0700` directory / `0600` session JSON) and launches Chrome with `--disable-background-networking`, `--disable-component-update`, and `--disable-field-trial-config`.
- **Untrusted targets**: Traces may capture sensitive headers, storage values, or payload contents, and Chromium processes execute page code—always isolate untrusted targets in disposable sandboxes/containers and never commit live traces or captured third-party scripts.
- **Avoid `--no-sandbox` outside controlled containers**: The CLI exposes `--no-sandbox` strictly for headless Linux container environments where Chromium's SUID/user-namespace sandbox is unavailable; keep Chromium's sandbox enabled whenever the host OS supports it.

---

## 6. Role in the Lensku Ecosystem

Lensku Lab is the **runtime observability & evidence capture** pillar of the four-tool Lensku workflow:

```text
  [1] lensku-lab (Capture & Diagnose)
        │  Dumps runtime JS/Wasm (0004), JSONL traces, env-bundle.v1 (0002 + 0008),
        │  decodes binary payloads (decode), diffs runs (diff / diff-snapshot)
        ├──► Obfuscated JS artifact ──► [2] lensku-ast (AST deobfuscation & verify)
        ├──► env-bundle.json        ──► [3] lensku-runtime (Offline Node.js replay)
        └──► Multi-profile execution──► [4] lensku-browser (Isolated profiles & MCP)
```
