# CLI, Schema-Less Decoder, Session Diff & Build Guide

[English](cli-decoder-and-diff.md) | [简体中文](cli-decoder-and-diff.zh-CN.md)

This manual covers all **12 subcommands** of `lensku_lab.py` (`lensku-lab`), the recursive wire-format decoder in `src/payload_decoder.py`, the two-session and snapshot diff engine in `src/session_diff.py`, and practical Linux x64 source-build troubleshooting.

Everything in `lensku_lab.py` and `src/` runs on **Python >= 3.11 standard library only** (`dependencies = []` in `pyproject.toml`).

---

## 1. Environment Variables & Zero-Compile vs. Live-Session Split

| Variable | Default | Purpose |
|---|---|---|
| `LENSKU_LAB_BIN` | `~/chromium/src/out/Default/chrome` | Path to compiled Chromium 149 binary (only needed for `launch` and `examples/local-observe/run_demo.py`) |
| `LENSKU_LAB_HOME` | `~/.lensku-lab` | Isolated storage for session metadata (`0600`), user-data directories (`0700`), JSONL traces, `.ctrl` files, and script dumps |

- **Zero-compile commands (any OS, no Chromium build needed):** `decode`, `diff --files`, `query --file`, `export-env-bundle --file`, `diff-snapshot --bundle`.
- **Live-session commands (Linux x64 with `LENSKU_LAB_BIN`):** `launch`, `stop`, `list`, `mark`, `query <name>`, `scripts`, `search`, `export-env-checklist`, `export-env-bundle <name>`, `diff <left> <right>`, `diff-snapshot --name <name>`.

---

## 2. Complete Reference: All 12 `lensku_lab.py` Subcommands

### 2.1 Zero-Compile Commands (Available Immediately)

