"""Shared stdlib HTTP, SSL verification, and atomic JSON helpers for crawler modules."""
from __future__ import annotations

import json
import os
import re
import ssl
import tempfile
from pathlib import Path
from typing import Any

from config.system_config import HTTP_MAX_RESPONSE_BYTES

_STATUS_LINE_RE = re.compile(rb"^HTTP/\d+\.\d+\s+(\d{3})")


def build_ssl_context(prefer_certifi: bool = False) -> ssl.SSLContext:
    """Build a strict verifying SSL context (optionally using certifi when installed).

    Never disables hostname checking or certificate verification.
    """
    if prefer_certifi:
        try:
            import certifi  # type: ignore[import-not-found]

            return ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            pass
    return ssl.create_default_context()


def atomic_write_json(path: str | os.PathLike[str], data: Any, indent: int = 2) -> None:
    """Atomically write JSON via temp file in the target directory + os.replace."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=indent)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def parse_http_status_code(header: bytes) -> int | None:
    """Extract numeric HTTP status code from the response status line."""
    first_line = header.split(b"\r\n", 1)[0]
    match = _STATUS_LINE_RE.match(first_line)
    if not match:
        return None
    return int(match.group(1))


def parse_content_length(header: bytes) -> int | None:
    """Extract Content-Length header value if present and valid."""
    for line in header.split(b"\r\n")[1:]:
        if line.lower().startswith(b"content-length:"):
            raw = line.split(b":", 1)[1].strip()
            try:
                val = int(raw)
                return val if val >= 0 else None
            except ValueError:
                return None
    return None


def decode_chunked_body(header: bytes, body: bytes) -> bytes:
    """Decode HTTP/1.1 Transfer-Encoding: chunked safely; raise ValueError if malformed."""
    if b"transfer-encoding: chunked" not in header.lower():
        return body
    out = bytearray()
    pos = 0
    total = len(body)
    while pos < total:
        crlf = body.find(b"\r\n", pos)
        if crlf == -1:
            raise ValueError("Malformed chunked response: missing chunk size terminator")
        size_hex = body[pos:crlf].split(b";", 1)[0].strip()
        if not size_hex:
            raise ValueError("Malformed chunked response: empty chunk size")
        try:
            chunk_size = int(size_hex, 16)
        except ValueError as exc:
            raise ValueError(f"Malformed chunked response: invalid size {size_hex!r}") from exc
        if chunk_size < 0:
            raise ValueError("Malformed chunked response: negative chunk size")
        if chunk_size == 0:
            break
        start = crlf + 2
        end = start + chunk_size
        if end + 2 > total or body[end : end + 2] != b"\r\n":
            raise ValueError("Malformed or truncated chunked response body")
        out.extend(body[start:end])
        pos = end + 2
    return bytes(out)


def read_http_response_capped(sock: Any, max_bytes: int = HTTP_MAX_RESPONSE_BYTES) -> tuple[bytes, bytes]:
    """Read a raw HTTP/1.1 response with strict size cap and Content-Length awareness."""
    buf = bytearray()
    header_end = -1
    content_length: int | None = None
    is_chunked = False

    while True:
        chunk = sock.recv(4096)
        if not chunk:
            break
        if len(buf) + len(chunk) > max_bytes:
            raise ValueError(f"HTTP response exceeded max size ({max_bytes} bytes)")
        buf.extend(chunk)
        if header_end == -1:
            idx = buf.find(b"\r\n\r\n")
            if idx != -1:
                header_end = idx
                header_bytes = bytes(buf[:header_end])
                content_length = parse_content_length(header_bytes)
                is_chunked = b"transfer-encoding: chunked" in header_bytes.lower()
        if header_end != -1:
            body_len = len(buf) - (header_end + 4)
            if content_length is not None and body_len >= content_length:
                break
            if is_chunked and buf.endswith(b"\r\n0\r\n\r\n"):
                break

    if header_end == -1:
        return bytes(buf), b""
    header_bytes = bytes(buf[:header_end])
    raw_body = bytes(buf[header_end + 4 :])
    if content_length is not None:
        raw_body = raw_body[:content_length]
    return header_bytes, raw_body
