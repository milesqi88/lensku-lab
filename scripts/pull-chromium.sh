#!/usr/bin/env bash
# ============================================================
# Fetch & pin upstream Chromium source for Lensku Lab
#
# Usage:
#   bash scripts/pull-chromium.sh
#   PROXY=http://127.0.0.1:8080 SRC_ROOT=$HOME/chromium bash scripts/pull-chromium.sh
# ============================================================
set -euo pipefail

PROXY="${PROXY:-}"
SRC_ROOT="${SRC_ROOT:-$HOME/chromium}"

# Pinned upstream Chromium release tag for Lensku Lab Wave 1.
CHROMIUM_TAG="149.0.7827.200"

echo ">>> Source root:   $SRC_ROOT"
echo ">>> Chromium tag:  $CHROMIUM_TAG"
if [ -n "$PROXY" ]; then
  echo ">>> Proxy:         $PROXY"
  export http_proxy="$PROXY"
  export https_proxy="$PROXY"
  export HTTP_PROXY="$PROXY"
  export HTTPS_PROXY="$PROXY"
  export all_proxy="$PROXY"
  export ALL_PROXY="$PROXY"
  export no_proxy="localhost,127.0.0.1"
  # Scope git proxy strictly to this process (never mutates global git config).
  export GIT_CONFIG_COUNT=2
  export GIT_CONFIG_KEY_0=http.proxy  GIT_CONFIG_VALUE_0="$PROXY"
  export GIT_CONFIG_KEY_1=https.proxy GIT_CONFIG_VALUE_1="$PROXY"
fi

# 1. Install depot_tools (only needed for fetch / gclient sync)
if [ ! -d "$HOME/depot_tools" ]; then
  echo ">>> Cloning depot_tools ..."
  git clone https://chromium.googlesource.com/chromium/tools/depot_tools.git "$HOME/depot_tools"
else
  echo ">>> depot_tools already exists, skipping"
fi
export PATH="$HOME/depot_tools:$PATH"
export DEPOT_TOOLS_UPDATE=1

# 2. Shallow fetch Chromium (--no-history saves tens of GB of traffic)
mkdir -p "$SRC_ROOT"
cd "$SRC_ROOT"

if [ ! -f .gclient ]; then
  echo ">>> Running fetch --no-history --nohooks chromium ..."
  fetch --no-history --nohooks chromium
else
  echo ">>> .gclient already exists, skipping fetch"
fi

cd "$SRC_ROOT/src"

# 3. Pin exact tag BEFORE gclient sync so DEPS match the target version
echo ">>> Pinning Chromium tag $CHROMIUM_TAG ..."
git fetch --depth 1 origin "tag" "$CHROMIUM_TAG"
git checkout "$CHROMIUM_TAG"

# 4. Sync dependencies & run hooks with low concurrency + retries (mitigates 429)
echo ">>> Running gclient sync (--no-history --shallow --jobs 4) ..."
SYNC_OK=0
for attempt in 1 2 3 4 5 6 7 8; do
  echo ">>> sync attempt $attempt/8 ..."
  if gclient sync --no-history --shallow --jobs 4; then
    SYNC_OK=1
    echo ">>> gclient sync succeeded"
    break
  fi
  echo "!! attempt $attempt did not complete (often transient 429), retrying in 30s ..."
  sleep 30
done
if [ "$SYNC_OK" != "1" ]; then
  echo "!! gclient sync failed after 8 attempts; source tree is incomplete." >&2
  echo "   Resume manually in $SRC_ROOT/src: gclient sync --no-history --shallow --jobs 2" >&2
  exit 1
fi

# 5. Install Linux build dependencies (first run requires sudo)
echo ">>> Installing Linux build dependencies (may prompt for sudo) ..."
if ! ./build/install-build-deps.sh --no-prompt; then
  echo "!! install-build-deps.sh failed. Inspect output and run manually in $SRC_ROOT/src." >&2
  exit 1
fi

echo ""
echo "============================================================"
echo ">>> Done. Source tree: $SRC_ROOT/src (Chromium $CHROMIUM_TAG)"
echo ">>> Next: bash scripts/apply-patches.sh $SRC_ROOT/src"
echo ">>>       bash scripts/build.sh $SRC_ROOT/src"
echo "============================================================"
