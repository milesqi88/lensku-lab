#!/usr/bin/env bash
# ============================================================
# Apply Lensku Lab Wave 1 patches (8 pure BSD patches) to Chromium source.
#
# Usage:
#   bash scripts/apply-patches.sh [chromium_src_dir]
#   bash scripts/apply-patches.sh --clean [chromium_src_dir]
#
# Default chromium_src_dir: ~/chromium/src
# --clean resets tracked files in chromium_src_dir and v8/ and removes
# generated lensku_trace_* files before applying patches.
# Idempotent: already-applied patches are skipped safely; fails non-zero
# if any patch cannot be applied cleanly.
# ============================================================
set -euo pipefail

CLEAN=0
SRC=""
for arg in "$@"; do
  case "$arg" in
    --clean) CLEAN=1 ;;
    *)       SRC="$arg" ;;
  esac
done
SRC="${SRC:-$HOME/chromium/src}"
PATCHES_DIR="$(cd "$(dirname "$0")/.." && pwd)/patches"

if [ ! -d "$SRC" ]; then
  echo "!! Chromium source directory not found: $SRC" >&2
  echo "   Run scripts/pull-chromium.sh first." >&2
  exit 1
fi

echo ">>> Chromium source: $SRC"
echo ">>> Patches dir:     $PATCHES_DIR"
cd "$SRC"

if [ "$CLEAN" = "1" ]; then
  echo ">>> --clean: resetting tracked files in src/ and v8/ ..."
  git checkout -- . 2>/dev/null || true
  if [ -e "$SRC/v8/.git" ]; then
    (cd "$SRC/v8" && git checkout -- . 2>/dev/null || true)
  fi
  rm -f \
    "$SRC/third_party/blink/renderer/platform/bindings/lensku_trace_common.h" \
    "$SRC/third_party/blink/renderer/platform/bindings/lensku_trace_common.cc" \
    "$SRC/third_party/blink/renderer/platform/bindings/lensku_trace_env.h" \
    "$SRC/third_party/blink/renderer/platform/bindings/lensku_trace_env.cc"
fi

shopt -s nullglob
APPLIED=0
SKIPPED=0
FAILED=0
for p in "$PATCHES_DIR"/*.patch; do
  name=$(basename "$p")
  if git apply --reverse --check "$p" 2>/dev/null; then
    echo "  [skip] already applied: $name"
    SKIPPED=$((SKIPPED + 1))
  elif git apply --check "$p" 2>/dev/null; then
    git apply "$p"
    echo "  [apply] $name"
    APPLIED=$((APPLIED + 1))
  elif git apply --reverse --check -C0 "$p" 2>/dev/null; then
    echo "  [skip] already applied (adjacent context changed): $name"
    SKIPPED=$((SKIPPED + 1))
  else
    echo "  [FAIL] cannot apply cleanly (conflict or wrong Chromium version): $name" >&2
    FAILED=1
  fi
done

if [ "$FAILED" = "1" ]; then
  echo ">>> ERROR: one or more patches failed. Do not build an incomplete tree." >&2
  exit 1
fi

echo ">>> Done (applied: $APPLIED, skipped: $SKIPPED). Next: bash scripts/build.sh $SRC"
