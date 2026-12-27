"""Schema-less payload decoder for Lensku Lab (100% Python stdlib).

Supports recursive inspection of:
  - Compression wrappers: gzip, zlib
  - Text formats: JWT, JSON, application/x-www-form-urlencoded
  - Binary wire formats: gRPC 5-byte framed Protobuf, raw Protobuf, MessagePack, CBOR
  - Input encodings: auto, hex, base64/base64url, utf8
"""
from __future__ import annotations

import base64
import json
import math
import re
import struct
import urllib.parse
import zlib
from typing import Any


def _decode_varint(buf: bytes, pos: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while pos < len(buf):
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7
        if shift > 63:
            raise ValueError("varint overflow")
    raise ValueError("truncated varint")


def _try_decode_protobuf(buf: bytes, depth: int = 0) -> list[dict[str, Any]] | None:
    if not buf or depth > 6:
        return None
    pos = 0
    fields: list[dict[str, Any]] = []
    n = len(buf)
    while pos < n:
        try:
            tag, pos = _decode_varint(buf, pos)
        except ValueError:
            return None
        field_num = tag >> 3
        wire_type = tag & 0x07
        if field_num == 0 or field_num > 536870911:
            return None
        if wire_type == 0:
            try:
                v, pos = _decode_varint(buf, pos)
            except ValueError:
                return None
            zigzag = (v >> 1) ^ -(v & 1)
            entry: dict[str, Any] = {"field": field_num, "wire": "varint", "uint": v}
            if zigzag != v:
                entry["sint"] = zigzag
            fields.append(entry)
        elif wire_type == 1:
            if pos + 8 > n:
                return None
            chunk = buf[pos : pos + 8]
            pos += 8
            u64 = struct.unpack("<Q", chunk)[0]
            f64 = struct.unpack("<d", chunk)[0]
            fields.append(
                {
                    "field": field_num,
                    "wire": "fixed64",
                    "uint64": u64,
                    "double": f64 if math.isfinite(f64) else None,
                }
            )
        elif wire_type == 2:
            try:
                ln, pos = _decode_varint(buf, pos)
            except ValueError:
                return None
            if pos + ln > n:
                return None
            sub = buf[pos : pos + ln]
            pos += ln
            item: dict[str, Any] = {"field": field_num, "wire": "bytes", "len": ln}
            is_text = False
            if ln > 0:
                try:
                    txt = sub.decode("utf-8")
                    printable = sum(1 for c in txt if c.isprintable() or c in "\r\n\t")
                    if printable / len(txt) >= 0.92:
                        item["utf8"] = txt[:512]
                        is_text = True
                except UnicodeDecodeError:
                    pass
            if not is_text and ln >= 2:
                nested = _try_decode_protobuf(sub, depth + 1)
                if nested:
                    item["nested"] = nested
                else:
                    item["hex"] = sub[:128].hex()
            elif not is_text:
                item["hex"] = sub.hex()
            fields.append(item)
        elif wire_type == 5:
            if pos + 4 > n:
                return None
            chunk = buf[pos : pos + 4]
            pos += 4
            u32 = struct.unpack("<I", chunk)[0]
            f32 = struct.unpack("<f", chunk)[0]
            fields.append(
                {
                    "field": field_num,
                    "wire": "fixed32",
                    "uint32": u32,
                    "float": f32 if math.isfinite(f32) else None,
                }
            )
        else:
            return None
        if len(fields) > 500:
            break
    return fields if fields else None


def _decode_msgpack_at(buf: bytes, pos: int, depth: int = 0) -> tuple[Any, int]:
    if pos >= len(buf) or depth > 16:
        raise ValueError("eof/depth")
    b = buf[pos]
    pos += 1
    if b <= 0x7F:
        return b, pos
    if b >= 0xE0:
        return b - 256, pos
    if 0x80 <= b <= 0x8F:
        cnt = b & 0x0F
        out: dict[str, Any] = {}
        for _ in range(cnt):
            k, pos = _decode_msgpack_at(buf, pos, depth + 1)
            v, pos = _decode_msgpack_at(buf, pos, depth + 1)
            out[str(k)] = v
        return out, pos
    if 0x90 <= b <= 0x9F:
        cnt = b & 0x0F
        arr = []
        for _ in range(cnt):
            v, pos = _decode_msgpack_at(buf, pos, depth + 1)
            arr.append(v)
        return arr, pos
    if 0xA0 <= b <= 0xBF:
        ln = b & 0x1F
        if pos + ln > len(buf):
            raise ValueError("short fixstr")
        return buf[pos : pos + ln].decode("utf-8", errors="replace"), pos + ln
    if b == 0xC0:
        return None, pos
    if b == 0xC2:
        return False, pos
    if b == 0xC3:
        return True, pos
    if b in (0xC4, 0xC5, 0xC6):
        sz_fmt = {0xC4: "!B", 0xC5: "!H", 0xC6: "!I"}[b]
        sz_len = struct.calcsize(sz_fmt)
        ln = struct.unpack_from(sz_fmt, buf, pos)[0]
        pos += sz_len
        if pos + ln > len(buf):
            raise ValueError("short bin")
        return {"_bin_hex": buf[pos : pos + ln][:128].hex(), "_len": ln}, pos + ln
    if b == 0xCA:
        return struct.unpack_from("!f", buf, pos)[0], pos + 4
    if b == 0xCB:
        return struct.unpack_from("!d", buf, pos)[0], pos + 8
    if b in (0xCC, 0xCD, 0xCE, 0xCF, 0xD0, 0xD1, 0xD2, 0xD3):
        fmt = {
            0xCC: "!B",
            0xCD: "!H",
            0xCE: "!I",
            0xCF: "!Q",
            0xD0: "!b",
            0xD1: "!h",
            0xD2: "!i",
            0xD3: "!q",
        }[b]
        return struct.unpack_from(fmt, buf, pos)[0], pos + struct.calcsize(fmt)
    if b in (0xD9, 0xDA, 0xDB):
        fmt = {0xD9: "!B", 0xDA: "!H", 0xDB: "!I"}[b]
        ln = struct.unpack_from(fmt, buf, pos)[0]
        pos += struct.calcsize(fmt)
        if pos + ln > len(buf):
            raise ValueError("short str")
        return buf[pos : pos + ln].decode("utf-8", errors="replace"), pos + ln
    if b in (0xDC, 0xDD):
        fmt = "!H" if b == 0xDC else "!I"
        cnt = struct.unpack_from(fmt, buf, pos)[0]
        pos += struct.calcsize(fmt)
        if cnt > 2000:
            raise ValueError("array too big")
        arr = []
        for _ in range(cnt):
            v, pos = _decode_msgpack_at(buf, pos, depth + 1)
            arr.append(v)
        return arr, pos
    if b in (0xDE, 0xDF):
        fmt = "!H" if b == 0xDE else "!I"
        cnt = struct.unpack_from(fmt, buf, pos)[0]
        pos += struct.calcsize(fmt)
        if cnt > 2000:
            raise ValueError("map too big")
        out = {}
        for _ in range(cnt):
            k, pos = _decode_msgpack_at(buf, pos, depth + 1)
            v, pos = _decode_msgpack_at(buf, pos, depth + 1)
            out[str(k)] = v
        return out, pos
    raise ValueError(f"unsupported msgpack tag 0x{b:02x}")


def _try_decode_msgpack(buf: bytes) -> Any | None:
    if len(buf) < 2:
        return None
    try:
        val, end = _decode_msgpack_at(buf, 0)
        if end == len(buf) and isinstance(val, (dict, list)):
            return val
    except Exception:
        pass
    return None


def _decode_cbor_at(buf: bytes, pos: int, depth: int = 0) -> tuple[Any, int]:
    if pos >= len(buf) or depth > 16:
        raise ValueError("eof/depth")
    ib = buf[pos]
    pos += 1
    major = ib >> 5
    ai = ib & 0x1F
    if ai < 24:
        val = ai
    elif ai == 24:
        val = buf[pos]
        pos += 1
    elif ai == 25:
        val = struct.unpack_from("!H", buf, pos)[0]
        pos += 2
    elif ai == 26:
        val = struct.unpack_from("!I", buf, pos)[0]
        pos += 4
    elif ai == 27:
        val = struct.unpack_from("!Q", buf, pos)[0]
        pos += 8
    else:
        raise ValueError("indefinite/reserved ai")
    if major == 0:
        return val, pos
    if major == 1:
        return -1 - val, pos
    if major == 2:
        if pos + val > len(buf):
            raise ValueError("short bstr")
        return {"_bstr_hex": buf[pos : pos + val][:128].hex(), "_len": val}, pos + val
    if major == 3:
        if pos + val > len(buf):
            raise ValueError("short tstr")
        return buf[pos : pos + val].decode("utf-8", errors="replace"), pos + val
    if major == 4:
        if val > 2000:
            raise ValueError("cbor arr too big")
        arr = []
        for _ in range(val):
            v, pos = _decode_cbor_at(buf, pos, depth + 1)
            arr.append(v)
        return arr, pos
    if major == 5:
        if val > 2000:
            raise ValueError("cbor map too big")
        out: dict[str, Any] = {}
        for _ in range(val):
            k, pos = _decode_cbor_at(buf, pos, depth + 1)
            v, pos = _decode_cbor_at(buf, pos, depth + 1)
            out[str(k)] = v
        return out, pos
    if major == 6:
        inner, pos = _decode_cbor_at(buf, pos, depth + 1)
        return {"_cbor_tag": val, "value": inner}, pos
    if major == 7:
        if ai == 20:
            return False, pos
        if ai == 21:
            return True, pos
        if ai in (22, 23):
            return None, pos
        if ai == 25:
            return struct.unpack("!e", struct.pack("!H", val))[0], pos
        if ai == 26:
            return struct.unpack("!f", struct.pack("!I", val))[0], pos
        if ai == 27:
            return struct.unpack("!d", struct.pack("!Q", val))[0], pos
    raise ValueError("unsupported cbor")


def _try_decode_cbor(buf: bytes) -> Any | None:
    if len(buf) < 2:
        return None
    try:
        val, end = _decode_cbor_at(buf, 0)
        if end == len(buf) and isinstance(val, (dict, list)):
            return val
    except Exception:
        pass
    return None


def _try_decode_jwt(text: str) -> dict[str, Any] | None:
    s = text.strip()
    if s.lower().startswith("bearer "):
        s = s[7:].strip()
    parts = s.split(".")
    if len(parts) != 3 or not all(re.fullmatch(r"[A-Za-z0-9_-]+", p) for p in parts):
        return None
    try:
        def b64u(p: str) -> bytes:
            return base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))

        hdr = json.loads(b64u(parts[0]).decode("utf-8"))
        pay = json.loads(b64u(parts[1]).decode("utf-8"))
        sig = b64u(parts[2])
        if isinstance(hdr, dict) and isinstance(pay, dict):
            return {
                "header": hdr,
                "payload": pay,
                "signature_bytes": len(sig),
                "signature_hex": sig.hex(),
            }
    except Exception:
        pass
    return None


