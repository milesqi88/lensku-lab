# CLI、无 Schema 解码器、差分分析与编译排错手册

[English](cli-decoder-and-diff.md) | [简体中文](cli-decoder-and-diff.zh-CN.md)

本手册涵盖 `lensku_lab.py`（`lensku-lab`）全部 **12 个子命令** 的完整参数与 `--json` 输出结构、`src/payload_decoder.py` 无 Schema 递归解码引擎、`src/session_diff.py` 双会话与环境快照差分能力，以及 Linux x64 源码编译排错指南。

`lensku_lab.py` 与 `src/` 下全部代码 **100% 仅依赖 Python >= 3.11 标准库**（`pyproject.toml` 中 `dependencies = []`）。

---

## 1. 环境变量与「免编译 vs 实机观测」命令分层

| 环境变量 | 默认值 | 用途 |
|---|---|---|
| `LENSKU_LAB_BIN` | `~/chromium/src/out/Default/chrome` | 自编译 Chromium 149 二进制路径（仅 `launch` 与 `examples/local-observe/run_demo.py` 需要） |
| `LENSKU_LAB_HOME` | `~/.lensku-lab` | 会话隔离根目录（目录 `0700`、会话元数据 `0600`），保存 UDD、JSONL 轨迹、`.ctrl` 控制文件与脚本落盘 |

- **免编译命令（任意 OS 零依赖立即可用）**：`decode`、`diff --files`、`query --file`、`export-env-bundle --file`、`diff-snapshot --bundle`。
- **实机观测会话命令（需 Linux x64 自编译 `LENSKU_LAB_BIN`）**：`launch`、`stop`、`list`、`mark`、`query <name>`、`scripts`、`search`、`export-env-checklist`、`export-env-bundle <name>`、`diff <left> <right>`、`diff-snapshot --name <name>`。

---

## 2. `lensku_lab.py` 全部 12 个子命令完整参考

### 2.1 免编译工具命令（克隆即用）

#### `decode` —— 无 Schema 载荷递归解码
```bash
python3 lensku_lab.py decode [data|-] [--input-file PATH] [--encoding auto|hex|base64|utf8]
```
- 传入 `-` 从标准输入 `stdin` 读取载荷；传入 `--input-file <path>` 直接读取磁盘原始二进制字节（内部自动按 hex 传入解码器）。
- **JSON 输出结构**：
  ```json
  {
    "steps": ["input:hex(10B)"],
    "raw_bytes_len": 10,
    "decoded_bytes_len": 10,
    "detected_formats": ["protobuf"],
    "decoded": {
      "protobuf": [
        { "field": 1, "wire": "varint", "uint": 42, "sint": 21 },
        { "field": 2, "wire": "bytes", "len": 6, "utf8": "lensku" }
      ]
    },
    "hex_preview": "082a12066c656e736b75",
    "utf8_preview": "\b*\u0012\u0006lensku"
  }
  ```

#### `diff` —— 双 JSONL 文件或双会话差分
```bash
# 免编译文件模式：
python3 lensku_lab.py diff --files <left.jsonl> <right.jsonl> [--json]

# 托管会话模式：
python3 lensku_lab.py diff <left-session> <right-session> [--left-mark M1] [--right-mark M2] [--url-contains SUBSTR] [--json]
```
- 默认输出可读 Markdown，传入 `--json` 输出结构化对象：
  ```json
  {
    "left": "run-a.jsonl",
    "right": "run-b.jsonl",
    "endpoints_left_only": [],
    "endpoints_right_only": [],
    "endpoint_diffs": [
      {
        "endpoint": "fetch:http://127.0.0.1:8000/api/submit",
        "headers_left_only": [],
        "headers_right_only": [],
        "header_value_diffs": [{ "header": "x-sig-v", "left": "1", "right": "2" }],
        "left_bodies": ["..."],
        "right_bodies": ["..."]
      }
    ],
    "storage_diffs": [],
    "env_left_only": [],
    "env_right_only": [],
    "env_value_diffs": [],
    "scripts_left_only": [],
    "scripts_right_only": [],
    "entropy_identical": true,
    "left_entropy_count": 1,
    "right_entropy_count": 1,
    "markdown": "..."
  }
  ```

