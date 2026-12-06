"""TV2: tạo preview MP4 để phát trên trình duyệt (chỉ dùng hiển thị)."""

import subprocess
from pathlib import Path
from uuid import uuid4

from backend.config import FFMPEG_BIN


def create_preview(source_path: Path, output_path: Path, frame_rate: str | None = None) -> Path:
    """Chuyển video sang MP4 H.264 tương thích trình duyệt.

    frame_rate: ép fps đầu vào. Cần cho luồng MPEG-1 thô (.mpg) vì file không có mốc thời
    gian, nếu không FFmpeg có thể hiểu mặc định là 25 fps.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Ghi ra file tạm rồi đổi tên, tránh để lại preview dở dang khi lỗi.
    temporary_path = output_path.with_name(f"{output_path.stem}.{uuid4().hex[:8]}.tmp.mp4")

    command = [FFMPEG_BIN, "-v", "error", "-nostdin", "-y"]
    if frame_rate:
        command += ["-r", frame_rate]
    command += [
        "-i", str(source_path), "-an",
        "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",  # H.264 yuv420p cần kích thước chẵn
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(temporary_path),
    ]
    try:
        process = subprocess.run(command, capture_output=True, text=True, check=False)
        if process.returncode != 0:
            raise RuntimeError(f"Tạo preview thất bại: {process.stderr.strip()}")
        temporary_path.replace(output_path)
    except FileNotFoundError as error:
        raise RuntimeError("Không tìm thấy chương trình FFmpeg.") from error
    finally:
        temporary_path.unlink(missing_ok=True)
    return output_path
