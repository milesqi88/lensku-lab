# Lensku Lab — AI Agent Technical Reference

> Canonical single-file reference for LLMs & coding agents (`https://lensku.com/llms/lab.txt`).
> Repository: `https://github.com/milesqi88/lensku-lab` · Website: `https://lensku.com/lab/` · License: Apache-2.0 (`LICENSE` + `NOTICE`) · Patches: Pure BSD-2/BSD-3 (31 files, 0 LGPL) · Runtime: Python >= 3.11 stdlib (0 third-party deps) + optional Linux x64 Chromium `149.0.7827.200` self-build.

---

## 1. Capability & Security Boundaries

### Tier 1 — Zero-Compile (Any OS, Always Available, 0 Dependencies)
- `decode`: schema-less recursive decoder for `gzip`/`zlib` → `JWT`/`JSON`/`form` → 5-byte `gRPC` Protobuf frames → raw `Protobuf` (nested/zigzag/fixed32/fixed64) / `MessagePack` / `CBOR` / `hex` / `base64` / `utf8` (supports stdin `-` and `--input-file`).
- `diff --files`: compares two JSONL trace files across endpoints (headers & body SHA-256), Web Storage, WebIDL accesses, V8 host values, script/Wasm hashes, and entropy sequences (`entropy_identical`).
- `query --file`: filters any JSONL trace by `probe`, `event`, `keyword`, `url_contains`, `exclude_url`, `limit`, `--head`.
- `export-env-bundle --file`: emits `lensku-lab.env-bundle.v1` JSON (`webidl_accesses`, `host_values`, `absent_lookups`, `descriptors`).
- `diff-snapshot --bundle`: diffs `env-bundle.v1` against a flat or interface-nested local JSON baseline (`matched`, `mismatches`, `missing_in_snapshot`, `unexpected_in_snapshot`).

### Tier 2 — Instrumented Chromium `149.0.7827.200` (Linux x64 Self-Build, Requires `LENSKU_LAB_BIN`)
- 8 pure-BSD patches (`0001`–`0008`), 100% inert unless corresponding `--lensku-*` flags are passed; zero JS prototype mutation.
- Process-safe `O_APPEND` JSONL output (`--lensku-trace-out`) and `.ctrl` mtime/size epoch deduplication reset (`--lensku-trace-ctrl`, 100 ms `stat()` throttle).
- Captures WebIDL `get`/`set`/`call`, V8 host values / absent lookups (`exists: false`) / `getOwnPropertyDescriptor`, `fetch`, `WebSocket` send/recv, `sendBeacon`, `localStorage`/`sessionStorage`, classic JS / `eval` / `new Function` / `.wasm` binaries, `SubtleCrypto`, `postMessage` IPC, Canvas/WebGL readbacks, `JSON.parse`/`stringify`, `btoa`/`atob`/`TextEncoder`/`TextDecoder`, and deterministic time/PRNG replay.

### Explicit Wave 1 Non-Goals & Safety Rules
- **Not included in Wave 1:** LGPL-touching probes (`document.cookie` / `document.cc`, `XMLHttpRequest` / `xml_http_request.cc`, `Event.timeStamp` / `event.cc`), active debugging/script-override patches, WebUI Inspector, MCP Server, prebuilt binaries.
- **Authorized use only (`SECURITY.md`):** inspect only own or explicitly authorized apps; never commit live traces, session tokens, or captured third-party scripts.
- **Do not combine `--lensku-freeze-time` with `--dump-dom`:** `--dump-dom` waits on internal timers and will hang when time is frozen; launch normally and poll JSONL instead.

---

## 2. Scenario → CLI / Switch Decision Table

