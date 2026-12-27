"""Standalone Chromium runtime observation session manager (100% Python stdlib).

Manages isolated Chromium sessions for Lensku Lab Wave 1:
  - Isolated per-session user-data-dir, JSONL trace file, control epoch file,
    and captured script/Wasm artifact directory under $LENSKU_LAB_HOME.
  - All 16 Wave 1 pure-BSD switches (--lensku-trace-*, --lensku-freeze-time,
    --lensku-prng-seed).
  - Structured JSONL query, mark/epoch reset, script/Wasm index & search,
    WebIDL checklist export, and generic JSON environment bundle export.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

DEFAULT_BIN = Path.home() / "chromium" / "src" / "out" / "Default" / "chrome"
DEFAULT_HOME = Path.home() / ".lensku-lab"


class LabError(RuntimeError):
    """Raised on session configuration, binary lookup, or query errors."""


def lab_home() -> Path:
    raw = os.environ.get("LENSKU_LAB_HOME")
    p = Path(raw).expanduser() if raw else DEFAULT_HOME
    p.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass
    return p


def lab_chrome_bin(override: str | Path | None = None) -> Path:
    if override:
        p = Path(override).expanduser()
    else:
        env = os.environ.get("LENSKU_LAB_BIN")
        p = Path(env).expanduser() if env else DEFAULT_BIN
    if not p.exists():
        raise LabError(
            f"Chromium binary not found: {p}\n"
            "Build it with scripts/build.sh or set LENSKU_LAB_BIN=/path/to/chrome."
        )
    return p


def _sessions_dir() -> Path:
    d = lab_home() / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _validate_name(name: str) -> str:
    if not name or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", name):
        raise LabError(
            f"Invalid session name {name!r}: use 1-64 characters from [A-Za-z0-9._-]."
        )
    return name


def _session_file(name: str) -> Path:
    return _sessions_dir() / f"{_validate_name(name)}.session.json"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def load_session(name: str) -> dict[str, Any]:
    p = _session_file(name)
    if not p.exists():
        raise LabError(
            f"Session {name!r} does not exist. Start one with `lensku-lab launch {name}`."
        )
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise LabError(f"Corrupted session metadata at {p}: {e}") from e


def _save_session(name: str, sess: dict[str, Any]) -> None:
    p = _session_file(name)
    p.write_text(json.dumps(sess, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def list_sessions() -> list[dict[str, Any]]:
    sdir = _sessions_dir()
    out: list[dict[str, Any]] = []
    for p in sdir.glob("*.session.json"):
        try:
            s = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        tp = Path(s.get("trace_path", ""))
        s["trace_bytes"] = tp.stat().st_size if tp.exists() else 0
        s["running"] = _pid_alive(int(s.get("pid") or 0))
        out.append(s)
    out.sort(key=lambda x: x.get("started_at", 0), reverse=True)
    return out


def build_trace_flags(
    *,
    trace_path: Path,
    ctrl_path: Path | None = None,
    script_dir: Path | None = None,
    env: bool = False,
    env_filter: str = "",
    env_stream: bool = False,
    env_values: bool = False,
    env_values_filter: str = "",
    net: bool = True,
    net_filter: str = "",
    storage: bool = True,
    storage_filter: str = "",
    script: bool = False,
    crypto: bool = False,
    crypto_filter: str = "",
    ipc: bool = False,
    ipc_filter: str = "",
    readback: bool = False,
    readback_filter: str = "",
    freeze_time: str = "",
    prng_seed: str = "",
    trace_entropy: bool = False,
    entropy_filter: str = "",
    trace_json: bool = False,
    json_filter: str = "",
    trace_codec: bool = False,
    codec_filter: str = "",
) -> tuple[list[str], list[str]]:
    """Build Wave 1 `--lensku-*` Chromium switches and human-readable probe labels."""
    flags: list[str] = [f"--lensku-trace-out={trace_path}"]
    probes: list[str] = []

    if ctrl_path is not None:
        flags.append(f"--lensku-trace-ctrl={ctrl_path}")

    if env or env_filter or env_stream:
        flags.append(
            f"--lensku-trace-env={env_filter}" if env_filter else "--lensku-trace-env"
        )
        if env_stream:
            flags.append("--lensku-trace-env-stream")
        probes.append(f"env({env_filter or '*'}{',stream' if env_stream else ''})")

    if env_values or env_values_filter:
        flags.append(
            f"--lensku-trace-env-values={env_values_filter}"
            if env_values_filter
            else "--lensku-trace-env-values"
        )
        probes.append(f"envval({env_values_filter or '*'})")

    if net or net_filter:
        flags.append(
            f"--lensku-trace-net={net_filter}" if net_filter else "--lensku-trace-net"
        )
        probes.append(f"net({net_filter or '*'})")

    if storage or storage_filter:
        flags.append(
            f"--lensku-trace-storage={storage_filter}"
            if storage_filter
            else "--lensku-trace-storage"
        )
        probes.append(f"storage({storage_filter or '*'})")

    if script and script_dir is not None:
        script_dir.mkdir(parents=True, exist_ok=True)
        flags.append(f"--lensku-trace-script={script_dir}")
        probes.append("script+wasm")

    if crypto or crypto_filter:
        flags.append(
            f"--lensku-trace-crypto={crypto_filter}"
            if crypto_filter
            else "--lensku-trace-crypto"
        )
        probes.append(f"crypto({crypto_filter or '*'})")

    if ipc or ipc_filter:
        flags.append(
            f"--lensku-trace-ipc={ipc_filter}" if ipc_filter else "--lensku-trace-ipc"
        )
        probes.append(f"ipc({ipc_filter or '*'})")

    if readback or readback_filter:
        flags.append(
            f"--lensku-trace-readback={readback_filter}"
            if readback_filter
            else "--lensku-trace-readback"
        )
        probes.append(f"readback({readback_filter or '*'})")

    if freeze_time:
        flags.append(f"--lensku-freeze-time={freeze_time}")
        probes.append(f"freeze-time({freeze_time})")

    if prng_seed:
        flags.append(f"--lensku-prng-seed={prng_seed}")
        probes.append(f"prng-seed({prng_seed})")

    if trace_entropy or entropy_filter:
        flags.append(
            f"--lensku-trace-entropy={entropy_filter}"
            if entropy_filter
            else "--lensku-trace-entropy"
        )
        probes.append(f"entropy({entropy_filter or '*'})")

    if trace_json or json_filter:
        flags.append(
            f"--lensku-trace-json={json_filter}"
            if json_filter
            else "--lensku-trace-json"
        )
        probes.append(f"json({json_filter or '*'})")

    if trace_codec or codec_filter:
        flags.append(
            f"--lensku-trace-codec={codec_filter}"
            if codec_filter
            else "--lensku-trace-codec"
        )
        probes.append(f"codec({codec_filter or '*'})")

    return flags, probes


def launch_session(
    name: str,
    *,
    url: str = "about:blank",
    headless: bool = False,
    debug_port: int | None = None,
    no_sandbox: bool = False,
    bin_override: str | Path | None = None,
    extra: list[str] | None = None,
    **probe_kwargs: Any,
) -> dict[str, Any]:
    """Launch an isolated Chromium process wired to Wave 1 telemetry outputs."""
    _validate_name(name)
    existing_file = _session_file(name)
    if existing_file.exists():
        old = load_session(name)
        if _pid_alive(int(old.get("pid") or 0)):
            raise LabError(
                f"Session {name!r} is already running (pid={old['pid']}). Stop it first."
            )

    binp = lab_chrome_bin(bin_override)
    run_dir = _sessions_dir() / name
    udd = run_dir / "udd"
    run_dir.mkdir(parents=True, exist_ok=True)
    udd.mkdir(parents=True, exist_ok=True)

    ts = int(time.time())
    trace_path = run_dir / f"trace-{ts}.jsonl"
    ctrl_path = run_dir / f"trace-{ts}.ctrl"
    script_dir = run_dir / f"scripts-{ts}"
    log_path = run_dir / f"chrome-{ts}.log"

    trace_path.touch()
    ctrl_path.write_text("0\n", encoding="utf-8")

    trace_flags, enabled_probes = build_trace_flags(
        trace_path=trace_path,
        ctrl_path=ctrl_path,
        script_dir=script_dir if probe_kwargs.get("script") else None,
        **probe_kwargs,
    )

    cmd: list[str] = [
        str(binp),
        f"--user-data-dir={udd}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-field-trial-config",
    ]
    if headless:
        cmd.append("--headless=new")
    if no_sandbox:
        cmd.append("--no-sandbox")
    if debug_port is not None:
        cmd.append(f"--remote-debugging-port={debug_port}")
    cmd.extend(trace_flags)
    if extra:
        cmd.extend(extra)
    cmd.append(url)

    log_fp = log_path.open("wb")
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=log_fp,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    finally:
        log_fp.close()

    sess = {
        "name": name,
        "pid": proc.pid,
        "bin": str(binp),
        "url": url,
        "headless": headless,
        "debug_port": debug_port,
        "started_at": time.time(),
        "udd": str(udd),
        "trace_path": str(trace_path),
        "ctrl_path": str(ctrl_path),
        "script_dir": str(script_dir) if probe_kwargs.get("script") else None,
        "log_path": str(log_path),
        "probes": enabled_probes,
        "marks": {"start": {"offset": 0, "ts": time.time()}},
    }
    _save_session(name, sess)
    return sess


def stop_session(name: str, *, timeout: float = 5.0) -> dict[str, Any]:
    """Terminate a running Lensku Lab session."""
    sess = load_session(name)
    pid = int(sess.get("pid") or 0)
    was_alive = _pid_alive(pid)
    if was_alive:
        try:
            os.killpg(pid, signal.SIGTERM)
        except OSError:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        deadline = time.time() + timeout
        while time.time() < deadline and _pid_alive(pid):
            time.sleep(0.1)
        if _pid_alive(pid):
            try:
                os.killpg(pid, signal.SIGKILL)
            except OSError:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
    return {"name": name, "pid": pid, "stopped": was_alive}


def trace_mark(
    name: str,
    *,
    label: str = "latest",
    reset_env_dedup: bool = True,
) -> dict[str, Any]:
    """Record a byte-offset bookmark in trace.jsonl and optionally bump ctrl epoch."""
    sess = load_session(name)
    trace_path = Path(sess["trace_path"])
    offset = trace_path.stat().st_size if trace_path.exists() else 0
    now = time.time()
    mark_info = {"offset": offset, "ts": now}
    sess.setdefault("marks", {})[label] = mark_info
    sess["marks"]["latest"] = mark_info
    _save_session(name, sess)

    if reset_env_dedup and sess.get("ctrl_path"):
        try:
            Path(sess["ctrl_path"]).write_text(
                f"{now:.6f} {label}\n", encoding="utf-8"
            )
        except OSError:
            pass
    return {
        "name": name,
        "label": label,
        "offset": offset,
        "reset_env_dedup": reset_env_dedup,
    }


def iter_jsonl(trace_path: Path, offset: int = 0) -> Iterator[dict[str, Any]]:
    if not trace_path.exists():
        return
    with trace_path.open("rb") as f:
        if offset > 0:
            f.seek(offset)
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            try:
                yield json.loads(line.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                continue


def _normalize_terms(val: str | list[str] | None) -> list[str]:
    if not val:
        return []
    if isinstance(val, str):
        return [s.strip().lower() for s in val.split(",") if s.strip()]
    return [str(s).strip().lower() for s in val if str(s).strip()]


def query_jsonl(
    trace_path: Path,
    *,
    offset: int = 0,
    probe: str | None = None,
    event: str | None = None,
    keyword: str | None = None,
    url_contains: str | None = None,
    exclude_url: str | list[str] | None = None,
    limit: int = 40,
    tail: bool = True,
) -> dict[str, Any]:
    """Filter records from any Lensku Lab JSONL file."""
    kw_low = keyword.lower() if keyword else None
    url_low = url_contains.lower() if url_contains else None
    ex_urls = _normalize_terms(exclude_url)

    matched: list[dict[str, Any]] = []
    total_scanned = 0
    for rec in iter_jsonl(trace_path, offset):
        total_scanned += 1
        if probe and rec.get("probe") != probe:
            continue
        if event and rec.get("event") != event:
            continue
        if url_low:
            urls = [
                str(rec.get("url", "")).lower(),
                str(rec.get("caller", "")).lower(),
            ]
            for fr in rec.get("stack") or []:
                urls.append(str(fr.get("url", "")).lower())
            if not any(url_low in u for u in urls):
                continue
        if ex_urls:
            own_urls = [
                str(rec.get("url", "")).lower(),
                str(rec.get("caller", "")).lower(),
            ]
            if any(ex in u for ex in ex_urls for u in own_urls):
                continue
        if kw_low:
            blob = json.dumps(rec, ensure_ascii=False).lower()
            if kw_low not in blob:
                continue
        matched.append(rec)

    total_matched = len(matched)
    if limit > 0 and len(matched) > limit:
        matched = matched[-limit:] if tail else matched[:limit]

    return {
        "trace_path": str(trace_path),
        "total_scanned": total_scanned,
        "total_matched": total_matched,
        "records": matched,
    }


def trace_query(
    name: str,
    *,
    since_mark: str | None = None,
    probe: str | None = None,
    event: str | None = None,
    keyword: str | None = None,
    url_contains: str | None = None,
    exclude_url: str | list[str] | None = None,
    limit: int = 40,
    tail: bool = True,
) -> dict[str, Any]:
    sess = load_session(name)
    offset = 0
    if since_mark:
        marks = sess.get("marks") or {}
        if since_mark not in marks:
            raise LabError(
                f"Mark {since_mark!r} not found. Available marks: {', '.join(sorted(marks))}"
            )
        offset = int(marks[since_mark]["offset"])
    res = query_jsonl(
        Path(sess["trace_path"]),
        offset=offset,
        probe=probe,
        event=event,
        keyword=keyword,
        url_contains=url_contains,
        exclude_url=exclude_url,
        limit=limit,
        tail=tail,
    )
    res["name"] = name
    res["since_mark"] = since_mark
    return res


def list_captured_scripts(
    name: str,
    *,
    since_mark: str | None = None,
    kind: str | None = None,
    keyword: str | None = None,
    limit: int = 40,
) -> dict[str, Any]:
    sess = load_session(name)
    res_all = trace_query(name, since_mark=since_mark, limit=0)
    seen_files: dict[str, dict[str, Any]] = {}
    kw_low = keyword.lower() if keyword else None
    for r in res_all["records"]:
        p = r.get("probe")
        if p not in ("script", "wasm"):
            continue
        ev = r.get("event", "")
        if kind and kind not in (p, ev):
            continue
        fpath = r.get("file", "")
        if kw_low and kw_low not in json.dumps(r, ensure_ascii=False).lower():
            continue
        if fpath not in seen_files:
            seen_files[fpath] = {
                "probe": p,
                "event": ev,
                "hash": r.get("hash", ""),
                "bytes": r.get("bytes", 0),
                "url": r.get("url", ""),
                "file": fpath,
                "preview": r.get("preview", ""),
                "hits": 1,
            }
        else:
            seen_files[fpath]["hits"] += 1

    items = sorted(seen_files.values(), key=lambda x: (-x["bytes"], x["file"]))
    total = len(items)
    if limit > 0:
        items = items[:limit]
    return {
        "name": name,
        "script_dir": sess.get("script_dir"),
        "total_unique": total,
        "items": items,
    }


def search_captured_scripts(
    name: str,
    *,
    query: str,
    is_regex: bool = False,
    max_matches: int = 30,
) -> dict[str, Any]:
    sess = load_session(name)
    sdir = sess.get("script_dir")
    if not sdir or not Path(sdir).exists():
        raise LabError(
            f"Session {name!r} was not launched with --script (--lensku-trace-script)."
        )
    meta_by_file: dict[str, dict[str, Any]] = {}
    for rec in iter_jsonl(Path(sess["trace_path"])):
        if rec.get("probe") == "script" and rec.get("file"):
            meta_by_file.setdefault(rec["file"], rec)

    pat = re.compile(query, re.IGNORECASE) if is_regex else None
    q_low = query.lower()
    hits: list[dict[str, Any]] = []
    scanned = 0
    for fp in sorted(Path(sdir).glob("*.js")):
        scanned += 1
        try:
            text = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if pat:
            m = pat.search(text)
            idx = m.start() if m else -1
        else:
            idx = text.lower().find(q_low)
        if idx < 0:
            continue
        start = max(0, idx - 80)
        end = min(len(text), idx + 140)
        snippet = text[start:end].replace("\n", "\\n")
        line_no = text.count("\n", 0, idx) + 1
        meta = meta_by_file.get(str(fp), {})
        hits.append(
            {
                "file": str(fp),
                "bytes": len(text),
                "event": meta.get("event", "js"),
                "url": meta.get("url", ""),
                "line": line_no,
                "offset": idx,
                "snippet": snippet,
            }
        )
        if len(hits) >= max_matches:
            break
    return {
        "name": name,
        "script_dir": sdir,
        "query": query,
        "scanned_files": scanned,
        "hits": hits,
    }


def export_env_checklist(
    name: str,
    *,
    since_mark: str | None = None,
    caller_contains: str | None = None,
    out_path: str | None = None,
) -> dict[str, Any]:
    """Summarize WebIDL API accesses (patch 0002) into a Markdown checklist."""
    res = trace_query(
        name,
        since_mark=since_mark,
        probe="env",
        url_contains=caller_contains,
        limit=0,
    )
    grouped: dict[str, dict[tuple[str, str], dict[str, Any]]] = defaultdict(dict)
    for rec in res["records"]:
        iface = rec.get("interface", "?")
        member = rec.get("member", "?")
        access = rec.get("access", "?")
        caller = f"{rec.get('caller', '?')}:{rec.get('line', 0)}"
        entry = grouped[iface].setdefault(
            (member, access), {"count": 0, "callers": set()}
        )
        entry["count"] += 1
        if len(entry["callers"]) < 5:
            entry["callers"].add(caller)

    lines = [
        f"# WebIDL API Access Checklist (`{name}`)",
        "",
        f"- Source: `{res['trace_path']}`",
        f"- Filter: `since_mark={since_mark or 'start'}`, `caller_contains={caller_contains or '*'}`",
        f"- Raw records: {res['total_matched']} | Unique interfaces: {len(grouped)}",
        "",
        "| Interface | Member | Access | Count | Sample Caller |",
        "|---|---|---|---:|---|",
    ]
    unique_items = 0
    for iface in sorted(grouped):
        for (member, access), info in sorted(grouped[iface].items()):
            unique_items += 1
            sample = ", ".join(sorted(info["callers"])[:2])
            lines.append(
                f"| `{iface}` | `{member}` | `{access}` | {info['count']} | `{sample}` |"
            )

    md = "\n".join(lines) + "\n"
    if out_path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")

    return {
        "name": name,
        "interfaces": len(grouped),
        "unique_items": unique_items,
        "out_path": out_path,
        "markdown": md,
    }


def build_env_bundle_from_records(
    records: list[dict[str, Any]],
    *,
    source: str = "",
) -> dict[str, Any]:
    """Build a standalone JSON environment snapshot bundle from JSONL records."""
    webidl_accesses: dict[str, set[str]] = defaultdict(set)
    host_values: dict[str, Any] = {}
    absent_lookups: set[str] = set()
    descriptors: dict[str, dict[str, Any]] = {}

    for rec in records:
        p = rec.get("probe")
        ev = rec.get("event", "")
        if p == "env":
            iface = str(rec.get("interface", ""))
            member = str(rec.get("member", ""))
            access = str(rec.get("access", ""))
            if iface and member:
                webidl_accesses[iface].add(f"{member} ({access})")
        elif p == "envval":
            key = f"{rec.get('receiver', '')}.{rec.get('prop', '')}"
            if ev == "get":
                host_values[key] = rec.get("val")
            elif ev == "absent":
                absent_lookups.add(key)
            elif ev == "descriptor":
                descriptors[key] = {
                    "exists": bool(rec.get("exists")),
                    "configurable": bool(rec.get("configurable")),
                    "enumerable": bool(rec.get("enumerable")),
                    "has_get": bool(rec.get("has_get")),
                    "has_set": bool(rec.get("has_set")),
                    "writable": bool(rec.get("writable")),
                }

    return {
        "schema": "lensku-lab.env-bundle.v1",
        "source": source,
        "webidl_accesses": {
            k: sorted(v) for k, v in sorted(webidl_accesses.items())
        },
        "host_values": dict(sorted(host_values.items())),
        "absent_lookups": sorted(absent_lookups),
        "descriptors": dict(sorted(descriptors.items())),
    }


def export_env_bundle(
    name: str,
    *,
    since_mark: str | None = None,
    caller_contains: str | None = None,
    out_path: str | None = None,
) -> dict[str, Any]:
    """Export a standalone JSON environment bundle combining patch 0002 & 0008 telemetry."""
    res = trace_query(
        name, since_mark=since_mark, url_contains=caller_contains, limit=0
    )
    bundle = build_env_bundle_from_records(
        res["records"], source=res["trace_path"]
    )
    bundle["session"] = name
    if out_path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(bundle, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return bundle
