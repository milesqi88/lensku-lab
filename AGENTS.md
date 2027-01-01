# AGENTS.md — Lensku Lab

Operational contract for AI coding agents (Claude Code, Codex, Antigravity, Cursor) working in or using `milesqi88/lensku-lab`.

## 1. Zero-Compile Commands (Any OS, 100% Python >= 3.11 stdlib)

You do **not** need a compiled Chromium binary to use the decoder, JSONL differ, or environment bundle tools:

```bash
# Schema-less payload decoder (auto-detects Protobuf, gRPC, MsgPack, CBOR, JWT, JSON, gzip/zlib, base64, hex)
python3 lensku_lab.py decode 082a12066c656e736b75 --encoding hex
echo "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJsZW5za3UifQ.c2ln" | python3 lensku_lab.py decode -

# Diff two JSONL trace files (structured JSON output)
python3 lensku_lab.py diff --files examples/sample-trace/run-a.jsonl examples/sample-trace/run-b.jsonl --json

# Export environment bundle from a raw JSONL trace & compare with a baseline snapshot
python3 lensku_lab.py export-env-bundle --file examples/sample-trace/run-a.jsonl --out /tmp/env-bundle.json
python3 lensku_lab.py diff-snapshot examples/sample-trace/baseline-env.json --bundle /tmp/env-bundle.json --json

# Run full zero-network unit & CLI test suite
python3 tools/test_wave1_tools.py
```

## 2. Instrumented Chromium 149 Commands (Linux x64, requires `LENSKU_LAB_BIN`)

When an instrumented binary is built (`LENSKU_LAB_BIN=~/chromium/src/out/Default/chrome`):

```bash
python3 lensku_lab.py launch demo --url http://127.0.0.1:8000 --env --env-values --script --crypto --ipc --readback --trace-json --trace-codec --freeze-time 1700000000000+10 --prng-seed seed1
python3 lensku_lab.py mark demo --label after-load
python3 lensku_lab.py query demo --since-mark after-load --probe net --limit 20
python3 lensku_lab.py scripts demo
python3 lensku_lab.py search demo "SubtleCrypto"
python3 lensku_lab.py stop demo
```

## 3. Repository Map

- `lensku_lab.py` — Main stdlib CLI (`launch`, `stop`, `list`, `mark`, `query`, `scripts`, `search`, `export-env-checklist`, `export-env-bundle`, `decode`, `diff`, `diff-snapshot`)
- `src/payload_decoder.py` — Recursive schema-less binary/text payload decoder
- `src/session.py` — Isolated trace session lifecycle & JSONL query/export engine
- `src/session_diff.py` — Two-session JSONL diff & environment snapshot diff engine
- `patches/` — 8 pure BSD-2/BSD-3 Chromium `149.0.7827.200` observability & deterministic replay patches
- `examples/sample-trace/` — Zero-compile synthetic JSONL & snapshot fixtures
- `examples/local-observe/` — 3-minute zero-external-network HTTP+WS browser verification demo

## 4. Verification & Boundaries

- Run `python3 tools/test_wave1_tools.py` after any Python edit.
- Never commit live target traces, captured proprietary JS bundles, or session cookies.
- Public license is **Apache License 2.0** (`LICENSE` + `NOTICE`); Chromium `patches/` remain upstream BSD-2/BSD-3 (`THIRD_PARTY_NOTICES.md`).

## 5. Lensku Ecosystem Handoff

- Captured obfuscated JS from `lensku_lab.py scripts`? → Deobfuscate with `milesqi88/lensku-ast`
- Exported `env-bundle.json` and want offline Node.js replay? → Run in `milesqi88/lensku-runtime`
- Need anti-detection multi-profile browser + MCP automation? → Use `milesqi88/lensku-browser`