| Task / Symptom | Needs Chromium Build? | Exact Command / Flags |
|---|---|---|
| Decode opaque hex/base64/JWT/Protobuf/gRPC/MsgPack/CBOR/gzip | **No** | `python3 lensku_lab.py decode <data\|-> [--input-file F] [--encoding auto\|hex\|base64\|utf8]` |
| Diff two JSONL captures (find header/body/env/script divergence) | **No** | `python3 lensku_lab.py diff --files <a.jsonl> <b.jsonl> --json` |
| Extract host env facts from raw JSONL & compare to `lensku-runtime` baseline | **No** | `python3 lensku_lab.py export-env-bundle --file <t.jsonl> --out bundle.json` → `python3 lensku_lab.py diff-snapshot <baseline.json> --bundle bundle.json --json` |
| Filter specific probe/events from raw JSONL | **No** | `python3 lensku_lab.py query --file <t.jsonl> --probe net --url-contains /api --limit 50` |
| Verify Python stdlib toolchain offline | **No** | `python3 tools/test_wave1_tools.py` |
| Verify compiled Chromium binary & Wave 1 switches | **Yes** | `LENSKU_LAB_BIN=<chrome> bash tools/check-build.sh && python3 examples/local-observe/run_demo.py` |
| Capture network, storage, JSON, codecs, SubtleCrypto on a page | **Yes** | `lensku_lab.py launch s1 --url <url> --crypto --trace-json --trace-codec` (`net` & `storage` on by default) |
| Dump dynamically evaluated `eval`/`new Function`/`.wasm` | **Yes** | `lensku_lab.py launch s1 --url <url> --script` → `lensku_lab.py scripts s1` / `search s1 <query>` |
| Capture complete WebIDL API + V8 host values + absent probes + descriptors | **Yes** | `lensku_lab.py launch s1 --url <url> --env --env-values` → `export-env-checklist` / `export-env-bundle` |
| Isolate events after a specific UI action & reset env dedup | **Yes** | `lensku_lab.py mark s1 --label phase2` → perform action → `lensku_lab.py query s1 --since-mark phase2` |
| Bit-identical deterministic clock & PRNG two-run replay | **Yes** | `lensku_lab.py launch r1 --url <url> --freeze-time 1700000000000+10 --prng-seed s1 --trace-entropy` (repeat as `r2`, then `diff r1 r2 --json`) |

---

## 3. Compact Reference Dictionary

### 3.1 All 8 Pure-BSD Engine Patches (`patches/`, 31 Files, 0 LGPL)
| Patch | Files | Mechanism & Surface |
|---|---|---|
| `0001-trace-common-core.patch` | 4 | Switch forwarding (`render_process_host_impl.cc`), `lensku_trace_common.{h,cc}` (`O_APPEND` JSONL, V8 stack capture, `.ctrl` 100 ms epoch, SplitMix64, frozen perf clock) |
| `0002-trace-env-access.patch` | 5 | `bind_gen/interface.py` (6 callback sites) + `lensku_trace_env.{h,cc}`: all WebIDL `get`/`set`/`call`, dedup per `(caller, Interface.member, access)` with `.ctrl` reset or stream mode |
| `0003-trace-net-storage-bsd.patch` | 4 | `global_fetch.cc` (`fetch`), `dom_websocket.cc` (`ws.send` + `ws.recv`), `storage_area.cc` (`localStorage`/`sessionStorage` `getItem`/`setItem`) |
| `0004-trace-script-wasm-dump.patch` | 4 | `v8_script_runner.cc` (`compile`), V8 `compiler.cc` (`eval`/`function`), V8 `wasm-engine.cc` (`wasm` wire bytes); atomic `O_EXCL` FNV-1a dedup dump; PID-keyed `/proc/self/cmdline` |
| `0005-trace-crypto-ipc-fpread.patch` | 8 | `subtle_crypto.cc` (`encrypt`/`decrypt`/`sign`/`digest`/`importKey`), `dom_window.cc` + `dedicated_worker*.cc` (`postMessage`), `html_canvas_element.cc` + `base_rendering_context_2d.cc` + `webgl_rendering_context_base.cc` (passive readbacks only) |
| `0006-freeze-time-prng-bsd.patch` | 6 | V8 `js-objects.cc` (`Date.now`), `performance.cc` (`performance.now`), `scripted_animation_controller.cc` (`rAF` only when callback queued), V8 `math-random.cc` (`Math.random`), `crypto.cc` (`getRandomValues`, RFC4122 v4 `randomUUID`) |
| `0007-trace-json-codec-beacon.patch` | 6 | V8 `builtins-json.cc` (`JSON.parse`/`stringify`), `universal_global_scope.cc` (`btoa`/`atob`), `text_encoder.cc`, `text_decoder.cc`, `navigator_beacon.cc` (`sendBeacon`) |
| `0008-trace-env-values-absent-desc.patch` | 3 | V8 `objects.cc` (`GetProperty` absent `exists=false`, `GetPropertyWithAccessor` values, 65536 dedup cap + `.ctrl` reset), V8 `js-objects.cc` (`GetOwnPropertyDescriptor` host/prototype checks) |

