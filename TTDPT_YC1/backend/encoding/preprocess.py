"""TV1: đọc thông tin video và chuẩn hóa video tham chiếu."""

import json
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Any

from backend.config import FFMPEG_BIN, FFPROBE_BIN, REFERENCE_DIR

# Các tốc độ khung hình mà chuẩn MPEG-1 cho phép.
MPEG1_FRAME_RATES = ("24000/1001", "24", "25", "30000/1001", "30", "50", "60000/1001", "60")


def nearest_mpeg1_frame_rate(fps: float) -> str:
    """Chọn tốc độ khung hình MPEG-1 gần nhất với fps của video nguồn."""
    return min(MPEG1_FRAME_RATES, key=lambda rate: abs(float(Fraction(rate)) - fps))


def _parse_fps(rate_str: str | None) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    try:
        return float(Fraction(rate_str))
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe_video(video_path: Path) -> dict[str, Any]:
    """Đọc độ phân giải, fps, thời lượng, số khung hình... bằng FFprobe."""
    if not video_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file video: {video_path}")

    cmd = [
        FFPROBE_BIN,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate,avg_frame_rate,duration,nb_frames:format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFprobe lỗi: {proc.stderr.strip()}")

    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    if not streams:
        raise ValueError("File không chứa luồng video hợp lệ.")

    stream = streams[0]
    fmt = data.get("format") or {}

    width = int(stream.get("width", 0))
    height = int(stream.get("height", 0))
    fps = _parse_fps(stream.get("avg_frame_rate")) or _parse_fps(stream.get("r_frame_rate"))

    raw_duration = stream.get("duration") or fmt.get("duration")
    duration_sec = float(raw_duration) if raw_duration is not None else 0.0

    nb_frames_raw = stream.get("nb_frames")
    nb_frames = int(nb_frames_raw) if (nb_frames_raw and str(nb_frames_raw).isdigit()) else 0
    if nb_frames == 0 and duration_sec > 0 and fps > 0:
        nb_frames = max(1, round(duration_sec * fps))
    if duration_sec <= 0 and nb_frames > 0 and fps > 0:
        duration_sec = nb_frames / fps

    return {
        "width": width,
        "height": height,
        "fps": round(fps, 4) if fps else None,
        "duration_sec": round(duration_sec, 4) if duration_sec else None,
        "nb_frames": nb_frames,
    }


def build_reference(video_path: Path, experiment_id: str) -> Path:
    """Tạo video tham chiếu chưa nén (.y4m, yuv420p) trong data/reference/ và trả về đường dẫn."""
    REFERENCE_DIR.mkdir(parents=True, exist_ok=True)
    reference_path = REFERENCE_DIR / f"{experiment_id}.y4m"

    source_fps = probe_video(video_path)["fps"]
    if not source_fps:
        raise ValueError("Không xác định được tốc độ khung hình của video nguồn.")
    # Đổi fps ngay ở video tham chiếu. Nếu để lúc mã hóa FFmpeg mới đổi, file MPEG-1 sẽ có
    # số khung khác video tham chiếu và không so được từng khung.
    frame_rate = nearest_mpeg1_frame_rate(source_fps)

    # Chuẩn hóa về yuv420p và đảm bảo kích thước chẵn chia hết cho 16 (macroblock chuẩn MPEG-1)
    cmd = [
        FFMPEG_BIN,
        "-y",
        "-i",
        str(video_path),
        "-an",
        "-vf",
        f"fps={frame_rate},scale=trunc(iw/16)*16:trunc(ih/16)*16",
        "-pix_fmt",
        "yuv420p",
        "-f",
        "yuv4mpegpipe",
        str(reference_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not reference_path.is_file():
        raise RuntimeError(f"Lỗi tạo video tham chiếu: {proc.stderr.strip()}")

    return reference_path