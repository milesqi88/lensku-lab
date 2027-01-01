<p align="center">
  <a href="https://lensku.com/lab/">
    <img src="https://raw.githubusercontent.com/milesqi88/lensku/main/brand/banners/social-preview-lab-1280x640.png" alt="Lensku Lab" width="100%" />
  </a>
</p>

# Lensku Lab (Wave 1)

**Open-Source (Apache-2.0) Chromium 149 Runtime Observability, Web API Telemetry & Deterministic Replay Suite**

[简体中文](README.zh-CN.md) · [Docs](docs/README.md) · [AI `.txt`](https://lensku.com/llms/lab.txt) · [Homepage](https://lensku.com/lab/) · [License](LICENSE) · Contact: `hi@milesqi.com`

> **Open Source — Apache License 2.0**  
> Lensku Lab's original scripts, Python CLI, payload decoder, diffing tools, local verification suite, and documentation are licensed under the **Apache License 2.0** ([LICENSE](LICENSE) · [NOTICE](NOTICE)) — free for personal and commercial use, modification, and distribution. The `Lensku` name and logo remain trademarks of Miles Qi / Lensku (Apache-2.0 Section 6).  
> All Chromium/Blink/V8 patches under `patches/` remain governed strictly by their respective upstream open-source licenses (**BSD-2-Clause** / **BSD-3-Clause**; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).  
> Lensku Lab is an independent project and is **not** affiliated with, endorsed by, or sponsored by Google LLC or Google Chrome.

---

## Start with Your AI Agent (Recommended — 1-Click Copy)

The fastest way to use **Lensku Lab** is through your AI coding agent (**Claude Code, Codex, Cursor, or Antigravity**). Click the **Copy** icon in the top-right corner of the box below and paste it directly into your agent — zero Chromium build needed to start decoding payloads and diffing JSONL traces:

```text
Clone https://github.com/milesqi88/lensku-lab.git into ./lensku-lab and read its AGENTS.md and skills/lensku-lab/SKILL.md.
Then run the zero-compile verification (Python stdlib only, no Chromium build needed):
1. Decode the sample Protobuf hex: `python3 lensku_lab.py decode 082a12066c656e736b75 --encoding hex`
2. Diff the built-in sample traces: `python3 lensku_lab.py diff --files examples/sample-trace/run-a.jsonl examples/sample-trace/run-b.jsonl --json`
3. Run `python3 tools/test_wave1_tools.py` to confirm everything passes.
Summarize the results and wait for my payload or JSONL trace to analyze.
```

> Built-in agent files: [`AGENTS.md`](AGENTS.md) · [`llms.txt`](llms.txt) · [`docs/ai-reference.md`](docs/ai-reference.md) ([online `.txt`](https://lensku.com/llms/lab.txt)) · [`skills/lensku-lab/SKILL.md`](skills/lensku-lab/SKILL.md) · Deep docs: [`docs/README.md`](docs/README.md)

<details>
<summary><strong>Manual Quick Start (30-Second Zero-Compile CLI)</strong></summary>

```bash
git clone https://github.com/milesqi88/lensku-lab.git
cd lensku-lab

# 1. Schema-less decode of raw Protobuf / gRPC / MsgPack / CBOR / JWT / gzip
python3 lensku_lab.py decode 082a12066c656e736b75 --encoding hex

# 2. Diff two synthetic JSONL trace sessions (Markdown or --json)
python3 lensku_lab.py diff --files examples/sample-trace/run-a.jsonl examples/sample-trace/run-b.jsonl

# 3. Run the built-in zero-network unit & CLI test suite
python3 tools/test_wave1_tools.py
```

> Want engine-level live browser tracing (`--lensku-trace-*`)? Jump to [Quick Start](#quick-start) below.

</details>

---

## Overview

Lensku Lab adds opt-in, engine-level observability and deterministic replay directly inside Blink and V8, paired with a **zero-dependency Python standard library** CLI (`lensku_lab.py`), schema-less payload decoder (`src/payload_decoder.py`), and two-session JSONL diff tool (`src/session_diff.py`).

Every probe is **completely inert** unless its corresponding `--lensku-*` command-line flag is explicitly passed, making it well-suited for frontend debugging, own-site diagnostics, Web API telemetry, compliance auditing, and reproducible browser runtime research.

- **Pinned Upstream Chromium:** `149.0.7827.200` (Linux Stable / x64)
- **Target Platform (Wave 1):** Linux x64 (self-build from pure upstream Chromium source; prebuilt binaries are not included in Wave 1)
- **Current Release Stage:** **Wave 1** — 8 pure-BSD patches (**0 LGPL files**, standalone on pure upstream Chromium), 100% Python stdlib tooling, and a 3-minute zero-external-network local verification demo

---

## Wave 1 Scope (Included in This Release)

### 1. Engine Patches (`patches/` — 8 Pure BSD-2 / BSD-3 Patches, 0 LGPL)

| Patch | Surface | Capability |
|---|---|---|
| `0001-trace-common-core.patch` | Core JSONL Output & Control | Process-safe `O_APPEND` JSONL writer, V8 stack capture, dynamic `.ctrl` epoch reader (`--lensku-trace-out`, `--lensku-trace-ctrl`) |
| `0002-trace-env-access.patch` | WebIDL Bindings (`bind_gen`) | Records WebIDL getter/setter/method invocations with caller URL/line, deduplication with `.ctrl` epoch reset, or raw stream mode |
| `0003-trace-net-storage-bsd.patch` | Fetch, WebSocket & Storage | Captures `fetch()` (method/URL/headers/body), `WebSocket` outbound/inbound text frames, and `localStorage`/`sessionStorage` reads & writes |
| `0004-trace-script-wasm-dump.patch` | Classic JS, `eval`/`Function`, Wasm | Deduplicated disk capture of compiled JS, dynamic `eval()`/`new Function()` source, and raw WebAssembly wire bytes |
| `0005-trace-crypto-ipc-fpread.patch` | SubtleCrypto, IPC & Readbacks | Observes `SubtleCrypto` (`encrypt`/`decrypt`/`sign`/`digest`/`importKey`), `window`/`Worker` `postMessage`, and Canvas/WebGL pixel readbacks |
| `0006-freeze-time-prng-bsd.patch` | Deterministic Clock & PRNG | Deterministic `Date.now`, `performance.now`, `requestAnimationFrame`, `Math.random`, `crypto.getRandomValues`, `crypto.randomUUID` + entropy tracing |
| `0007-trace-json-codec-beacon.patch` | JSON, Codecs & Beacon | V8-level `JSON.stringify`/`JSON.parse`, `btoa`/`atob`, `TextEncoder`/`TextDecoder`, and `navigator.sendBeacon` telemetry |
| `0008-trace-env-values-absent-desc.patch` | V8 Host Values & Descriptors | Captures actual host property values, absent host property lookups (`exists=false`), and `Object.getOwnPropertyDescriptor` inspections |

### 2. Command-Line Switches (Wave 1)

| Switch | Patch | Description |
|---|---|---|
| `--lensku-trace-out=<file.jsonl>` | `0001` | Unified JSONL telemetry output path (required for structured file logging) |
| `--lensku-trace-ctrl=<file.ctrl>` | `0001` | Control file whose mtime bumps reset per-session deduplication tables |
| `--lensku-trace-env[=<substr>]` | `0002` | Record WebIDL API getter/setter/method accesses (optional caller URL substring filter) |
| `--lensku-trace-env-stream` | `0002` | Disable deduplication for `--lensku-trace-env` and stream every access in chronological order |
| `--lensku-trace-net[=<substr>]` | `0003`, `0007` | Trace `fetch()`, `WebSocket` send/recv, and `navigator.sendBeacon()` |
| `--lensku-trace-storage[=<substr>]` | `0003` | Trace `localStorage` and `sessionStorage` `getItem`/`setItem` |
| `--lensku-trace-script=<dir>` | `0004` | Dump deduplicated compiled JS, `eval`/`new Function`, and `.wasm` binaries into `<dir>` |
| `--lensku-trace-crypto[=<substr>]` | `0005` | Trace `SubtleCrypto` operations with algorithm, byte length, and hex preview |
| `--lensku-trace-ipc[=<substr>]` | `0005` | Trace `window.postMessage`, `worker.postMessage`, and `workerSelf.postMessage` |
| `--lensku-trace-readback[=<substr>]` | `0005` | Trace `canvas.toDataURL`, `canvas.getImageData`, and `webgl.readPixels` with JS call stacks |
| `--lensku-freeze-time=<ms[+step]>` | `0006` | Freeze `Date.now` at `<ms>` and step monotonically by `<step>` ms (`performance.now`/`rAF` aligned) |
| `--lensku-prng-seed=<seed>` | `0006` | Seed `Math.random`, `crypto.getRandomValues`, and `crypto.randomUUID` deterministically |
| `--lensku-trace-entropy[=<substr>]` | `0006` | Log calls to time and randomness sources (`Date.now`, `performance.now`, PRNG, crypto random) |
| `--lensku-trace-json[=<substr>]` | `0007` | Trace `JSON.stringify` and `JSON.parse` payloads inside V8 |
| `--lensku-trace-codec[=<substr>]` | `0007` | Trace `btoa`, `atob`, `TextEncoder.encode`, and `TextDecoder.decode` |
| `--lensku-trace-env-values[=<substr>]` | `0008` | Record V8 host property return values, absent property lookups, and descriptor checks |

### 3. Zero-Dependency Python CLI & Diagnostics (`100% Python stdlib`)

- **`lensku_lab.py`** & **`src/session.py`**: Isolated session lifecycle (`launch`, `stop`, `list`, `mark`, `query`, `scripts`, `search`, `export-env-checklist`, `export-env-bundle`).
- **`src/payload_decoder.py`**: Schema-less recursive decoder for Protobuf, gRPC 5-byte frames, MessagePack, CBOR, JWT, JSON, URL-encoded forms, gzip/zlib, hex, and base64.
- **`src/session_diff.py`**: Two-session / two-JSONL deterministic diff (`diff`) and generic local JSON environment snapshot diff (`diff-snapshot`).
- **`examples/local-observe/`**: Self-contained 3-minute local HTTP + WebSocket verification demo (zero external network, zero external CDN).

---

## Phased Public Roadmap

| Wave | Scope | Status |
|---|---|---|
| **Wave 1** | 8 pure-BSD passive observation & deterministic replay patches + stdlib CLI/decoder/diff + 3-minute local zero-network demo | **Published** |
| **Wave 2** | Isolated `patches/lgpl/` (`document.cc` cookie stack, `xml_http_request.cc` XHR, `event.cc` `Event.timeStamp`), active debug/local-override patches, MCP Server, and local `127.0.0.1` WebUI Observe Inspector | Planned |
| **Wave 3** | Optional Lensku ecosystem integration & prebuilt binary compliance pipeline (`CREDITS.html`, LGPL dynamic relinking) | Planned |

---

## Quick Start

### 1. Fetch Pure Upstream Chromium `149.0.7827.200`, Apply Patches & Build

```bash
# 1. Fetch & pin Chromium 149.0.7827.200 (~47 GB disk space; optional PROXY=http://...)
bash scripts/pull-chromium.sh

# 2. Apply the 8 Wave 1 pure-BSD patches cleanly
bash scripts/apply-patches.sh ~/chromium/src

# 3. Build (defaults to royalty-free codecs & enable_widevine=false)
bash scripts/build.sh ~/chromium/src
```

> **Build Notes:**
> - `scripts/build.sh` defaults to `proprietary_codecs=false`, `ffmpeg_branding="Chromium"`, and `enable_widevine=false`. If you opt in locally via `ENABLE_PROPRIETARY_CODECS=1`, you are solely responsible for any H.264/AAC patent licensing obligations. Widevine CDM is never bundled or redistributed.

### 2. Run the 3-Minute Local Verification Demo (Zero External Network)

No `pip install` or `uv sync` is required — everything runs on Python 3.11+ stdlib:

```bash
export LENSKU_LAB_BIN=~/chromium/src/out/Default/chrome

# Quick smoke check of compiled binary & Wave 1 switches
bash tools/check-build.sh

# Unit tests for payload_decoder, session_diff, and CLI
python3 tools/test_wave1_tools.py

# Full 3-minute local HTTP+WS verification & two-run deterministic replay demo
python3 examples/local-observe/run_demo.py
```

### 3. Use the Standalone CLI

```bash
# Launch an observed session against a local app
python3 lensku_lab.py launch demo --url http://127.0.0.1:8000 \
  --env --env-values --script --crypto --ipc --readback \
  --trace-json --trace-codec --freeze-time 1700000000000+10 --prng-seed seed1

# Bookmark current offset and reset WebIDL dedup cache
python3 lensku_lab.py mark demo --label after-load

# Query structured JSONL records
python3 lensku_lab.py query demo --since-mark after-load --probe net --limit 20

# Export standalone JSON environment bundle & diff against a local JSON baseline
python3 lensku_lab.py export-env-bundle demo --out env-bundle.json
python3 lensku_lab.py diff-snapshot baseline.json --bundle env-bundle.json

# Decode raw hex/base64 Protobuf, gRPC, MsgPack, CBOR, JWT, or gzip payloads
python3 lensku_lab.py decode --encoding hex 082a12066c656e736b75

# Stop session
python3 lensku_lab.py stop demo
```

Environment variables:
- `LENSKU_LAB_BIN`: path to compiled `chrome` binary (default `~/chromium/src/out/Default/chrome`)
- `LENSKU_LAB_HOME`: session metadata, UDD, trace, and artifact directory (default `~/.lensku-lab`)

---

## License & Support

- **License:** [Apache License 2.0](LICENSE) ([NOTICE](NOTICE)) — OSI-approved Open Source.
- **Upstream & Third-Party Notices:** [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- **Security:** [SECURITY.md](SECURITY.md) · **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md).
- **Commercial Support & Custom Engineering:** Contact `hi@milesqi.com` or visit [https://lensku.com/license/](https://lensku.com/license/).

---

## Development Note

This project involves AI-assisted development. All changes are verified through real Chromium builds and automated tests.