### 3.2 All 16 `--lensku-*` Switches
| Switch | Value / Filter | Patch |
|---|---|---|
| `--lensku-trace-out=<path>` | JSONL output file (omitted: Blink logs to `LOG(ERROR)`, V8 silent) | `0001` |
| `--lensku-trace-ctrl=<path>` | Control file (mtime/size change clears `env` & `envval` dedup) | `0001` |
| `--lensku-trace-env[=<substr>]` | Filter: caller URL substring | `0002` |
| `--lensku-trace-env-stream` | Boolean: disable `env` dedup | `0002` |
| `--lensku-trace-net[=<substr>]` | Filter: URL / headers / body / `"sendBeacon"` | `0003`, `0007` |
| `--lensku-trace-storage[=<substr>]` | Filter: key / value | `0003` |
| `--lensku-trace-script=<dir>` | Artifact directory (`<event>_<fnv1a64>_<bytes>.{js,wasm}`) | `0004` |
| `--lensku-trace-crypto[=<substr>]` | Filter: op / algorithm / hex | `0005` |
| `--lensku-trace-ipc[=<substr>]` | Filter: event / targetOrigin / message | `0005` |
| `--lensku-trace-readback[=<substr>]` | Filter: event / mime | `0005` |
| `--lensku-freeze-time=<ms[+step]>` | `Date.now` base+step (default step `0`); `perf.now`/`rAF` start `0.0` + step (default `1.0`) | `0006` |
| `--lensku-prng-seed=<seed>` | FNV-1a seed for `Math.random`, `getRandomValues`, `randomUUID` | `0006` |
| `--lensku-trace-entropy[=<substr>]` | Filter: URL or API name (`Math.random.refill` logs unconditionally when enabled) | `0006` |
| `--lensku-trace-json[=<substr>]` | Filter: JSON text substring | `0007` |
| `--lensku-trace-codec[=<substr>]` | Filter: API name / input / output | `0007` |
| `--lensku-trace-env-values[=<substr>]` | Filter: caller URL or `Receiver.prop` | `0008` |

### 3.3 Exact C++ JSONL Event Schemas (12 Probes)
Shared envelope on every C++ record: `ts` (unix ms), `pid` (int), `probe` (str), `event` (str), optional `stack` (`[{fn,url,line,col}]`). *(Note: `examples/sample-trace/*.jsonl` are compact synthetic CLI fixtures omitting `ts`/`pid`/`stack`.)*

| `probe` | `event` Values | Fields | `stack` |
|---|---|---|---|
| `env` | `get`, `set`, `call` | `interface`, `member`, `access`, `caller`, `line`, `col`, opt `fn` | none |
| `envval` | `get`, `absent` | `receiver`, `prop`, `exists`, `val_type`, `val`, `url`, `line` | none |
| `envval` | `descriptor` | `receiver`, `prop`, `exists`, `configurable`, `enumerable`, `has_get`, `has_set`, `writable`, `url`, `line` | none |
| `net` | `fetch` | `method`, `url`, `headers` (obj), opt `body` (<=1024) | 16 |
| `net` | `ws.send`, `ws.recv` | `url`, `type` (`"text"`), `length`, `data` (<=1024) | `send`:16, `recv`:none |
| `net` | `navigator.sendBeacon` | `method` (`"POST"`), `url`, `body` | 16 |
| `storage` | `getItem`, `setItem` | `area` (`localStorage`\|`sessionStorage`), `key`, `value` | 16 |
| `script` | `compile`, `eval`, `function` | opt `url` (`compile`), `hash` (16 hex), `bytes`, `file`, `preview` (<=200) | 12 |
| `wasm` | `compile` | `url`, `hash`, `bytes`, `file` | 12 |
| `crypto` | `encrypt`, `decrypt`, `sign`, `digest`, `importKey` | `algorithm`, `bytes`, `hex` (<=64B), opt `format` (`importKey`) | 16 |
| `ipc` | `window.postMessage`, `worker.postMessage`, `workerSelf.postMessage` | `message` (<=512), opt `targetOrigin` (`window`) | 16 |
| `readback` | `canvas.toDataURL`, `canvas.getImageData`, `webgl.readPixels` | `width`/`height`/`mime` OR `sx`/`sy`/`sw`/`sh` OR `x`/`y`/`width`/`height` | 16 |
| `entropy` | `Date.now`, `performance.now`, `Math.random.refill`, `crypto.getRandomValues`, `crypto.randomUUID` | `value` (`Date`/`perf`/`UUID`), `first` (`Math.random`), `bytes`/`hex` (`getRandomValues`), `seeded` (bool on PRNG/crypto) | `Date`/`perf`:8, `crypto`:12, `Math`:none |
| `json` | `JSON.parse`, `JSON.stringify` | `bytes`, `text` (<=1024) | 16 |
| `codec` | `btoa`, `atob`, `TextEncoder.encode`, `TextDecoder.decode` | `input`/`output` (`btoa`/`atob`), `bytes`+`input` (`encode`), `bytes`+`output` (`decode`) | 16 |

