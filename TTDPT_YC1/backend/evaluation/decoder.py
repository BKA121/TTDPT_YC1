"""TV2: giải mã video bằng FFmpeg."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any


def decode_frames(video_path: Path) -> Iterator[Any]:
    """Trả lần lượt từng khung hình đã giải mã (không nạp cả video vào bộ nhớ)."""
    raise NotImplementedError("Chưa cài đặt decode_frames() (TV2).")
