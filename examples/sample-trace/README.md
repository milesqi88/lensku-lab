# Zero-Compile Sample Traces

Try Lensku Lab's pure-Python stdlib toolchain immediately on any OS — no Chromium build required:

```bash
# 1. Schema-less decode of raw Protobuf hex (field 1 = 42, field 2 = "lensku")
python3 lensku_lab.py decode 082a12066c656e736b75 --encoding hex

# 2. Diff two recorded JSONL sessions (human-readable Markdown or --json for AI agents)
python3 lensku_lab.py diff --files examples/sample-trace/run-a.jsonl examples/sample-trace/run-b.jsonl
python3 lensku_lab.py diff --files examples/sample-trace/run-a.jsonl examples/sample-trace/run-b.jsonl --json

# 3. Export a standalone environment bundle & diff against a baseline JSON snapshot
python3 lensku_lab.py export-env-bundle --file examples/sample-trace/run-a.jsonl --out /tmp/lensku-sample-env.json
python3 lensku_lab.py diff-snapshot examples/sample-trace/baseline-env.json --bundle /tmp/lensku-sample-env.json
```
