#!/usr/bin/env python3
"""Automated unit & CLI tests for Lensku Lab Wave 1 Python toolchain (100% stdlib)."""
from __future__ import annotations

import base64
import gzip
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src import payload_decoder as dec  # noqa: E402
from src import session as sess  # noqa: E402
from src import session_diff as sdiff  # noqa: E402


def test_payload_decoder() -> None:
    # 1. Raw Protobuf (field 1 = varint 42, field 2 = string "lensku")
    pb_raw = bytes([0x08, 42, 0x12, 6]) + b"lensku"
    r_pb = dec.decode_payload(pb_raw.hex(), encoding="hex")
    assert "protobuf" in r_pb["detected_formats"], r_pb
    assert r_pb["decoded"]["protobuf"][0]["uint"] == 42
    assert r_pb["decoded"]["protobuf"][1]["utf8"] == "lensku"

    # 2. gRPC 5-byte framed Protobuf (uncompressed)
    grpc_raw = struct.pack("!BI", 0, len(pb_raw)) + pb_raw
    r_grpc = dec.decode_payload(base64.b64encode(grpc_raw).decode("ascii"), encoding="base64")
    assert "grpc_protobuf" in r_grpc["detected_formats"], r_grpc
    assert r_grpc["decoded"]["grpc_protobuf"]["fields"][1]["utf8"] == "lensku"

    # 3. gzip-wrapped JSON
    gz_json = gzip.compress(b'{"project":"lensku-lab","wave":1}')
    r_gz = dec.decode_payload(gz_json.hex(), encoding="hex")
    assert "json" in r_gz["detected_formats"], r_gz
    assert r_gz["decoded"]["json"]["project"] == "lensku-lab"

    # 4. JWT
    h = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode().rstrip("=")
    p = base64.urlsafe_b64encode(b'{"sub":"lensku-demo","wave":1}').decode().rstrip("=")
    s = base64.urlsafe_b64encode(b"sigbytes").decode().rstrip("=")
    r_jwt = dec.decode_payload(f"{h}.{p}.{s}")
    assert "jwt" in r_jwt["detected_formats"], r_jwt
    assert r_jwt["decoded"]["jwt"]["payload"]["sub"] == "lensku-demo"

    # 5. MessagePack fixmap {"a": 1, "b": true}
    mp_raw = bytes([0x82, 0xA1, ord("a"), 0x01, 0xA1, ord("b"), 0xC3])
    r_mp = dec.decode_payload(mp_raw.hex(), encoding="hex")
    assert "msgpack" in r_mp["detected_formats"], r_mp
    assert r_mp["decoded"]["msgpack"] == {"a": 1, "b": True}

    # 6. CBOR map {"k": 7}
    cbor_raw = bytes([0xA1, 0x61, ord("k"), 0x07])
    r_cb = dec.decode_payload(cbor_raw.hex(), encoding="hex")
    assert "cbor" in r_cb["detected_formats"], r_cb
    assert r_cb["decoded"]["cbor"] == {"k": 7}


def test_session_diff_and_snapshot() -> None:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        f1 = p / "a.jsonl"
        f2 = p / "b.jsonl"
        recs_a = [
            {"probe": "net", "event": "fetch", "method": "POST", "url": "http://127.0.0.1/api", "headers": {"x-v": "1"}, "body": "abc"},
            {"probe": "env", "interface": "Navigator", "member": "userAgent", "access": "get", "caller": "http://127.0.0.1/app.js", "line": 1},
            {"probe": "envval", "event": "get", "receiver": "Navigator", "prop": "userAgent", "val": "TestUA/1"},
            {"probe": "envval", "event": "absent", "receiver": "Window", "prop": "_missing_flag", "exists": False},
            {"probe": "entropy", "event": "Date.now", "value": 1700000000000},
        ]
        recs_b = [
            {"probe": "net", "event": "fetch", "method": "POST", "url": "http://127.0.0.1/api", "headers": {"x-v": "2"}, "body": "xyz"},
            {"probe": "env", "interface": "Navigator", "member": "userAgent", "access": "get", "caller": "http://127.0.0.1/app.js", "line": 1},
            {"probe": "envval", "event": "get", "receiver": "Navigator", "prop": "userAgent", "val": "TestUA/1"},
            {"probe": "entropy", "event": "Date.now", "value": 1700000000000},
        ]
        f1.write_text("\n".join(json.dumps(r) for r in recs_a) + "\n", encoding="utf-8")
        f2.write_text("\n".join(json.dumps(r) for r in recs_b) + "\n", encoding="utf-8")

        d = sdiff.diff_jsonl_files(f1, f2)
        assert len(d["endpoint_diffs"]) == 1
        assert d["entropy_identical"] is True

        bundle = sess.build_env_bundle_from_records(recs_a, source=str(f1))
        assert bundle["host_values"]["Navigator.userAgent"] == "TestUA/1"
        assert "Window._missing_flag" in bundle["absent_lookups"]

        snap = p / "baseline.json"
        snap.write_text(json.dumps({"Navigator": {"userAgent": "OtherUA/2"}, "Window._missing_flag": True}), encoding="utf-8")
        sd = sdiff.diff_env_snapshot(bundle, snap)
        assert len(sd["mismatches"]) == 1
        assert sd["unexpected_in_snapshot"] == ["Window._missing_flag"]

        # Test CLI subprocess invocations
        out = subprocess.check_output(
            [sys.executable, str(REPO_ROOT / "lensku_lab.py"), "diff", "--files", "--json", str(f1), str(f2)],
            text=True,
        )
        assert json.loads(out)["entropy_identical"] is True

        out2 = subprocess.check_output(
            [sys.executable, str(REPO_ROOT / "lensku_lab.py"), "export-env-bundle", "--file", str(f1)],
            text=True,
        )
        assert json.loads(out2)["schema"] == "lensku-lab.env-bundle.v1"

        out3 = subprocess.check_output(
            [sys.executable, str(REPO_ROOT / "lensku_lab.py"), "decode", "--encoding", "hex", "082a12066c656e736b75"],
            text=True,
        )
        assert json.loads(out3)["decoded"]["protobuf"][1]["utf8"] == "lensku"


def main() -> int:
    test_payload_decoder()
    test_session_diff_and_snapshot()
    print(">>> PASS: payload_decoder, session_diff, env-bundle, and lensku_lab.py CLI tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