### 3.4 All 12 `lensku_lab.py` CLI Subcommands (`LENSKU_LAB_BIN`, `LENSKU_LAB_HOME`)
| Command | Tier | Key Flags & Output |
|---|---|---|
| `decode [data\|-]` | Zero-Compile | `--input-file PATH`, `--encoding auto\|hex\|base64\|utf8` → JSON `{steps, raw_bytes_len, decoded_bytes_len, detected_formats, decoded, hex_preview, utf8_preview}` |
| `diff <left> <right>` | Both | `--files` (zero-compile JSONL mode), `--left-mark`, `--right-mark`, `--url-contains`, `--json` → Markdown or JSON (`endpoint_diffs`, `storage_diffs`, `env_*`, `scripts_*`, `entropy_identical`) |
| `query [name]` | Both | `--file PATH` (zero-compile), `--since-mark`, `--probe`, `--event`, `--keyword`, `--url-contains`, `--exclude-url CSV`, `--limit 40` (`0`=all), `--head` → JSON `{trace_path, total_scanned, total_matched, records}` |
| `export-env-bundle [name]` | Both | `--file PATH` (zero-compile), `--since-mark`, `--caller`, `--out FILE` → JSON `{schema:"lensku-lab.env-bundle.v1", source, webidl_accesses, host_values, absent_lookups, descriptors}` |
| `diff-snapshot <baseline.json>` | Both | `--bundle FILE` (zero-compile) OR `--name SESSION`, `--since-mark`, `--caller`, `--json` → `{snapshot_path, matched, mismatches, missing_in_snapshot, unexpected_in_snapshot, markdown}` |
| `launch <name>` | Live Engine | `--url`, `--headless`, `--debug-port`, `--no-sandbox`, `--bin`, `--env`, `--env-filter`, `--env-stream`, `--env-values`, `--env-values-filter`, `--no-net`, `--net-filter`, `--no-storage`, `--storage-filter`, `--script`, `--crypto`, `--ipc`, `--readback`, `--freeze-time`, `--prng-seed`, `--trace-entropy`, `--trace-json`, `--trace-codec`, `--extra` → session JSON |
| `stop <name>` | Live Engine | Sends `SIGTERM` (5s → `SIGKILL`) to session process group → `{name, pid, stopped}` |
| `list` | Live Engine | Lists sessions by `started_at` desc with `trace_bytes` & `running` |
| `mark <name>` | Live Engine | `--label latest`, `--no-reset-dedup` → saves byte offset + writes `.ctrl` |
| `scripts <name>` | Live Engine | `--since-mark`, `--kind script\|wasm\|compile\|eval\|function`, `--keyword`, `--limit 40` → deduped artifact index |
| `search <name> <query>` | Live Engine | `--regex`, `--limit 30` → scans `*.js` in session `script_dir` |
| `export-env-checklist <name>` | Live Engine | `--since-mark`, `--caller`, `--out FILE` → Markdown WebIDL table (or summary JSON with `--out`) |

---

## 4. Standard Agent Workflow & Lensku Ecosystem Handoff

### Zero-Compile Triage Loop (No Chromium Build)
```bash
python3 lensku_lab.py decode <payload_or_dash>
python3 lensku_lab.py diff --files <run_a.jsonl> <run_b.jsonl> --json
python3 lensku_lab.py export-env-bundle --file <run_a.jsonl> --out env-bundle.json
python3 lensku_lab.py diff-snapshot <baseline.json> --bundle env-bundle.json --json
```

### Live Observation & Ecosystem Handoff Loop (With `LENSKU_LAB_BIN`)
```bash
# 1. Capture live telemetry + dynamic JS/Wasm + deterministic replay
python3 lensku_lab.py launch s1 --url <local_or_authorized_url> \
  --env --env-values --script --crypto --ipc --readback \
  --trace-json --trace-codec --freeze-time 1700000000000+10 --prng-seed seed1 --trace-entropy

# 2. Mark phase boundary, query events, index scripts, export env bundle, stop
python3 lensku_lab.py mark s1 --label action1
python3 lensku_lab.py query s1 --since-mark action1 --probe net --limit 20
python3 lensku_lab.py scripts s1
python3 lensku_lab.py export-env-bundle s1 --out env-bundle.json
python3 lensku_lab.py stop s1
```

- **Obfuscated JS dumped by `scripts`?** → Hand off file path to `milesqi88/lensku-ast` (`npx lensku-ast deobfuscate <file> --save-recipe <dir> --json`).
- **Need offline Node.js execution matching browser host values?** → Pass `env-bundle.json` and `diff-snapshot` findings to `milesqi88/lensku-runtime`.
- **Need isolated multi-profile browser execution & MCP?** → Use `milesqi88/lensku-browser`.
- **Verification after any repo edit:** `python3 tools/test_wave1_tools.py` (always) + `LENSKU_LAB_BIN=<chrome> python3 examples/local-observe/run_demo.py` (when binary is present).