#### `export-env-bundle` —— 导出标准 `lensku-lab.env-bundle.v1` JSON 环境包
```bash
# 免编译直接从 JSONL 文件导出：
python3 lensku_lab.py export-env-bundle --file <trace.jsonl> [--out bundle.json]

# 从托管会话导出：
python3 lensku_lab.py export-env-bundle <name> [--since-mark LABEL] [--caller SUBSTR] [--out bundle.json]
```
- **JSON 输出结构**：
  ```json
  {
    "schema": "lensku-lab.env-bundle.v1",
    "source": "examples/sample-trace/run-a.jsonl",
    "webidl_accesses": { "Navigator": ["userAgent (get)"] },
    "host_values": {
      "Navigator.hardwareConcurrency": 8,
      "Navigator.userAgent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/149.0.0.0"
    },
    "absent_lookups": ["Window.__lensku_debug__"],
    "descriptors": {}
  }
  ```

#### `diff-snapshot` —— 环境包与本地 JSON 基线快照对齐
```bash
python3 lensku_lab.py diff-snapshot <baseline.json> --bundle <bundle.json> [--json]
python3 lensku_lab.py diff-snapshot <baseline.json> --name <session> [--since-mark LABEL] [--caller SUBSTR] [--json]
```
- 同时兼容平铺格式（`{"Navigator.userAgent": "..."}`）与按接口嵌套格式（`{"Navigator": {"userAgent": "..."}}`）。
- **JSON 输出结构**：
  ```json
  {
    "snapshot_path": "examples/sample-trace/baseline-env.json",
    "matched": 1,
    "mismatches": [{ "key": "Navigator.hardwareConcurrency", "observed": 8, "snapshot": 16 }],
    "missing_in_snapshot": [],
    "unexpected_in_snapshot": [],
    "markdown": "..."
  }
  ```

#### `query` —— 按条件查询 JSONL 文件或会话轨迹
```bash
python3 lensku_lab.py query --file <trace.jsonl> [--probe P] [--event E] [--keyword K] [--url-contains U] [--exclude-url CSV] [--limit 40] [--head]
python3 lensku_lab.py query <name> [--since-mark LABEL] [--probe P] [--event E] [--keyword K] [--url-contains U] [--exclude-url CSV] [--limit 40] [--head]
```
- 返回 JSON `{ trace_path, total_scanned, total_matched, records, [name, since_mark] }`。
- `--limit 0` 返回全部匹配项；默认 `--limit 40` 返回最新 40 条（加 `--head` 改为返回前 40 条）。
- `--exclude-url` 支持逗号分隔多个子串，**仅匹配事件自身的 `url`/`caller` 字段而不匹配 `stack` 帧**，避免误杀被监控 SDK 包装过的正常业务请求。

---

### 2.2 实机观测会话管理命令（需 `LENSKU_LAB_BIN`）

#### `launch` —— 启动隔离观测会话
```bash
python3 lensku_lab.py launch <name> [options]
```
- 会话名 `<name>` 须满足 `[A-Za-z0-9._-]{1,64}`；若同名会话进程仍在运行会拒绝重复启动。
- **核心参数**：
  - 运行参数：`--url <url>`（默认 `about:blank`）、`--headless`、`--debug-port <int>`、`--no-sandbox`、`--bin <path>`、`--extra <flag ...>`
  - 默认开启（可显式关闭）：`--no-net` / `--net-filter <substr>`、`--no-storage` / `--storage-filter <substr>`
  - 按需开启：`--env` / `--env-filter` / `--env-stream`、`--env-values` / `--env-values-filter`、`--script`、`--crypto` / `--crypto-filter`、`--ipc` / `--ipc-filter`、`--readback` / `--readback-filter`、`--trace-json` / `--json-filter`、`--trace-codec` / `--codec-filter`
  - 确定性重放：`--freeze-time <ms[+step]>`、`--prng-seed <seed>`、`--trace-entropy` / `--entropy-filter`
- 自动注入 `--user-data-dir`、`--no-first-run`、`--no-default-browser-check`、`--disable-background-networking`、`--disable-component-update`、`--disable-field-trial-config`、`--lensku-trace-out` 与 `--lensku-trace-ctrl`。
- 返回会话 JSON：`{ name, pid, bin, url, headless, debug_port, started_at, udd, trace_path, ctrl_path, script_dir, log_path, probes, marks }`。