def _to_raw_bytes(data: str, encoding: str) -> tuple[bytes, str]:
    s = data.strip()
    if encoding == "hex":
        cleaned = re.sub(r"[\s:,-]", "", s)
        if cleaned.lower().startswith("0x"):
            cleaned = cleaned[2:]
        return bytes.fromhex(cleaned), "hex"
    if encoding == "base64":
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)), "base64"
    if encoding == "utf8":
        return data.encode("utf-8"), "utf8"

    if _try_decode_jwt(s):
        return s.encode("utf-8"), "jwt-text"
    hex_clean = re.sub(r"\s+", "", s)
    if (
        len(hex_clean) >= 4
        and len(hex_clean) % 2 == 0
        and re.fullmatch(r"[0-9a-fA-F]+", hex_clean)
    ):
        return bytes.fromhex(hex_clean), "hex"
    if (
        len(s) >= 8
        and re.fullmatch(r"[A-Za-z0-9+/_-]+=*", s)
        and not (s.startswith("{") or s.startswith("["))
    ):
        try:
            raw = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
            if raw:
                return raw, "base64"
        except Exception:
            pass
    return data.encode("utf-8"), "utf8"


def decode_payload(data: str, *, encoding: str = "auto") -> dict[str, Any]:
    """Decode raw string/hex/base64 payload across compression and wire formats."""
    raw, input_enc = _to_raw_bytes(data, encoding)
    steps: list[str] = [f"input:{input_enc}({len(raw)}B)"]
    cur = raw

    if len(cur) >= 2 and cur[:2] == b"\x1f\x8b":
        try:
            cur = zlib.decompress(cur, 16 + zlib.MAX_WBITS)
            steps.append(f"gunzip({len(cur)}B)")
        except Exception:
            pass
    elif len(cur) >= 2 and cur[0] == 0x78 and cur[1] in (0x01, 0x5E, 0x9C, 0xDA):
        try:
            cur = zlib.decompress(cur)
            steps.append(f"zlib_inflate({len(cur)}B)")
        except Exception:
            pass

    results: dict[str, Any] = {}
    try:
        as_text: str | None = cur.decode("utf-8")
    except UnicodeDecodeError:
        as_text = None

    if as_text is not None:
        jwt_obj = _try_decode_jwt(as_text)
        if jwt_obj:
            results["jwt"] = jwt_obj
        st = as_text.strip()
        if (st.startswith("{") and st.endswith("}")) or (
            st.startswith("[") and st.endswith("]")
        ):
            try:
                results["json"] = json.loads(st)
            except Exception:
                pass
        if "=" in st and "&" in st and "\n" not in st and "json" not in results:
            qs = urllib.parse.parse_qs(st, keep_blank_values=True)
            if qs:
                results["form"] = {
                    k: (v[0] if len(v) == 1 else v) for k, v in qs.items()
                }

    # gRPC 5-byte frame header: [compressed:1][length:4]
    if len(cur) >= 6 and cur[0] in (0, 1):
        flen = struct.unpack("!I", cur[1:5])[0]
        if 0 < flen <= len(cur) - 5 and 5 + flen == len(cur):
            inner = cur[5 : 5 + flen]
            if cur[0] == 1 and inner[:2] == b"\x1f\x8b":
                try:
                    inner = zlib.decompress(inner, 16 + zlib.MAX_WBITS)
                except Exception:
                    pass
            pb_grpc = _try_decode_protobuf(inner)
            if pb_grpc:
                results["grpc_protobuf"] = {
                    "compressed": bool(cur[0]),
                    "frame_len": flen,
                    "fields": pb_grpc,
                }

    if "json" not in results and "jwt" not in results:
        pb = _try_decode_protobuf(cur)
        if pb:
            results["protobuf"] = pb
        mp = _try_decode_msgpack(cur)
        if mp is not None:
            results["msgpack"] = mp
        cb = _try_decode_cbor(cur)
        if cb is not None:
            results["cbor"] = cb

    return {
        "steps": steps,
        "raw_bytes_len": len(raw),
        "decoded_bytes_len": len(cur),
        "detected_formats": list(results.keys()),
        "decoded": results,
        "hex_preview": cur[:128].hex(),
        "utf8_preview": as_text[:400] if as_text is not None else None,
    }
