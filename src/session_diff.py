"""Two-session JSONL diff & generic local JSON environment snapshot diff (100% Python stdlib)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from . import session as sess_mod


def _summarize_records(recs: list[dict[str, Any]]) -> dict[str, Any]:
    endpoints: dict[str, dict[str, Any]] = {}
    storage: dict[str, str] = {}
    envs: set[str] = set()
    env_values: dict[str, Any] = {}
    absent_probes: set[str] = set()
    scripts: set[str] = set()
    entropy_seq: list[tuple[str, str]] = []

    for r in recs:
        p = r.get("probe")
        ev = r.get("event", "")
        if p == "net" and ev in ("fetch", "navigator.sendBeacon", "ws.send", "ws.recv"):
            base_u = str(r.get("url", "")).split("?", 1)[0]
            ep = endpoints.setdefault(
                f"{ev}:{base_u}", {"methods": set(), "headers": {}, "body_hashes": set()}
            )
            if r.get("method"):
                ep["methods"].add(str(r["method"]).upper())
            if isinstance(r.get("headers"), dict):
                for hk, hv in r["headers"].items():
                    ep["headers"][hk.lower()] = str(hv)[:160]
            body = r.get("body") or r.get("data")
            if body:
                b = str(body).encode("utf-8", errors="replace")
                ep["body_hashes"].add(
                    hashlib.sha256(b).hexdigest()[:12] + f"({len(b)}B)"
                )
        elif p == "storage" and ev == "setItem":
            storage[f"{r.get('area', '')}:{r.get('key', '')}"] = str(
                r.get("value", "")
            )[:160]
        elif p == "env":
            envs.add(
                f"{r.get('interface', '')}.{r.get('member', '')} ({r.get('access', '')})"
            )
        elif p == "envval":
            key = f"{r.get('receiver', '')}.{r.get('prop', '')}"
            if ev == "absent":
                absent_probes.add(key)
            elif ev == "get":
                env_values[key] = r.get("val")
        elif p in ("script", "wasm") and r.get("hash"):
            scripts.add(f"{p}.{ev}:{r['hash']} ({str(r.get('url', ''))[:60]})")
        elif p == "entropy":
            val = r.get("value")
            if val is None:
                val = r.get("hex") if r.get("hex") is not None else r.get("first")
            entropy_seq.append((ev, str(val)))

    return {
        "endpoints": endpoints,
        "storage": storage,
        "envs": envs,
        "env_values": env_values,
        "absent_probes": absent_probes,
        "scripts": scripts,
        "entropy_seq": entropy_seq,
    }


def diff_records(
    left_label: str,
    left_records: list[dict[str, Any]],
    right_label: str,
    right_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare two lists of JSONL telemetry records."""
    sl = _summarize_records(left_records)
    sr = _summarize_records(right_records)

    ep_left_only = sorted(set(sl["endpoints"]) - set(sr["endpoints"]))
    ep_right_only = sorted(set(sr["endpoints"]) - set(sl["endpoints"]))
    ep_diffs: list[dict[str, Any]] = []
    for u in sorted(set(sl["endpoints"]) & set(sr["endpoints"])):
        el, er = sl["endpoints"][u], sr["endpoints"][u]
        hl_keys, hr_keys = set(el["headers"]), set(er["headers"])
        h_only_l = sorted(hl_keys - hr_keys)
        h_only_r = sorted(hr_keys - hl_keys)
        h_val_diff = [
            {"header": h, "left": el["headers"][h], "right": er["headers"][h]}
            for h in sorted(hl_keys & hr_keys)
            if el["headers"][h] != er["headers"][h]
        ]
        body_diff = el["body_hashes"] != er["body_hashes"]
        if h_only_l or h_only_r or h_val_diff or body_diff:
            ep_diffs.append(
                {
                    "endpoint": u,
                    "headers_left_only": h_only_l,
                    "headers_right_only": h_only_r,
                    "header_value_diffs": h_val_diff[:10],
                    "left_bodies": sorted(el["body_hashes"])[:4],
                    "right_bodies": sorted(er["body_hashes"])[:4],
                }
            )

    storage_diffs = [
        {"key": k, "left": sl["storage"].get(k), "right": sr["storage"].get(k)}
        for k in sorted(set(sl["storage"]) | set(sr["storage"]))
        if sl["storage"].get(k) != sr["storage"].get(k)
    ]

    env_val_diffs = [
        {"key": k, "left": sl["env_values"].get(k), "right": sr["env_values"].get(k)}
        for k in sorted(set(sl["env_values"]) & set(sr["env_values"]))
        if sl["env_values"][k] != sr["env_values"][k]
    ]

    env_left_only = sorted(sl["envs"] - sr["envs"])
    env_right_only = sorted(sr["envs"] - sl["envs"])
    scr_left_only = sorted(sl["scripts"] - sr["scripts"])
    scr_right_only = sorted(sr["scripts"] - sl["scripts"])
    entropy_identical = sl["entropy_seq"] == sr["entropy_seq"]

    lines = [
        f"# Session Diff Report (`{left_label}` vs `{right_label}`)",
        "",
        f"- Endpoints: left-only **{len(ep_left_only)}**, right-only **{len(ep_right_only)}**, header/body diffs **{len(ep_diffs)}**",
        f"- Storage diffs: **{len(storage_diffs)}**",
        f"- WebIDL access diffs: left-only **{len(env_left_only)}**, right-only **{len(env_right_only)}**",
        f"- Host property value diffs: **{len(env_val_diffs)}**",
        f"- Script/Wasm diffs: left-only **{len(scr_left_only)}**, right-only **{len(scr_right_only)}**",
        f"- Entropy sequence identical: **{entropy_identical}** ({len(sl['entropy_seq'])} vs {len(sr['entropy_seq'])} events)",
        "",
    ]
    if ep_diffs:
        lines += ["## Endpoint Header / Body Differences", ""]
        for d in ep_diffs[:20]:
            lines.append(f"- `{d['endpoint']}`")
            if d["headers_left_only"]:
                lines.append(f"  - Left-only headers: `{', '.join(d['headers_left_only'])}`")
            if d["headers_right_only"]:
                lines.append(f"  - Right-only headers: `{', '.join(d['headers_right_only'])}`")
            for hv in d["header_value_diffs"][:5]:
                lines.append(f"  - Header `{hv['header']}`: `{hv['left']}` vs `{hv['right']}`")
            if d["left_bodies"] != d["right_bodies"]:
                lines.append(f"  - Body SHA256: `{d['left_bodies']}` vs `{d['right_bodies']}`")

    if env_val_diffs:
        lines += ["", "## Host Property Value Differences", ""]
        for d in env_val_diffs[:30]:
            lines.append(f"- `{d['key']}`: `{d['left']}` vs `{d['right']}`")

    return {
        "left": left_label,
        "right": right_label,
        "endpoints_left_only": ep_left_only,
        "endpoints_right_only": ep_right_only,
        "endpoint_diffs": ep_diffs,
        "storage_diffs": storage_diffs,
        "env_left_only": env_left_only[:100],
        "env_right_only": env_right_only[:100],
        "env_value_diffs": env_val_diffs[:100],
        "scripts_left_only": scr_left_only[:50],
        "scripts_right_only": scr_right_only[:50],
        "entropy_identical": entropy_identical,
        "left_entropy_count": len(sl["entropy_seq"]),
        "right_entropy_count": len(sr["entropy_seq"]),
        "markdown": "\n".join(lines) + "\n",
    }


