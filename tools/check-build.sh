#!/usr/bin/env bash
# ============================================================
# Verify a compiled Lensku Lab Chromium binary supports Wave 1 telemetry switches.
#
# Usage:
#   LENSKU_LAB_BIN=~/chromium/src/out/Default/chrome bash tools/check-build.sh
# ============================================================
set -euo pipefail

BIN="${LENSKU_LAB_BIN:-$HOME/chromium/src/out/Default/chrome}"
if [ ! -x "$BIN" ]; then
  echo "!! Binary not found or not executable: $BIN" >&2
  echo "   Set LENSKU_LAB_BIN=/path/to/chrome or build with scripts/build.sh." >&2
  exit 1
fi

echo ">>> Binary: $BIN"
"$BIN" --version

TMPDIR="$(mktemp -d)"
trap 'rm -rf "$TMPDIR"' EXIT

TRACE="$TMPDIR/smoke.jsonl"
UDD="$TMPDIR/udd"
HTML="$TMPDIR/smoke.html"
cat > "$HTML" <<'EOF'
<!doctype html>
<html><body><script>
window._smoke = {
  now: Date.now(),
  rnd: Math.random(),
  uuid: crypto.randomUUID(),
  b64: btoa("lensku-lab-smoke"),
  js: JSON.stringify({ ok: true, tag: "lensku-smoke" }),
};
</script></body></html>
EOF

"$BIN" \
  --headless=new \
  --no-sandbox \
  --no-first-run \
  --no-default-browser-check \
  --disable-gpu \
  --user-data-dir="$UDD" \
  --lensku-trace-out="$TRACE" \
  --lensku-freeze-time=1700000000000+10 \
  --lensku-prng-seed=lensku-smoke \
  --lensku-trace-entropy \
  --lensku-trace-json=lensku-smoke \
  --lensku-trace-codec \
  "file://$HTML" >"$TMPDIR/chrome.log" 2>&1 &
CPID=$!

# Wait up to 8s for JSONL telemetry records to flush
for _ in $(seq 1 40); do
  if [ -s "$TRACE" ] && grep -q '"JSON.stringify"' "$TRACE" 2>/dev/null; then
    break
  fi
  sleep 0.2
done
kill "$CPID" 2>/dev/null || true
wait "$CPID" 2>/dev/null || true

python3 - "$TRACE" <<'PY'
import json, sys
from pathlib import Path

trace = Path(sys.argv[1])
recs = [json.loads(l) for l in trace.read_text(encoding="utf-8").splitlines() if l.strip()]
probes = {r.get("probe") for r in recs}
events = {(r.get("probe"), r.get("event")) for r in recs}
date_vals = [r.get("value") for r in recs if r.get("probe") == "entropy" and r.get("event") == "Date.now"]

print(f">>> Smoke records: {len(recs)}, probes: {sorted(probes)}")
assert 1700000000000 in date_vals, f"Frozen Date.now not found in trace: {date_vals}"
assert ("entropy", "Date.now") in events, f"Missing Date.now entropy trace: {events}"
assert ("entropy", "crypto.randomUUID") in events, f"Missing randomUUID trace: {events}"
assert ("json", "JSON.stringify") in events, f"Missing JSON.stringify trace: {events}"
assert ("codec", "btoa") in events, f"Missing btoa trace: {events}"
print(">>> PASS: Lensku Lab Wave 1 switches verified.")
PY
