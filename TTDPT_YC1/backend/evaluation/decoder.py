"""TV2: giải mã video bằng FFmpeg."""

import json
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from backend.config import FFMPEG_BIN, FFPROBE_BIN


@dataclass(frozen=True)
class VideoInfo:
    width: int
    height: int
    frame_rate: str  # dạng phân số, ví dụ "30000/1001"


def read_video_info(video_path: Path) -> VideoInfo:
    """Đọc độ phân giải và tốc độ khung hình bằng FFprobe."""
    command = [
        FFPROBE_BIN, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate",
        "-of", "json", str(video_path),
    ]
    try:
        process = subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError as error:
        raise RuntimeError("Không tìm thấy chương trình FFprobe.") from error
    if process.returncode != 0:
        raise ValueError(f"Không đọc được video {video_path.name}: {process.stderr.strip()}")

    streams = json.loads(process.stdout or "{}").get("streams") or []
    if not streams or not streams[0].get("width") or not streams[0].get("height"):
        raise ValueError(f"File {video_path.name} không chứa luồng video hợp lệ.")
    stream = streams[0]
    return VideoInfo(int(stream["width"]), int(stream["height"]), stream["r_frame_rate"])


def decode_frames(video_path: Path) -> Iterator[np.ndarray]:
    """Trả lần lượt kênh Y (độ chói) của từng khung hình đã giải mã.

    Đọc qua pipe nên không nạp cả video vào bộ nhớ.
    """
    info = read_video_info(video_path)
    luma_size = info.width * info.height
    # yuv420p: một mặt phẳng Y và hai mặt phẳng màu giảm một nửa mỗi chiều.
    frame_size = luma_size + 2 * ((info.width + 1) // 2) * ((info.height + 1) // 2)
    command = [
        FFMPEG_BIN, "-v", "error", "-nostdin", "-i", str(video_path),
        "-map", "0:v:0", "-fps_mode", "passthrough",  # không bỏ, không lặp khung
        "-pix_fmt", "yuv420p", "-f", "rawvideo", "-",
    ]

    # stderr ghi ra file tạm để FFmpeg không bị treo khi in nhiều cảnh báo.
    with tempfile.TemporaryFile() as error_log:
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=error_log)
        except FileNotFoundError as error:
            raise RuntimeError("Không tìm thấy chương trình FFmpeg.") from error
        try:
            while data := process.stdout.read(frame_size):
                if len(data) != frame_size:
                    raise RuntimeError(f"Giải mã {video_path.name} bị thiếu dữ liệu khung hình.")
                luma = np.frombuffer(data, dtype=np.uint8, count=luma_size)
                yield luma.reshape(info.height, info.width)
            if process.wait() != 0:
                error_log.seek(0)
                message = error_log.read().decode(errors="replace").strip()
                raise RuntimeError(f"FFmpeg giải mã thất bại: {message}")
        finally:
            process.stdout.close()
            if process.poll() is None:
                process.kill()
                process.wait()
