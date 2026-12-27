#!/usr/bin/env bash
# ============================================================
# Build Lensku Lab (Chromium 149.0.7827.200) — single source of truth for GN args.
#
# Usage:
#   bash scripts/build.sh                       # builds ~/chromium/src -> out/Default
#   bash scripts/build.sh /path/to/chromium/src out/Default
#   ARGS_ONLY=1 bash scripts/build.sh           # print GN args without building
#
# Does NOT require depot_tools in PATH — uses gn and ninja bundled inside Chromium:
#   buildtools/linux64/gn   and   third_party/ninja/ninja
#
# Codec & DRM defaults (Wave 1 compliance baseline):
#   - proprietary_codecs=false, ffmpeg_branding="Chromium"
#     Only royalty-free codecs (VP8/VP9/AV1/Opus/Vorbis) are enabled by default.
#     Optional self-build override: set ENABLE_PROPRIETARY_CODECS=1 to compile with
#     proprietary_codecs=true and ffmpeg_branding="Chrome" for H.264/AAC playback.
#     Note: H.264/AAC are patent-encumbered; anyone distributing binaries with
#     proprietary_codecs=true is solely responsible for patent licensing compliance.
#   - enable_widevine=false
#     Widevine CDM is proprietary software owned by Google LLC and MUST NOT be
#     bundled or redistributed.
# ============================================================
set -euo pipefail

SRC="${1:-$HOME/chromium/src}"
OUT="${2:-out/Default}"

if [ "${ENABLE_PROPRIETARY_CODECS:-0}" = "1" ]; then
  FFMPEG_BRANDING="Chrome"
  PROPRIETARY_CODECS="true"
else
  FFMPEG_BRANDING="Chromium"
  PROPRIETARY_CODECS="false"
fi

# Canonical GN args for Wave 1 self-builds:
# - is_component_build=true: fast incremental links & dynamic libffmpeg.so (LGPL-friendly)
# - is_official_build=false / is_chrome_branded=false: non-branded open build
GN_ARGS="is_debug=false
is_component_build=true
symbol_level=0
blink_symbol_level=0
is_official_build=false
is_chrome_branded=false
chrome_pgo_phase=0
use_remoteexec=false
dcheck_always_on=false
target_cpu=\"x64\"
ffmpeg_branding=\"$FFMPEG_BRANDING\"
proprietary_codecs=$PROPRIETARY_CODECS
enable_widevine=false"

ARGS_ONE_LINE=$(echo "$GN_ARGS" | tr '\n' ' ')

if [ -n "${ARGS_ONLY:-}" ]; then
  echo "$ARGS_ONE_LINE"
  exit 0
fi

[ -d "$SRC" ] || { echo "Chromium source directory not found: $SRC" >&2; exit 1; }
cd "$SRC"

GN="$SRC/buildtools/linux64/gn"
NINJA="$SRC/third_party/ninja/ninja"
for t in "$GN" "$NINJA"; do
  [ -x "$t" ] || { echo "Missing build tool: $t — run scripts/pull-chromium.sh first." >&2; exit 1; }
done

echo ">>> Source: $SRC"
echo ">>> Output: $OUT"
echo ">>> GN args:"
echo "$GN_ARGS" | sed 's/^/      /'

if [ -f "$OUT/args.gn" ] && ! diff -q <(echo "$GN_ARGS") <(grep -v '^\s*#' "$OUT/args.gn" | sed '/^$/d' | tr -d ' ' | sed 's/=/ = /' | sed 's/ = /=/') >/dev/null 2>&1; then
  echo ">>> Note: GN args differ from existing $OUT/args.gn — ninja may trigger a broad rebuild."
fi

"$GN" gen "$OUT" --args="$ARGS_ONE_LINE"
"$NINJA" -C "$OUT" chrome

echo ">>> Build complete: $SRC/$OUT/chrome"
echo ">>> Next: python3 examples/local-observe/run_demo.py"