def diff_jsonl_files(left_path: str | Path, right_path: str | Path) -> dict[str, Any]:
    """Compare two JSONL trace files directly."""
    lp = Path(left_path)
    rp = Path(right_path)
    lrecs = list(sess_mod.iter_jsonl(lp))
    rrecs = list(sess_mod.iter_jsonl(rp))
    return diff_records(lp.name, lrecs, rp.name, rrecs)


def diff_sessions(
    left_name: str,
    right_name: str,
    *,
    left_mark: str | None = None,
    right_mark: str | None = None,
    url_contains: str | None = None,
) -> dict[str, Any]:
    """Compare two managed Lensku Lab sessions."""
    ql = sess_mod.trace_query(
        left_name, since_mark=left_mark, url_contains=url_contains, limit=0
    )
    qr = sess_mod.trace_query(
        right_name, since_mark=right_mark, url_contains=url_contains, limit=0
    )
    return diff_records(left_name, ql["records"], right_name, qr["records"])


def diff_env_snapshot(
    bundle: dict[str, Any],
    snapshot_path: str | Path,
) -> dict[str, Any]:
    """Compare a captured Lensku Lab env-bundle against a generic local JSON snapshot.

    The local JSON snapshot may be either:
      - Flat key-value map: ``{"Navigator.userAgent": "...", "Screen.width": 1920}``
      - Nested interface map: ``{"Navigator": {"userAgent": "..."}, "Screen": {"width": 1920}}``
    """
    sp = Path(snapshot_path)
    raw = json.loads(sp.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Snapshot JSON must be an object: {sp}")

    expected: dict[str, Any] = {}
    for k, v in raw.items():
        if isinstance(v, dict) and "." not in k:
            for member, mval in v.items():
                expected[f"{k}.{member}"] = mval
        else:
            expected[k] = v

    observed_vals: dict[str, Any] = bundle.get("host_values") or {}
    absent: list[str] = list(bundle.get("absent_lookups") or [])

    matched = 0
    mismatches: list[dict[str, Any]] = []
    missing_in_snapshot: list[dict[str, Any]] = []
    unexpected_in_snapshot: list[str] = []

    for full_key, obs_val in sorted(observed_vals.items()):
        if full_key not in expected:
            missing_in_snapshot.append({"key": full_key, "observed": obs_val})
        elif expected[full_key] != obs_val:
            mismatches.append(
                {"key": full_key, "observed": obs_val, "snapshot": expected[full_key]}
            )
        else:
            matched += 1

    for ab_key in sorted(absent):
        if ab_key in expected:
            unexpected_in_snapshot.append(ab_key)

    lines = [
        f"# Environment Snapshot Diff (`{sp.name}`)",
        "",
        f"- Matched: **{matched}** | Value mismatches: **{len(mismatches)}** | Missing in snapshot: **{len(missing_in_snapshot)}** | Absent in browser but present in snapshot: **{len(unexpected_in_snapshot)}**",
        "",
    ]
    if mismatches:
        lines += ["## Value Mismatches", "", "| Property | Observed | Snapshot |", "|---|---|---|"]
        for m in mismatches[:50]:
            lines.append(f"| `{m['key']}` | `{m['observed']}` | `{m['snapshot']}` |")
    if missing_in_snapshot:
        lines += ["", "## Observed Properties Missing from Snapshot", ""]
        for m in missing_in_snapshot[:50]:
            lines.append(f"- `{m['key']}` = `{m['observed']}`")
    if unexpected_in_snapshot:
        lines += ["", "## Absent in Browser (exists=false) but Defined in Snapshot", ""]
        for k in unexpected_in_snapshot[:50]:
            lines.append(f"- `{k}`")

    return {
        "snapshot_path": str(sp),
        "matched": matched,
        "mismatches": mismatches,
        "missing_in_snapshot": missing_in_snapshot,
        "unexpected_in_snapshot": unexpected_in_snapshot,
        "markdown": "\n".join(lines) + "\n",
    }