#### `stop` —— 停止运行中的会话
```bash
python3 lensku_lab.py stop <name>
```
- 向进程组发送 `SIGTERM`（超时 5 秒兜底 `SIGKILL`），返回 `{ name, pid, stopped }`。

#### `list` —— 列出全部会话记录
```bash
python3 lensku_lab.py list
```
- 按 `started_at` 倒序返回全部会话对象，附带 `trace_bytes` 与实时 `running` 状态。

#### `mark` —— 打标并重置去重 Epoch
```bash
python3 lensku_lab.py mark <name> [--label latest] [--no-reset-dedup]
```
- 记录 `trace.jsonl` 当前字节偏移到 `<label>` 与 `"latest"`，并默认重写 `trace.ctrl` 触发渲染进程 100 ms 内清空 `env` / `envval` 去重缓存。
- 返回 `{ name, label, offset, reset_env_dedup }`。

#### `scripts` —— 列出捕获的 JS / Wasm 落盘产物（`0004`）
```bash
python3 lensku_lab.py scripts <name> [--since-mark LABEL] [--kind script|wasm|compile|eval|function] [--keyword K] [--limit 40]
```
- 按落盘文件路径去重聚合，按 `bytes` 降序输出 `{ name, script_dir, total_unique, items: [{ probe, event, hash, bytes, url, file, preview, hits }] }`。

#### `search` —— 在落盘 `.js` 产物中检索（`0004`）
```bash
python3 lensku_lab.py search <name> <query> [--regex] [--limit 30]
```
- 扫描 `script_dir` 内全部 `*.js`（默认大小写不敏感子串，支持 `--regex`），返回 `{ name, script_dir, query, scanned_files, hits: [{ file, bytes, event, url, line, offset, snippet }] }`。

#### `export-env-checklist` —— 导出 WebIDL 访问清单（`0002`）
```bash
python3 lensku_lab.py export-env-checklist <name> [--since-mark LABEL] [--caller SUBSTR] [--out checklist.md]
```
- 按 `(Interface, Member, Access)` 汇总调用次数与示例调用者；默认打印 Markdown，指定 `--out` 时写文件并输出摘要 JSON `{ name, interfaces, unique_items, out_path }`。

---

## 3. `src/payload_decoder.py` 递归自动识别机制

`decode_payload(data, encoding="auto")` 按以下确定性流水线层层剥离，零第三方依赖：

1. **输入层解码（`_to_raw_bytes`）**：
   - 显式 `hex`（忽略空白/`:`/`,`/`-` 及可选 `0x`）、`base64`（URL-safe 且自动补齐 `=`）或 `utf8`；
   - `auto` 判定顺序：JWT 三段式 → 偶数长度十六进制（>=4 字符）→ Base64/Base64URL（>=8 字符且非 `{`/`[` 开头）→ UTF-8 兜底。
2. **自动解压缩**：识别 gzip 魔数（`1f 8b`）或 zlib 头（`78 01` / `78 5e` / `78 9c` / `78 da`），并在 `steps` 中记录 `"gunzip(NB)"` / `"zlib_inflate(NB)"`。
3. **文本协议层**：尝试 UTF-8 解码，依次识别 JWT（自动剥离 `Bearer ` 前缀，输出 header / payload / signature 字节与 hex）、JSON（`{...}` / `[...]`）及 URL 表单（`k=v&...`）。
4. **gRPC 5 字节帧头**：检查 `[compressed:1][uint32_be_len:4]` 与总长度精确匹配；若 `compressed == 1` 且内层为 gzip 则先解压，再执行无 Schema Protobuf 解码（输出至 `grpc_protobuf`）。
5. **原始二进制协议层**（在未命中 JSON / JWT 时执行）：
   - **Protobuf**（`_try_decode_protobuf`，最大深度 6、上限 500 字段）：支持 varint（同时给出 `uint` 与 ZigZag `sint`）、`fixed64`（`uint64` + 有限 `double`）、`fixed32`（`uint32` + 有限 `float`）、以及 length-delimited `bytes`（可打印率 >= 92% 输出 `utf8`，否则递归尝试嵌套 Protobuf，兜底输出前 128B `hex`）。
   - **MessagePack**（`_try_decode_msgpack`，最大深度 16）：覆盖 fixint/int/uint、fixmap/map16/32、fixarray/array16/32、str/bin、float32/64、bool/nil。
   - **CBOR**（`_try_decode_cbor`，最大深度 16）：覆盖 Major Type 0–7（含语义 Tag、半/单/双精度浮点、map/array、字节串与文本串）。

