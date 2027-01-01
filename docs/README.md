# Lensku Lab Documentation

Welcome to the technical documentation for **Lensku Lab** (`milesqi88/lensku-lab`, Apache License 2.0) — a pragmatic Chromium 149 runtime observability, Web API telemetry, deterministic replay, and zero-dependency Python analysis toolkit built for web engineers, data engineers, and AI coding agents.

---

## Deep Technical Guides (EN & 中文)

| Topic | English (Canonical) | 简体中文 | Scope |
|---|---|---|---|
| **Architecture & Design** | [`architecture.md`](architecture.md) | [`architecture.zh-CN.md`](architecture.zh-CN.md) | Engineering motivation, two-tier architecture (zero-compile Python stdlib layer + optional Linux x64 instrumented Chromium 149 layer), Blink/V8 inert-by-default hooks, `O_APPEND` JSONL & `.ctrl` epoch mechanics, deterministic clock & PRNG replay, `SECURITY.md` boundaries |
| **Patches, Switches & JSONL Schema** | [`patches-switches-and-schema.md`](patches-switches-and-schema.md) | [`patches-switches-and-schema.zh-CN.md`](patches-switches-and-schema.zh-CN.md) | All 8 pure-BSD engine patches (`0001`–`0008`, 31 files, 0 LGPL), all 16 `--lensku-*` command-line switches with filter syntax, exact C++-emitted JSONL schemas & examples for all 12 probes, and explicit Wave 1 boundaries |
| **CLI, Decoder & Diff Guide** | [`cli-decoder-and-diff.md`](cli-decoder-and-diff.md) | [`cli-decoder-and-diff.zh-CN.md`](cli-decoder-and-diff.zh-CN.md) | Complete reference for all 12 `lensku_lab.py` CLI subcommands (zero-compile & live-session), `src/payload_decoder.py` recursive wire-format decoding, `src/session_diff.py` two-session & `lensku-runtime` snapshot diffing, and Linux source-build troubleshooting |

---

## AI Agent Reference (Single-File)

- [`ai-reference.md`](ai-reference.md) — High-density, zero-fluff English reference designed for LLMs and AI coding agents (published as `https://lensku.com/llms/lab.txt`): zero-compile vs. self-build capability matrix, scenario → CLI/switch decision table, compact 8-patch / 16-switch / 12-CLI / 12-probe JSONL dictionary, and standard Lensku ecosystem handoff workflow.

---

## Hands-On Examples

- [`examples/sample-trace/README.md`](../examples/sample-trace/README.md) — Zero-compile 30-second quickstart using bundled synthetic JSONL traces (`run-a.jsonl`, `run-b.jsonl`, `baseline-env.json`) on any OS.
- [`examples/local-observe/`](../examples/local-observe/) — 3-minute zero-external-network HTTP + WebSocket verification demo (`probe.html` + `run_demo.py`) exercising all 8 Wave 1 Chromium patches and two-run deterministic replay.

---

## Repository Policies & Agent Contracts

- [`README.md`](../README.md) · [`README.zh-CN.md`](../README.zh-CN.md) — Project overview and 1-click AI Agent quick start.
- [`AGENTS.md`](../AGENTS.md) · [`llms.txt`](../llms.txt) · [`skills/lensku-lab/SKILL.md`](../skills/lensku-lab/SKILL.md) — Agent entry points and installable Agent Skill.
- [`SECURITY.md`](../SECURITY.md) — Intended use, isolation expectations, and coordinated vulnerability disclosure.
- [`LICENSE`](../LICENSE) · [`NOTICE`](../NOTICE) · [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) — Apache-2.0 licensing and the 31-file pure-BSD upstream patch matrix.
