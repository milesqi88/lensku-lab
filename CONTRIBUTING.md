# Contributing to Lensku Lab

Thank you for your interest in **Lensku Lab** (`https://lensku.com/lab/`).

## Licensing Notice

Lensku Lab is **Source Available** under the [Lensku Personal Use License 1.0](LICENSE) (not an OSI Open Source license). Upstream Chromium/Blink/V8 patches under `patches/` remain governed by their respective upstream BSD-2-Clause / BSD-3-Clause licenses (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).

By submitting a pull request, you confirm that:
1. Your contribution is your original work and you have the right to submit it;
2. Changes to `patches/` strictly preserve upstream license headers and never introduce LGPL/GPL files into the pure-BSD Wave 1 patch set;
3. Changes to Python tooling remain stdlib-only (zero third-party runtime dependencies) unless explicitly approved.

## Verification Checklist Before Submitting a PR

1. Apply all patches cleanly against pure upstream Chromium `149.0.7827.200` and verify idempotency:
   ```bash
   bash scripts/apply-patches.sh --clean ~/chromium/src
   bash scripts/apply-patches.sh ~/chromium/src
   ```
2. Build and run the zero-external-network verification suite:
   ```bash
   bash scripts/build.sh ~/chromium/src
   export LENSKU_LAB_BIN=~/chromium/src/out/Default/chrome
   bash tools/check-build.sh
   python3 tools/test_wave1_tools.py
   python3 examples/local-observe/run_demo.py
   ```
3. Ensure no personal paths, credentials, proprietary endpoints, or third-party vendor targets are included in code, comments, or test fixtures.
