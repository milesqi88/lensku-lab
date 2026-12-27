# Third-Party Notices & Upstream License Matrix

Lensku Lab (`https://lensku.com/lab/`) is distributed as **Source Available** under the **Lensku Personal Use License 1.0** (see `LICENSE`). That license applies **only** to original Lensku-authored scripts, Python modules, tooling, and documentation.

All upstream Chromium, Blink, and V8 modifications in `patches/` remain governed strictly by their respective original open-source licenses as detailed below.

---

## 1. Upstream Chromium Base (Not Bundled in This Repository)

- **Component:** Chromium `149.0.7827.200` (Linux Stable) + bundled V8 submodule
- **Source:** `https://chromium.googlesource.com/chromium/src` (fetched by user via `scripts/pull-chromium.sh`)
- **License:** BSD-3-Clause (with third-party components in the Chromium tree governed by their respective licenses as enumerated in Chromium's `about:credits` / `CREDITS.html`).
- **Build Defaults in Wave 1 (`scripts/build.sh`):**
  - `is_chrome_branded = false`
  - `proprietary_codecs = false` (royalty-free codecs only by default)
  - `ffmpeg_branding = "Chromium"` (upstream Chromium FFmpeg is LGPL-2.1+; `is_component_build = true` links `libffmpeg.so` dynamically)
  - `enable_widevine = false` (Widevine CDM is **not** included and **must never** be redistributed)
  - `google_api_key`, `google_default_client_id`, `google_default_client_secret` are all unset (`""`)

---

## 2. Wave 1 Upstream Patches (`patches/`) — Pure BSD-2 / BSD-3 Matrix (0 LGPL)

Wave 1 contains **8 pure-BSD patches** touching **31 unique files** (**4 newly created BSD-3-Clause files**, **22 upstream BSD-3-Clause files**, **5 upstream BSD-2-Clause files**, and **0 LGPL files**).

> Note: Three optional probes that touch LGPL-2.0-or-later upstream Blink files (`document.cc`, `xml_http_request.cc`, `dom/events/event.cc`) and active debugging/override probes are intentionally excluded from Wave 1 and scheduled for isolated publication in Wave 2.

| File Path | Wave 1 Patch(es) | License |
|---|---|---|
| `content/browser/renderer_host/render_process_host_impl.cc` | `0001`–`0008` | **BSD-3-Clause** (Chromium Authors) |
| `third_party/blink/renderer/platform/BUILD.gn` | `0001`, `0002` | **BSD-3-Clause** (Chromium Authors) |
| `third_party/blink/renderer/platform/bindings/lensku_trace_common.h` | `0001` (new) | **BSD-3-Clause** |
| `third_party/blink/renderer/platform/bindings/lensku_trace_common.cc` | `0001` (new) | **BSD-3-Clause** |
| `third_party/blink/renderer/platform/bindings/lensku_trace_env.h` | `0002` (new) | **BSD-3-Clause** |
| `third_party/blink/renderer/platform/bindings/lensku_trace_env.cc` | `0002` (new) | **BSD-3-Clause** |
| `third_party/blink/renderer/bindings/scripts/bind_gen/interface.py` | `0002` | **BSD-3-Clause** (Chromium Authors) |
| `third_party/blink/renderer/core/fetch/global_fetch.cc` | `0003` | **BSD-3-Clause** (Chromium Authors) |
| `third_party/blink/renderer/modules/websockets/dom_websocket.cc` | `0003` | **BSD-3-Clause** (Google Inc.) |
| `third_party/blink/renderer/modules/storage/storage_area.cc` | `0003` | **BSD-2-Clause** (Apple Inc.) |
| `third_party/blink/renderer/bindings/core/v8/v8_script_runner.cc` | `0004` | **BSD-2-Clause** (Google Inc.) |
| `v8/src/codegen/compiler.cc` | `0004` | **BSD-3-Clause** (V8 Project Authors) |
| `v8/src/wasm/wasm-engine.cc` | `0004` | **BSD-3-Clause** (V8 Project Authors) |
| `third_party/blink/renderer/core/frame/dom_window.cc` | `0005` | **BSD-3-Clause** (Chromium Authors) |
| `third_party/blink/renderer/core/html/canvas/html_canvas_element.cc` | `0005` | **BSD-2-Clause** (Apple Inc.) |
| `third_party/blink/renderer/core/workers/dedicated_worker.cc` | `0005` | **BSD-3-Clause** (Chromium Authors) |
| `third_party/blink/renderer/core/workers/dedicated_worker_global_scope.cc` | `0005` | **BSD-3-Clause** (Google Inc.) |
| `third_party/blink/renderer/modules/canvas/canvas2d/base_rendering_context_2d.cc` | `0005` | **BSD-3-Clause** (Chromium Authors) |
| `third_party/blink/renderer/modules/crypto/subtle_crypto.cc` | `0005` | **BSD-3-Clause** (Google Inc.) |
| `third_party/blink/renderer/modules/webgl/webgl_rendering_context_base.cc` | `0005` | **BSD-2-Clause** (Apple Inc.) |
| `third_party/blink/renderer/core/dom/scripted_animation_controller.cc` | `0006` | **BSD-2-Clause** (Google Inc.) |
| `third_party/blink/renderer/core/timing/performance.cc` | `0006` | **BSD-3-Clause** (Google Inc.) |
| `third_party/blink/renderer/modules/crypto/crypto.cc` | `0006` | **BSD-3-Clause** (Google Inc.) |
| `v8/src/numbers/math-random.cc` | `0006` | **BSD-3-Clause** (V8 Project Authors) |
| `v8/src/objects/js-objects.cc` | `0006`, `0008` | **BSD-3-Clause** (V8 Project Authors) |
| `third_party/blink/renderer/core/frame/universal_global_scope.cc` | `0007` | **BSD-3-Clause** (Chromium Authors) |
| `third_party/blink/renderer/modules/beacon/navigator_beacon.cc` | `0007` | **BSD-3-Clause** (Chromium Authors) |
| `third_party/blink/renderer/modules/encoding/text_decoder.cc` | `0007` | **BSD-3-Clause** (Google Inc.) |
| `third_party/blink/renderer/modules/encoding/text_encoder.cc` | `0007` | **BSD-3-Clause** (Google Inc.) |
| `v8/src/builtins/builtins-json.cc` | `0007` | **BSD-3-Clause** (V8 Project Authors) |
| `v8/src/objects/objects.cc` | `0008` | **BSD-3-Clause** (V8 Project Authors) |

---

## 3. Python Runtime & Local Verification Assets

- **Third-Party Python Dependencies:** **0 required** (`lensku_lab.py`, `src/session.py`, `src/payload_decoder.py`, `src/session_diff.py`, `examples/local-observe/run_demo.py`, and `tools/test_wave1_tools.py` all run exclusively on the **Python 3.11+ standard library**).
- **Local HTML Assets:** `examples/local-observe/probe.html` is 100% self-contained with **zero** external CDN scripts or stylesheets.

---

## 4. Non-Distribution & Trademark Disclaimers

1. **No Widevine CDM Redistribution:** This repository does not include, download, or redistribute Widevine CDM binaries. `enable_widevine` defaults to `false` in `scripts/build.sh`.
2. **Patent-Encumbered Codecs Disabled by Default:** `scripts/build.sh` defaults to `proprietary_codecs = false` and `ffmpeg_branding = "Chromium"`. Users who opt in locally via `ENABLE_PROPRIETARY_CODECS=1` are solely responsible for complying with any applicable codec patent licenses in their jurisdiction.
3. **Trademark Non-Affiliation:** Lensku Lab is an independent project and is **not** affiliated with, endorsed by, or sponsored by Google LLC or the Google Chrome project. "Google" and "Chrome" are trademarks of Google LLC.