---

## 4. 双会话对比与对接 `lensku-runtime`（`src/session_diff.py`）

### 4.1 双次运行对比排障（`diff`）
- 启动两次观测会话时使用相同的 `--freeze-time` 与 `--prng-seed`，消除时间与随机噪声（`entropy_identical: true` 即证明确定性对拍成立）。
- 重点关注 `endpoint_diffs`（增删请求头、值差异、Body SHA-256 差异）、`storage_diffs`、`env_left_only` / `env_right_only`、`env_value_diffs` 及 `scripts_left_only` / `scripts_right_only`。

### 4.2 对接 `lensku-runtime` 做离线环境基线对齐（`export-env-bundle` + `diff-snapshot`）
1. 在真实观测会话开启 `--env --env-values`，导出 `env-bundle.json`（`lensku-lab.env-bundle.v1`）。
2. 用 `lensku_lab.py diff-snapshot baseline.json --bundle env-bundle.json --json` 对齐离线 `lensku-runtime` 的环境快照：
   - `mismatches`：实机返回值与离线快照不一致的宿主属性；
   - `missing_in_snapshot`：页面实际读取但离线快照缺失的属性；
   - `unexpected_in_snapshot`：实机确认**不存在**（`absent_lookups`，`exists: false`）但离线快照误定义的属性。
3. 结合 `bundle["descriptors"]` 校验离线属性描述符（`configurable`、`enumerable`、`has_get`、`writable`）是否与真机一致。

---

## 5. Linux x64 源码编译与排错

### 标准构建流程
```bash
bash scripts/pull-chromium.sh              # 拉取并锁定 Chromium 149.0.7827.200（约 47 GB）
bash scripts/apply-patches.sh ~/chromium/src
bash scripts/build.sh ~/chromium/src       # 默认 proprietary_codecs=false, enable_widevine=false

export LENSKU_LAB_BIN=~/chromium/src/out/Default/chrome
bash tools/check-build.sh
python3 tools/test_wave1_tools.py
python3 examples/local-observe/run_demo.py
```

### 常见排错表

| 现象 | 原因 | 处理方式 |
|---|---|---|
| `apply-patches.sh` 报 `[FAIL]` | 上游源码未锁定到 `149.0.7827.200` 或存在冲突修改 | 核验 `git -C ~/chromium/src describe --tags` 为 `149.0.7827.200`；使用 `bash scripts/apply-patches.sh --clean ~/chromium/src` 重置 `src/` 与 `v8/` 并清理旧生成文件后重打 |
| `gclient sync` 遇到 HTTP 429 | 上游限流 | `scripts/pull-chromium.sh` 已内置 8 次重试；如仍中断可进源码目录手动续跑 `gclient sync --no-history --shallow --jobs 2`（或传 `PROXY=http://...`） |
| `scripts/build.sh` 提示触发大范围重编 | 既有 `out/Default/args.gn` 与 Wave 1 自由编解码器默认参数不同 | 首次切换合规默认参数时属正常现象；如需保留原 `out/Default`，可指定独立输出目录 `bash scripts/build.sh ~/chromium/src out/LenskuLab` |
| `launch` 报 `Chromium binary not found` | 未设置 `LENSKU_LAB_BIN` 且默认路径不存在 | 设置 `export LENSKU_LAB_BIN=/path/to/chrome` 或传 `--bin`（若仅需解码/差分可直接用免编译命令） |
| 开启 `--lensku-freeze-time` 时 `--headless=new --dump-dom` 卡住 | `--dump-dom` 依赖内部计时器完成，时钟冻结后不会自然推进 | 不要配合 `--dump-dom` 使用冻结时钟，改用 `lensku_lab.py launch --headless` 或参照 `tools/check-build.sh` 轮询 JSONL 后退出 |
| `envval` 中未见 `Navigator.userAgent` 的 `get` 事件 | Blink 高速 WebIDL 属性 getter 直接走 C++ 回调，不经过 V8 `GetPropertyWithAccessor` | 同时开启 `--lensku-trace-env`（`0002` 覆盖全部 WebIDL 属性访问）与 `--lensku-trace-env-values`（`0008` 覆盖 V8 宿主 accessor、`absent` 与 `descriptor`） |
