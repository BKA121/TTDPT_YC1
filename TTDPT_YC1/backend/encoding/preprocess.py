"""TV1: đọc thông tin video và chuẩn hóa video tham chiếu."""

from pathlib import Path
from typing import Any


def probe_video(video_path: Path) -> dict[str, Any]:
    """Đọc độ phân giải, fps, thời lượng... bằng FFprobe."""
    raise NotImplementedError("Chưa cài đặt probe_video() (TV1).")


def build_reference(video_path: Path, experiment_id: str) -> Path:
    """Tạo video tham chiếu trong data/reference/ và trả về đường dẫn."""
    raise NotImplementedError("Chưa cài đặt build_reference() (TV1).")
