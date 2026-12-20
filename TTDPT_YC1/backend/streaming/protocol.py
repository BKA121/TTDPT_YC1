"""Đọc và ghi thông điệp RTSP (dùng chung cho server và client). Chỉ dùng thư viện chuẩn."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import BinaryIO

DEFAULT_PORT = 8554
NAME_PATTERN = r"[A-Za-z0-9_-]{1,64}"
MAX_BODY = 64 * 1024
MAX_LINE = 4096
MAX_HEADERS = 64


@dataclass
class Message:
    start_line: str
    headers: dict[str, str] = field(default_factory=dict)  # tên header viết thường
    body: bytes = b""


def read_message(stream: BinaryIO) -> Message | None:
    """Đọc một thông điệp; trả None khi bên kia đóng kết nối."""
    line = stream.readline(MAX_LINE)
    while line in (b"\r\n", b"\n"):
        line = stream.readline(MAX_LINE)
    if not line:
        return None
    message = Message(line.decode("utf-8", errors="replace").strip())
    while True:
        line = stream.readline(MAX_LINE)
        if not line:
            return None
        text = line.decode("utf-8", errors="replace").strip()
        if not text:
            break
        if len(message.headers) >= MAX_HEADERS:
            raise ValueError("Quá nhiều header RTSP.")
        key, _, value = text.partition(":")
        message.headers[key.strip().lower()] = value.strip()
    length = int(message.headers.get("content-length", "0"))
    if not 0 <= length <= MAX_BODY:
        raise ValueError("Content-Length không hợp lệ.")
    if length:
        message.body = stream.read(length)
    return message


def build_message(start_line: str, headers: dict[str, str], body: bytes = b"") -> bytes:
    lines = [start_line, *(f"{key}: {value}" for key, value in headers.items())]
    if body:
        lines.append(f"Content-Length: {len(body)}")
    return ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body


def parse_client_ports(transport: str) -> tuple[int, int] | None:
    """Lấy cặp cổng RTP/RTCP của client từ header Transport (chỉ nhận RTP qua UDP unicast)."""
    spec = transport.split(",")[0]
    if "RTP/AVP/TCP" in spec or "interleaved" in spec or "multicast" in spec:
        return None
    match = re.search(r"client_port=(\d+)-(\d+)", spec)
    if not match:
        return None
    ports = int(match.group(1)), int(match.group(2))
    return ports if all(1024 <= port <= 65535 for port in ports) else None
