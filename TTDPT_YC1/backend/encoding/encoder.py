"""TV1: gọi FFmpeg với codec mpeg1video."""

import subprocess
import time
from pathlib import Path

from backend.config import FFMPEG_BIN
from backend.models import EncodingConfig


def encode_mpeg1(reference_path: Path, output_path: Path, config: EncodingConfig) -> float:
    """Mã hóa video tham chiếu thành MPEG-1 và trả về thời gian mã hóa (giây)."""
    if not reference_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy video tham chiếu: {reference_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        FFMPEG_BIN,
        "-y",
        "-i",
        str(reference_path),
        "-c:v",
        "mpeg1video",
        "-g",
        str(config.gop_size),
        "-bf",
        str(config.b_frames),
        "-mbd",
        str(config.mbd),
    ]

    if config.rate_control == "qscale":
        cmd.extend(["-q:v", str(config.qscale)])
    else:
        cmd.extend(["-b:v", f"{config.bitrate_kbps}k"])

    cmd.extend(["-an", "-f", "mpeg1video", str(output_path)])

    start = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    elapsed = time.perf_counter() - start

    if proc.returncode != 0 or not output_path.is_file():
        raise RuntimeError(f"FFmpeg mã hóa MPEG-1 thất bại: {proc.stderr.strip()}")

    return round(elapsed, 6)