#### `decode` — Schema-Less Payload Decoder
```bash
python3 lensku_lab.py decode [data|-] [--input-file PATH] [--encoding auto|hex|base64|utf8]
```
- Pass `-` as `data` to read from `stdin`, or `--input-file <path>` to read raw binary bytes directly from disk (automatically forces hex decoding of the file's raw bytes).
- **JSON output schema:**
  ```json
  {
    "steps": ["input:hex(10B)"],
    "raw_bytes_len": 10,
    "decoded_bytes_len": 10,
    "detected_formats": ["protobuf"],
    "decoded": {
      "protobuf": [
        { "field": 1, "wire": "varint", "uint": 42, "sint": 21 },
        { "field": 2, "wire": "bytes", "len": 6, "utf8": "lensku" }
      ]
    },
    "hex_preview": "082a12066c656e736b75",
    "utf8_preview": "\b*\u0012\u0006lensku"
  }
  ```

#### `diff` — Compare Two JSONL Files or Managed Sessions
```bash
# Zero-compile file mode:
python3 lensku_lab.py diff --files <left.jsonl> <right.jsonl> [--json]

# Managed session mode:
python3 lensku_lab.py diff <left-session> <right-session> [--left-mark M1] [--right-mark M2] [--url-contains SUBSTR] [--json]
```
- Prints Markdown by default; pass `--json` for structured machine-readable output:
  ```json
  {
    "left": "run-a.jsonl",
    "right": "run-b.jsonl",
    "endpoints_left_only": [],
    "endpoints_right_only": [],
    "endpoint_diffs": [
      {
        "endpoint": "fetch:http://127.0.0.1:8000/api/submit",
        "headers_left_only": [],
        "headers_right_only": [],
        "header_value_diffs": [{ "header": "x-sig-v", "left": "1", "right": "2" }],
        "left_bodies": ["..."],
        "right_bodies": ["..."]
      }
    ],
    "storage_diffs": [],
    "env_left_only": [],
    "env_right_only": [],
    "env_value_diffs": [],
    "scripts_left_only": [],
    "scripts_right_only": [],
    "entropy_identical": true,
    "left_entropy_count": 1,
    "right_entropy_count": 1,
    "markdown": "..."
  }
  ```

#### `export-env-bundle` — Export `lensku-lab.env-bundle.v1` JSON
```bash
# Zero-compile from a JSONL file:
python3 lensku_lab.py export-env-bundle --file <trace.jsonl> [--out bundle.json]

# From a managed session:
python3 lensku_lab.py export-env-bundle <name> [--since-mark LABEL] [--caller SUBSTR] [--out bundle.json]
```
- **JSON output schema:**
  ```json
  {
    "schema": "lensku-lab.env-bundle.v1",
    "source": "examples/sample-trace/run-a.jsonl",
    "webidl_accesses": { "Navigator": ["userAgent (get)"] },
    "host_values": {
      "Navigator.hardwareConcurrency": 8,
      "Navigator.userAgent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/149.0.0.0"
    },
    "absent_lookups": ["Window.__lensku_debug__"],
    "descriptors": {}
  }
  ```

#### `diff-snapshot` — Compare Env Bundle Against a Local JSON Baseline
```bash
python3 lensku_lab.py diff-snapshot <baseline.json> --bundle <bundle.json> [--json]
python3 lensku_lab.py diff-snapshot <baseline.json> --name <session> [--since-mark LABEL] [--caller SUBSTR] [--json]
```
- Accepts both flat (`{"Navigator.userAgent": "..."}`) and interface-nested (`{"Navigator": {"userAgent": "..."}}`) JSON baseline files.
- **JSON output schema:**
  ```json
  {
    "snapshot_path": "examples/sample-trace/baseline-env.json",
    "matched": 1,
    "mismatches": [{ "key": "Navigator.hardwareConcurrency", "observed": 8, "snapshot": 16 }],
    "missing_in_snapshot": [],
    "unexpected_in_snapshot": [],
    "markdown": "..."
  }
  ```

#### `query` — Filter Records from a JSONL File or Managed Session
```bash
python3 lensku_lab.py query --file <trace.jsonl> [--probe P] [--event E] [--keyword K] [--url-contains U] [--exclude-url CSV] [--limit 40] [--head]
python3 lensku_lab.py query <name> [--since-mark LABEL] [--probe P] [--event E] [--keyword K] [--url-contains U] [--exclude-url CSV] [--limit 40] [--head]
```
- Returns JSON `{ trace_path, total_scanned, total_matched, records, [name, since_mark] }`.
- `--limit 0` returns all matched records; default `--limit 40` returns the last 40 (`--head` switches to the first 40).
- `--exclude-url` accepts comma-separated substrings and checks only each record's own `url` and `caller` fields (never `stack` frames), so filtering out third-party analytics URLs does not drop business requests wrapped by monitoring SDKs.

---

### 2.2 Live Session Management Commands (Requires `LENSKU_LAB_BIN`)

#### `launch` — Start an Isolated Observed Chromium Session
```bash
python3 lensku_lab.py launch <name> [options]
```
- Session `<name>` must match `[A-Za-z0-9._-]{1,64}`. Rejects duplicate launch if the previous PID is still alive.
- **Key flags:**
  - Runtime: `--url <url>` (default `about:blank`), `--headless`, `--debug-port <int>`, `--no-sandbox`, `--bin <path>`, `--extra <flag ...>`
  - Probes enabled by default unless disabled: `--no-net` / `--net-filter <substr>`, `--no-storage` / `--storage-filter <substr>`
  - Opt-in probes: `--env` / `--env-filter` / `--env-stream`, `--env-values` / `--env-values-filter`, `--script`, `--crypto` / `--crypto-filter`, `--ipc` / `--ipc-filter`, `--readback` / `--readback-filter`, `--trace-json` / `--json-filter`, `--trace-codec` / `--codec-filter`
  - Deterministic replay: `--freeze-time <ms[+step]>`, `--prng-seed <seed>`, `--trace-entropy` / `--entropy-filter`
- Automatically adds `--user-data-dir`, `--no-first-run`, `--no-default-browser-check`, `--disable-background-networking`, `--disable-component-update`, `--disable-field-trial-config`, `--lensku-trace-out`, and `--lensku-trace-ctrl`.
- Returns session JSON `{ name, pid, bin, url, headless, debug_port, started_at, udd, trace_path, ctrl_path, script_dir, log_path, probes, marks }`.

#### `stop` — Terminate a Running Session
```bash
python3 lensku_lab.py stop <name>
```
- Sends `SIGTERM` to the process group (falling back to `SIGKILL` after 5 s). Returns `{ name, pid, stopped }`.

#### `list` — List Recorded Sessions
```bash
python3 lensku_lab.py list
```
- Returns an array of session metadata objects sorted by `started_at` descending, augmented with `trace_bytes` and live `running` status.

#### `mark` — Bookmark Offset & Reset Deduplication Epoch
```bash
python3 lensku_lab.py mark <name> [--label latest] [--no-reset-dedup]
```
- Records the current byte size of `trace.jsonl` under both `<label>` and `"latest"`, and rewrites `trace.ctrl` (unless `--no-reset-dedup` is passed) so `env` and `envval` deduplication tables reset within 100 ms.
- Returns `{ name, label, offset, reset_env_dedup }`.

#### `scripts` — List Captured JS & Wasm Artifacts (`0004`)
```bash
python3 lensku_lab.py scripts <name> [--since-mark LABEL] [--kind script|wasm|compile|eval|function] [--keyword K] [--limit 40]
```
- Aggregates `script` and `wasm` JSONL events by disk path, sorted by `bytes` descending, returning `{ name, script_dir, total_unique, items: [{ probe, event, hash, bytes, url, file, preview, hits }] }`.

#### `search` — Search Captured `.js` Files on Disk (`0004`)
```bash
python3 lensku_lab.py search <name> <query> [--regex] [--limit 30]
```
- Scans all `*.js` files in the session's `script_dir` (case-insensitive substring or `--regex`), returning `{ name, script_dir, query, scanned_files, hits: [{ file, bytes, event, url, line, offset, snippet }] }`.

#### `export-env-checklist` — Export Markdown WebIDL Access Table (`0002`)
```bash
python3 lensku_lab.py export-env-checklist <name> [--since-mark LABEL] [--caller SUBSTR] [--out checklist.md]
```
- Groups `probe="env"` records by `(Interface, Member, Access)` with hit counts and sample callers. Prints Markdown to `stdout`, or writes to `--out` and prints summary JSON `{ name, interfaces, unique_items, out_path }`.

---

## 3. How `src/payload_decoder.py` Works

`decode_payload(data, encoding="auto")` runs a deterministic, zero-dependency recursive pipeline:

1. **Input decoding (`_to_raw_bytes`)**:
   - Explicit `hex` (strips whitespace/`:`/`,`/`-` and optional `0x`), `base64` (URL-safe + auto-padding), or `utf8`.
   - `auto` heuristic order: JWT 3-segment check → even-length hex (`>= 4` chars) → Base64/Base64URL (`>= 8` chars, not starting with `{`/`[`) → UTF-8 fallback.
2. **Compression unwrap**: detects gzip magic (`1f 8b`) or zlib header (`78 01` / `78 5e` / `78 9c` / `78 da`) and records `"gunzip(NB)"` / `"zlib_inflate(NB)"` in `steps`.
3. **Text formats**: attempts UTF-8 decode and checks JWT (Bearer prefix stripped, header + payload + signature byte/hex), JSON (`{...}` / `[...]`), and URL-encoded form (`k=v&...`).
4. **gRPC 5-byte framing**: checks `[compressed:1][uint32_be_len:4]` matching exact buffer length; decompresses inner gzip frame if `compressed == 1`, then runs schema-less Protobuf decoding (`grpc_protobuf`).
5. **Raw binary wire formats** (when not already decoded as JSON or JWT):
   - **Protobuf** (`_try_decode_protobuf`, recursion depth <= 6, max 500 fields): varint (`uint` + ZigZag `sint`), `fixed64` (`uint64` + finite `double`), `fixed32` (`uint32` + finite `float`), and length-delimited `bytes` (UTF-8 if >= 92% printable, else recursive nested Protobuf, else hex preview up to 128 B).
   - **MessagePack** (`_try_decode_msgpack`, depth <= 16): fixint, fixmap/map16/map32, fixarray/array16/array32, fixstr/str8/str16/str32, bin8/16/32, float32/64, bool/nil, int/uint 8–64.
   - **CBOR** (`_try_decode_cbor`, depth <= 16): major types 0–7 including tags, half/single/double floats, maps, arrays, byte/text strings.

---

## 4. Two-Session Diff & `lensku-runtime` Environment Alignment (`src/session_diff.py`)

### 4.1 Diagnosing Behavioral Divergence (`diff`)
When comparing two runs (`run-a.jsonl` vs `run-b.jsonl`, or two live sessions):
- Launch both runs with identical `--freeze-time` and `--prng-seed` to eliminate clock/PRNG noise (`entropy_identical: true` confirms clean replay).
- Inspect `endpoint_diffs` (missing/extra headers, changed header values, body SHA-256 hashes), `storage_diffs`, `env_left_only` / `env_right_only`, `env_value_diffs`, and `scripts_left_only` / `scripts_right_only`.

### 4.2 Closing the Loop with `lensku-runtime` (`export-env-bundle` + `diff-snapshot`)
1. Capture a real browser run with `--env --env-values` and export `env-bundle.json` (`lensku-lab.env-bundle.v1`).
2. Compare `env-bundle.json` against your offline `lensku-runtime` baseline JSON using `lensku_lab.py diff-snapshot baseline.json --bundle env-bundle.json --json`:
   - `mismatches`: host properties whose offline value diverges from the real browser value.
   - `missing_in_snapshot`: host properties read by the page that are missing in your offline snapshot.
   - `unexpected_in_snapshot`: properties confirmed **absent** (`exists: false`) in the real browser (`absent_lookups`) that were accidentally defined in your offline snapshot.
3. Combine with `bundle["descriptors"]` to ensure property descriptor attributes (`configurable`, `enumerable`, `has_get`, `writable`) match the real browser.

---

## 5. Linux x64 Source Build & Troubleshooting

### Standard Build Flow
```bash
bash scripts/pull-chromium.sh              # fetches & pins Chromium 149.0.7827.200 (~47 GB)
bash scripts/apply-patches.sh ~/chromium/src
bash scripts/build.sh ~/chromium/src       # defaults: proprietary_codecs=false, enable_widevine=false

export LENSKU_LAB_BIN=~/chromium/src/out/Default/chrome
bash tools/check-build.sh
python3 tools/test_wave1_tools.py
python3 examples/local-observe/run_demo.py
```

### Common Issues & Fixes

| Symptom | Cause | Fix |
|---|---|---|
| `apply-patches.sh` reports `[FAIL]` | Upstream tree is not pinned to tag `149.0.7827.200` or has conflicting local edits | Verify `git -C ~/chromium/src describe --tags` is `149.0.7827.200`; re-run with `bash scripts/apply-patches.sh --clean ~/chromium/src` (resets both `src/` and `v8/` and clears generated `lensku_trace_*` files) |
| `gclient sync` hits HTTP 429 | Transient upstream rate limiting | `scripts/pull-chromium.sh` retries 8 times automatically; if still incomplete, resume with `gclient sync --no-history --shallow --jobs 2` (or set `PROXY=http://...`) |
| `scripts/build.sh` triggers a broad rebuild | Existing `out/Default/args.gn` differs from Wave 1 canonical GN args | Expected on first switch to Wave 1 free-codec defaults (`proprietary_codecs=false`, `ffmpeg_branding="Chromium"`, `enable_widevine=false`); use a separate output directory `bash scripts/build.sh ~/chromium/src out/LenskuLab` to preserve an existing `out/Default` |
| `launch` fails with `Chromium binary not found` | `LENSKU_LAB_BIN` unset and default `~/chromium/src/out/Default/chrome` missing | Export `LENSKU_LAB_BIN=/path/to/chrome` or pass `--bin /path/to/chrome` (or use zero-compile commands without a binary) |
| `--headless=new --dump-dom` hangs when `--lensku-freeze-time` is set | Chromium's `--dump-dom` waits on internal timers that do not advance when time is frozen | Launch normally (or use `lensku_lab.py launch --headless` / `tools/check-build.sh` pattern) and terminate once expected JSONL events appear |
| `envval` does not show `Navigator.userAgent` under `event="get"` | Blink fast-path WebIDL attribute getters bypass V8 `Object::GetPropertyWithAccessor` | Pair `--lensku-trace-env` (`0002`, captures all WebIDL attributes like `Navigator.userAgent`) with `--lensku-trace-env-values` (`0008`, captures V8 host accessors, `absent` lookups, and `descriptor` checks) |
