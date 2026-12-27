#!/usr/bin/env python3
"""Lensku Lab (Wave 1) standalone CLI — 100% Python stdlib."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src import payload_decoder as decoder
from src import session as sess
from src import session_diff as sdiff


def _print_json(obj: object) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_launch(args: argparse.Namespace) -> int:
    info = sess.launch_session(
        args.name,
        url=args.url,
        headless=args.headless,
        debug_port=args.debug_port,
        no_sandbox=args.no_sandbox,
        bin_override=args.bin,
        env=args.env,
        env_filter=args.env_filter,
        env_stream=args.env_stream,
        env_values=args.env_values,
        env_values_filter=args.env_values_filter,
        net=not args.no_net,
        net_filter=args.net_filter,
        storage=not args.no_storage,
        storage_filter=args.storage_filter,
        script=args.script,
        crypto=args.crypto,
        crypto_filter=args.crypto_filter,
        ipc=args.ipc,
        ipc_filter=args.ipc_filter,
        readback=args.readback,
        readback_filter=args.readback_filter,
        freeze_time=args.freeze_time,
        prng_seed=args.prng_seed,
        trace_entropy=args.trace_entropy,
        entropy_filter=args.entropy_filter,
        trace_json=args.trace_json,
        json_filter=args.json_filter,
        trace_codec=args.trace_codec,
        codec_filter=args.codec_filter,
        extra=args.extra,
    )
    _print_json(info)
    return 0


def cmd_stop(args: argparse.Namespace) -> int:
    _print_json(sess.stop_session(args.name))
    return 0


def cmd_list(_args: argparse.Namespace) -> int:
    _print_json(sess.list_sessions())
    return 0


def cmd_mark(args: argparse.Namespace) -> int:
    _print_json(
        sess.trace_mark(
            args.name,
            label=args.label,
            reset_env_dedup=not args.no_reset_dedup,
        )
    )
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    if args.file:
        res = sess.query_jsonl(
            Path(args.file),
            probe=args.probe,
            event=args.event,
            keyword=args.keyword,
            url_contains=args.url_contains,
            exclude_url=args.exclude_url,
            limit=args.limit,
            tail=not args.head,
        )
    else:
        res = sess.trace_query(
            args.name,
            since_mark=args.since_mark,
            probe=args.probe,
            event=args.event,
            keyword=args.keyword,
            url_contains=args.url_contains,
            exclude_url=args.exclude_url,
            limit=args.limit,
            tail=not args.head,
        )
    _print_json(res)
    return 0


def cmd_scripts(args: argparse.Namespace) -> int:
    _print_json(
        sess.list_captured_scripts(
            args.name,
            since_mark=args.since_mark,
            kind=args.kind,
            keyword=args.keyword,
            limit=args.limit,
        )
    )
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    _print_json(
        sess.search_captured_scripts(
            args.name,
            query=args.query,
            is_regex=args.regex,
            max_matches=args.limit,
        )
    )
    return 0


def cmd_export_checklist(args: argparse.Namespace) -> int:
    res = sess.export_env_checklist(
        args.name,
        since_mark=args.since_mark,
        caller_contains=args.caller,
        out_path=args.out,
    )
    if args.out:
        _print_json(
            {
                "name": res["name"],
                "interfaces": res["interfaces"],
                "unique_items": res["unique_items"],
                "out_path": res["out_path"],
            }
        )
    else:
        print(res["markdown"], end="")
    return 0


def cmd_export_env_bundle(args: argparse.Namespace) -> int:
    if args.file:
        recs = list(sess.iter_jsonl(Path(args.file)))
        bundle = sess.build_env_bundle_from_records(recs, source=args.file)
        if args.out:
            p = Path(args.out)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(
                json.dumps(bundle, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    else:
        bundle = sess.export_env_bundle(
            args.name,
            since_mark=args.since_mark,
            caller_contains=args.caller,
            out_path=args.out,
        )
    _print_json(bundle)
    return 0


def cmd_decode(args: argparse.Namespace) -> int:
    data = args.data
    if data == "-":
        data = sys.stdin.read()
    elif args.input_file:
        raw_bytes = Path(args.input_file).read_bytes()
        data = raw_bytes.hex()
        args.encoding = "hex"
    _print_json(decoder.decode_payload(data, encoding=args.encoding))
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    if args.files:
        res = sdiff.diff_jsonl_files(args.left, args.right)
    else:
        res = sdiff.diff_sessions(
            args.left,
            args.right,
            left_mark=args.left_mark,
            right_mark=args.right_mark,
            url_contains=args.url_contains,
        )
    if args.json:
        _print_json(res)
    else:
        print(res["markdown"], end="")
    return 0


def cmd_diff_snapshot(args: argparse.Namespace) -> int:
    if args.bundle:
        bundle = json.loads(Path(args.bundle).read_text(encoding="utf-8"))
    else:
        bundle = sess.export_env_bundle(
            args.name, since_mark=args.since_mark, caller_contains=args.caller
        )
    res = sdiff.diff_env_snapshot(bundle, args.snapshot)
    if args.json:
        _print_json(res)
    else:
        print(res["markdown"], end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="lensku-lab",
        description="Lensku Lab (Wave 1) — Browser runtime observability & deterministic replay CLI",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("launch", help="Launch an observed Chromium session")
    sp.add_argument("name", help="Session name")
    sp.add_argument("--url", default="about:blank")
    sp.add_argument("--headless", action="store_true")
    sp.add_argument("--debug-port", type=int, default=None)
    sp.add_argument("--no-sandbox", action="store_true")
    sp.add_argument("--bin", default=None, help="Override LENSKU_LAB_BIN")
    sp.add_argument("--env", action="store_true", help="Enable --lensku-trace-env")
    sp.add_argument("--env-filter", default="")
    sp.add_argument("--env-stream", action="store_true")
    sp.add_argument("--env-values", action="store_true", help="Enable --lensku-trace-env-values")
    sp.add_argument("--env-values-filter", default="")
    sp.add_argument("--no-net", action="store_true", help="Disable --lensku-trace-net")
    sp.add_argument("--net-filter", default="")
    sp.add_argument("--no-storage", action="store_true", help="Disable --lensku-trace-storage")
    sp.add_argument("--storage-filter", default="")
    sp.add_argument("--script", action="store_true", help="Enable --lensku-trace-script")
    sp.add_argument("--crypto", action="store_true", help="Enable --lensku-trace-crypto")
    sp.add_argument("--crypto-filter", default="")
    sp.add_argument("--ipc", action="store_true", help="Enable --lensku-trace-ipc")
    sp.add_argument("--ipc-filter", default="")
    sp.add_argument("--readback", action="store_true", help="Enable --lensku-trace-readback")
    sp.add_argument("--readback-filter", default="")
    sp.add_argument("--freeze-time", default="", help="ms[+step], e.g. 1700000000000+10")
    sp.add_argument("--prng-seed", default="", help="Deterministic PRNG seed string")
    sp.add_argument("--trace-entropy", action="store_true")
    sp.add_argument("--entropy-filter", default="")
    sp.add_argument("--trace-json", action="store_true")
    sp.add_argument("--json-filter", default="")
    sp.add_argument("--trace-codec", action="store_true")
    sp.add_argument("--codec-filter", default="")
    sp.add_argument("--extra", nargs="*", default=[], help="Extra Chromium flags")
    sp.set_defaults(func=cmd_launch)

    sp = sub.add_parser("stop", help="Stop a running session")
    sp.add_argument("name")
    sp.set_defaults(func=cmd_stop)

    sp = sub.add_parser("list", help="List recorded sessions")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("mark", help="Place a bookmark in trace.jsonl and reset env dedup")
    sp.add_argument("name")
    sp.add_argument("--label", default="latest")
    sp.add_argument("--no-reset-dedup", action="store_true")
    sp.set_defaults(func=cmd_mark)

    sp = sub.add_parser("query", help="Query structured JSONL trace records")
    sp.add_argument("name", nargs="?", default=None)
    sp.add_argument("--file", default=None, help="Query a JSONL file directly")
    sp.add_argument("--since-mark", default=None)
    sp.add_argument("--probe", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--keyword", default=None)
    sp.add_argument("--url-contains", default=None)
    sp.add_argument("--exclude-url", default=None)
    sp.add_argument("--limit", type=int, default=40)
    sp.add_argument("--head", action="store_true")
    sp.set_defaults(func=cmd_query)

    sp = sub.add_parser("scripts", help="List captured JS/Wasm artifacts")
    sp.add_argument("name")
    sp.add_argument("--since-mark", default=None)
    sp.add_argument("--kind", default=None)
    sp.add_argument("--keyword", default=None)
    sp.add_argument("--limit", type=int, default=40)
    sp.set_defaults(func=cmd_scripts)

    sp = sub.add_parser("search", help="Search inside captured .js artifacts")
    sp.add_argument("name")
    sp.add_argument("query")
    sp.add_argument("--regex", action="store_true")
    sp.add_argument("--limit", type=int, default=30)
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("export-env-checklist", help="Export Markdown WebIDL API checklist")
    sp.add_argument("name")
    sp.add_argument("--since-mark", default=None)
    sp.add_argument("--caller", default=None)
    sp.add_argument("--out", default=None)
    sp.set_defaults(func=cmd_export_checklist)

    sp = sub.add_parser("export-env-bundle", help="Export standalone JSON environment bundle")
    sp.add_argument("name", nargs="?", default=None)
    sp.add_argument("--file", default=None, help="Build bundle directly from JSONL file")
    sp.add_argument("--since-mark", default=None)
    sp.add_argument("--caller", default=None)
    sp.add_argument("--out", default=None)
    sp.set_defaults(func=cmd_export_env_bundle)

    sp = sub.add_parser("decode", help="Schema-less decode of Protobuf/gRPC/MsgPack/CBOR/JWT/gzip/JSON")
    sp.add_argument("data", nargs="?", default="", help="Payload string (or '-' for stdin)")
    sp.add_argument("--input-file", default=None, help="Read raw bytes from file")
    sp.add_argument("--encoding", choices=["auto", "hex", "base64", "utf8"], default="auto")
    sp.set_defaults(func=cmd_decode)

    sp = sub.add_parser("diff", help="Diff two sessions or two JSONL trace files")
    sp.add_argument("left")
    sp.add_argument("right")
    sp.add_argument("--files", action="store_true", help="Treat left/right as JSONL file paths")
    sp.add_argument("--left-mark", default=None)
    sp.add_argument("--right-mark", default=None)
    sp.add_argument("--url-contains", default=None)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_diff)

    sp = sub.add_parser("diff-snapshot", help="Diff captured env bundle against a local JSON snapshot")
    sp.add_argument("snapshot", help="Path to local JSON baseline snapshot")
    sp.add_argument("--name", default=None, help="Session name")
    sp.add_argument("--bundle", default=None, help="Path to exported env-bundle.json")
    sp.add_argument("--since-mark", default=None)
    sp.add_argument("--caller", default=None)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_diff_snapshot)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except sess.LabError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
