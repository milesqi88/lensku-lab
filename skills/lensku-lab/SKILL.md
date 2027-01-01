---
name: lensku-lab
description: Use Lensku Lab (Apache-2.0 Chromium 149 observability & deterministic replay toolkit) to decode opaque payloads (Protobuf/gRPC/MsgPack/CBOR/JWT/gzip), diff two JSONL trace sessions, export WebIDL environment bundles, or launch observed Chromium sessions.
---

# Lensku Lab Skill

Use this skill whenever the user needs to decode opaque network/storage payloads, diff browser execution traces, build WebIDL environment checklists, or run deterministic Chromium 149 observation sessions.

## 1. Zero-Compile Tools (Always Available, No Chromium Build Needed)

```bash
# Decode hex, base64, JWT, Protobuf, gRPC, MsgPack, CBOR, or gzip (stdin supported via '-')
python3 lensku_lab.py decode <payload_or_dash> [--encoding auto|hex|base64]

# Diff two JSONL traces (pass --json for structured machine output)
python3 lensku_lab.py diff --files <left.jsonl> <right.jsonl> --json

# Export environment bundle & diff against a local snapshot
python3 lensku_lab.py export-env-bundle --file <trace.jsonl> --out <bundle.json>
python3 lensku_lab.py diff-snapshot <baseline.json> --bundle <bundle.json> --json
```

## 2. Live Browser Observation (When `LENSKU_LAB_BIN` Exists)

```bash
python3 lensku_lab.py launch <session> --url <url> --env --env-values --script --crypto --trace-json --trace-codec --freeze-time 1700000000000+10 --prng-seed seed1
python3 lensku_lab.py mark <session> --label checkpoint-1
python3 lensku_lab.py query <session> --since-mark checkpoint-1 --probe net --limit 20
python3 lensku_lab.py scripts <session>
python3 lensku_lab.py stop <session>
```

## 3. Handoff Pattern

1. Capture runtime JS & environment accesses with `lensku-lab`.
2. Pass obfuscated captured JS to `lensku-ast deobfuscate`.
3. Replay extracted logic offline in `lensku-runtime` using the exported environment facts.

## 4. Verification

```bash
python3 tools/test_wave1_tools.py
```
