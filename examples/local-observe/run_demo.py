#!/usr/bin/env python3
"""Lensku Lab Wave 1 — 3-Minute Zero-External-Network Local Verification Demo.

100% Python stdlib (zero third-party dependencies, zero external network calls).
Runs a local HTTP + RFC 6455 WebSocket server on 127.0.0.1, launches the compiled
Lensku Lab Chromium binary TWICE with identical --lensku-freeze-time and
--lensku-prng-seed flags, and verifies:
  1. All 8 Wave 1 pure-BSD patches emit expected structured JSONL events.
  2. Dynamic script (compile/eval/function) and Wasm artifacts are dumped to disk.
  3. Run 1 and Run 2 produce 100% identical deterministic clock & PRNG outputs.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from src import session as sess_mod  # noqa: E402
from src import session_diff as sdiff  # noqa: E402

PROBE_HTML = Path(__file__).resolve().parent / "probe.html"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class LocalWebSocketEchoServer:
    """Minimal stdlib RFC 6455 WebSocket text echo server on 127.0.0.1."""

    def __init__(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(8)
        self.sock.settimeout(0.5)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        try:
            self.sock.close()
        except OSError:
            pass
        self._thread.join(timeout=2)

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        try:
            conn.settimeout(3.0)
            req = b""
            while b"\r\n\r\n" not in req and len(req) < 8192:
                chunk = conn.recv(1024)
                if not chunk:
                    return
                req += chunk
            key = ""
            for line in req.decode("latin1").split("\r\n"):
                if line.lower().startswith("sec-websocket-key:"):
                    key = line.split(":", 1)[1].strip()
                    break
            if not key:
                return
            accept = base64.b64encode(
                hashlib.sha1((key + WS_GUID).encode("ascii")).digest()
            ).decode("ascii")
            resp = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            )
            conn.sendall(resp.encode("ascii"))

            # Read one masked client text frame
            hdr = conn.recv(2)
            if len(hdr) < 2:
                return
            opcode = hdr[0] & 0x0F
            masked = bool(hdr[1] & 0x80)
            plen = hdr[1] & 0x7F
            if plen == 126:
                plen = struct.unpack("!H", conn.recv(2))[0]
            elif plen == 127:
                plen = struct.unpack("!Q", conn.recv(8))[0]
            mask = conn.recv(4) if masked else b"\x00\x00\x00\x00"
            payload = bytearray()
            while len(payload) < plen:
                chunk = conn.recv(plen - len(payload))
                if not chunk:
                    break
                payload.extend(chunk)
            if masked:
                for i in range(len(payload)):
                    payload[i] ^= mask[i % 4]
            if opcode == 1:
                reply = b"echo:" + bytes(payload)
                frame = bytearray([0x81])
                if len(reply) < 126:
                    frame.append(len(reply))
                else:
                    frame.append(126)
                    frame.extend(struct.pack("!H", len(reply)))
                frame.extend(reply)
                conn.sendall(bytes(frame))
            time.sleep(0.1)
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass


class LocalProbeHTTPServer:
    """Minimal stdlib HTTP server serving probe.html and collecting results."""

    def __init__(self) -> None:
        self.results: list[dict[str, Any]] = []
        self.done_event = threading.Event()
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt: str, *_args: Any) -> None:
                pass

            def do_GET(self) -> None:
                if self.path.startswith("/probe.html"):
                    data = PROBE_HTML.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length) if length > 0 else b""
                if self.path.startswith("/api/done"):
                    try:
                        parent.results.append(json.loads(body.decode("utf-8")))
                    except Exception:
                        parent.results.append({"raw": body.decode("utf-8", errors="replace")})
                    parent.done_event.set()
                resp = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def run_once(
    bin_path: Path,
    url: str,
    workdir: Path,
    http_srv: LocalProbeHTTPServer,
    run_id: str,
) -> tuple[dict[str, Any], Path, Path]:
    udd = workdir / f"udd-{run_id}"
    trace_path = workdir / f"trace-{run_id}.jsonl"
    ctrl_path = workdir / f"ctrl-{run_id}.ctrl"
    script_dir = workdir / f"scripts-{run_id}"
    udd.mkdir(parents=True, exist_ok=True)
    script_dir.mkdir(parents=True, exist_ok=True)
    trace_path.touch()
    ctrl_path.write_text("0\n", encoding="utf-8")

    trace_flags, _ = sess_mod.build_trace_flags(
        trace_path=trace_path,
        ctrl_path=ctrl_path,
        script_dir=script_dir,
        env=True,
        env_values=True,
        net=True,
        storage=True,
        script=True,
        crypto=True,
        ipc=True,
        readback=True,
        freeze_time="1700000000000+10",
        prng_seed="lensku-wave1-seed",
        trace_entropy=True,
        trace_json=True,
        trace_codec=True,
    )

    cmd = [
        str(bin_path),
        "--headless=new",
        "--no-sandbox",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-gpu",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-field-trial-config",
        f"--user-data-dir={udd}",
        *trace_flags,
        url,
    ]

    http_srv.done_event.clear()
    before_count = len(http_srv.results)
    log_path = workdir / f"chrome-{run_id}.log"
    with log_path.open("wb") as lf:
        proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT)
    try:
        if not http_srv.done_event.wait(timeout=20.0):
            raise RuntimeError(
                f"Run {run_id} timed out waiting for probe completion.\n"
                f"Chrome log:\n{log_path.read_text(encoding='utf-8', errors='replace')[-1500:]}"
            )
        # Allow final beacon & JSONL flushes to settle
        time.sleep(0.5)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)

    if len(http_srv.results) <= before_count:
        raise RuntimeError(f"Run {run_id} did not post probe summary.")
    return http_srv.results[-1], trace_path, script_dir


def main() -> int:
    bin_path = sess_mod.lab_chrome_bin()
    print(f">>> Lensku Lab binary: {bin_path}")

    ws_srv = LocalWebSocketEchoServer()
    http_srv = LocalProbeHTTPServer()
    ws_srv.start()
    http_srv.start()
    url = f"http://127.0.0.1:{http_srv.port}/probe.html?ws_port={ws_srv.port}"

    try:
        with tempfile.TemporaryDirectory(prefix="lensku-lab-demo-") as td:
            wd = Path(td)
            res1, trace1, sdir1 = run_once(bin_path, url, wd, http_srv, "run1")
            res2, trace2, sdir2 = run_once(bin_path, url, wd, http_srv, "run2")

            recs1 = list(sess_mod.iter_jsonl(trace1))
            recs2 = list(sess_mod.iter_jsonl(trace2))
            events1 = {(r.get("probe"), r.get("event")) for r in recs1}

            checks: list[tuple[str, bool, str]] = [
                ("0002 WebIDL env access", any(r.get("probe") == "env" and r.get("interface") == "Navigator" for r in recs1), "Navigator.* recorded"),
                ("0003 net.fetch", ("net", "fetch") in events1, "POST /api/echo captured"),
                ("0003 net.ws.send", ("net", "ws.send") in events1, "WebSocket outbound text captured"),
                ("0003 net.ws.recv", ("net", "ws.recv") in events1, "WebSocket inbound echo captured"),
                ("0003 storage.setItem", ("storage", "setItem") in events1, "localStorage.setItem captured"),
                ("0003 storage.getItem", ("storage", "getItem") in events1, "localStorage.getItem captured"),
                ("0004 script.compile", ("script", "compile") in events1, "Classic script dumped"),
                ("0004 script.eval", ("script", "eval") in events1, "eval() artifact dumped"),
                ("0004 script.function", ("script", "function") in events1, "new Function() artifact dumped"),
                ("0004 wasm.compile", ("wasm", "compile") in events1 and any(sdir1.glob("*.wasm")), "Wasm wire bytes dumped"),
                ("0005 crypto.digest", ("crypto", "digest") in events1, "SubtleCrypto.digest(SHA-256) captured"),
                ("0005 ipc.window.postMessage", ("ipc", "window.postMessage") in events1, "window.postMessage captured"),
                ("0005 readback.canvas.toDataURL", ("readback", "canvas.toDataURL") in events1, "canvas.toDataURL captured"),
                ("0005 readback.canvas.getImageData", ("readback", "canvas.getImageData") in events1, "canvas.getImageData captured"),
                ("0006 entropy.Date.now", ("entropy", "Date.now") in events1, "Date.now traced & frozen"),
                ("0006 entropy.performance.now", ("entropy", "performance.now") in events1, "performance.now traced & frozen"),
                ("0006 entropy.Math.random.refill", ("entropy", "Math.random.refill") in events1, "Math.random seeded & traced"),
                ("0006 entropy.crypto.getRandomValues", ("entropy", "crypto.getRandomValues") in events1, "getRandomValues seeded & traced"),
                ("0006 entropy.crypto.randomUUID", ("entropy", "crypto.randomUUID") in events1, "randomUUID seeded & traced"),
                ("0007 json.JSON.stringify", ("json", "JSON.stringify") in events1, "JSON.stringify captured"),
                ("0007 json.JSON.parse", ("json", "JSON.parse") in events1, "JSON.parse captured"),
                ("0007 codec.btoa & atob", ("codec", "btoa") in events1 and ("codec", "atob") in events1, "btoa/atob captured"),
                ("0007 codec.TextEncoder & TextDecoder", ("codec", "TextEncoder.encode") in events1 and ("codec", "TextDecoder.decode") in events1, "TextEncoder/TextDecoder captured"),
                ("0007 net.navigator.sendBeacon", ("net", "navigator.sendBeacon") in events1, "navigator.sendBeacon captured"),
                ("0008 envval.get (native value)", any(r.get("probe") == "envval" and r.get("event") == "get" and r.get("receiver") == "Window" and r.get("prop") in ("navigator", "screen") for r in recs1), "Window host accessor value captured"),
                ("0008 envval.absent", any(r.get("probe") == "envval" and r.get("event") == "absent" and r.get("prop") == "_lensku_absent_probe" for r in recs1), "Absent lookup exists=false captured"),
                ("0008 envval.descriptor", any(r.get("probe") == "envval" and r.get("event") == "descriptor" and r.get("prop") == "userAgent" for r in recs1), "getOwnPropertyDescriptor captured"),
                ("Deterministic Date.now replay", res1.get("dateNow") == res2.get("dateNow") == [1700000000000, 1700000000010], f"{res1.get('dateNow')} == {res2.get('dateNow')}"),
                ("Deterministic perfNow & rAF replay", res1.get("perfNow") == res2.get("perfNow") and res1.get("rafTs") == res2.get("rafTs"), f"perf={res1.get('perfNow')}, rAF={res1.get('rafTs')}"),
                ("Deterministic PRNG/UUID replay", res1.get("mathRandom") == res2.get("mathRandom") and res1.get("randHex") == res2.get("randHex") and res1.get("uuid") == res2.get("uuid"), f"uuid={res1.get('uuid')}, randHex={res1.get('randHex')}"),
                ("WebSocket echo round-trip", res1.get("wsEcho") == "echo:lensku-ws-ping", str(res1.get("wsEcho"))),
                ("Env bundle export non-empty", len(sess_mod.build_env_bundle_from_records(recs1)["host_values"]) > 0, "schema lensku-lab.env-bundle.v1"),
                ("Session diff two-run check", sdiff.diff_jsonl_files(trace1, trace2)["entropy_identical"], f"run1={len(recs1)} recs, run2={len(recs2)} recs"),
            ]

            passed = 0
            print("\n=== Lensku Lab Wave 1 Local Verification Results ===")
            for title, ok, detail in checks:
                mark = "PASS" if ok else "FAIL"
                if ok:
                    passed += 1
                print(f"  [{mark}] {title:40s} | {detail}")

            print(f"\n>>> Summary: {passed}/{len(checks)} checks passed (run1={len(recs1)} JSONL events, run2={len(recs2)} JSONL events).")
            if passed != len(checks):
                print("DEBUG events1:", sorted(events1))
                print("DEBUG res1:", json.dumps(res1, indent=2))
                print("DEBUG res2:", json.dumps(res2, indent=2))
                return 1
            return 0
    finally:
        http_srv.stop()
        ws_srv.stop()


if __name__ == "__main__":
    raise SystemExit(main())
