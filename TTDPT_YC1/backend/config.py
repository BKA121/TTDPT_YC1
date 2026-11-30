"""Đường dẫn và cấu hình chung (file dùng chung, sửa cần thống nhất cả nhóm)."""

import os
import re
from pathlib import Path
from urllib.parse import quote

PROJECT_ROOT = Path(__file__).resolve().parent.parent

FRONTEND_DIR = PROJECT_ROOT / "frontend"

DATA_DIR = PROJECT_ROOT / "data"
SAMPLES_DIR = DATA_DIR / "samples"
RAW_DIR = DATA_DIR / "raw"  # TV1: video tải lên
REFERENCE_DIR = DATA_DIR / "reference"  # TV1: video tham chiếu
ENCODED_DIR = DATA_DIR / "encoded"  # TV1: video MPEG-1
PREVIEW_DIR = DATA_DIR / "preview"  # TV2: preview MP4

RESULTS_DIR = PROJECT_ROOT / "results"
DB_PATH = RESULTS_DIR / "experiments.db"  # TV3
REPORT_CSV_PATH = RESULTS_DIR / "final_report.csv"  # TV3

FFMPEG_BIN = os.getenv("FFMPEG_BIN", "ffmpeg")
FFPROBE_BIN = os.getenv("FFPROBE_BIN", "ffprobe")

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".y4m"}

# Mã video / mã thực nghiệm: chỉ chữ, số, "_" và "-" để dùng an toàn làm tên file.
ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"

# Chỉ các thư mục này được công khai qua URL /media/<tên>/...
MEDIA_DIRS = {"encoded": ENCODED_DIR, "preview": PREVIEW_DIR}


def ensure_directories() -> None:
    """Tạo các thư mục dữ liệu nếu chưa có."""
    for directory in (SAMPLES_DIR, RAW_DIR, REFERENCE_DIR, ENCODED_DIR, PREVIEW_DIR, RESULTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def to_relative_path(path: Path) -> str:
    """Đổi đường dẫn trên máy thành đường dẫn tương đối so với gốc project.

    Các object trao đổi giữa các module chỉ chứa dạng này, ví dụ "data/encoded/abc.mpg".
    """
    return Path(path).resolve().relative_to(PROJECT_ROOT).as_posix()


def resolve_data_path(relative_path: str) -> Path:
    """Đổi đường dẫn tương đối thành đường dẫn thật, chỉ chấp nhận file nằm trong data/."""
    if Path(relative_path).is_absolute():
        raise ValueError("Không chấp nhận đường dẫn tuyệt đối.")
    path = (PROJECT_ROOT / relative_path).resolve()
    if not path.is_relative_to(DATA_DIR):
        raise ValueError("Đường dẫn phải nằm trong thư mục data/.")
    return path


def to_media_url(relative_path: str) -> str:
    """Đổi đường dẫn nội bộ thành URL media để trả về trình duyệt."""
    path = resolve_data_path(relative_path)
    for name, directory in MEDIA_DIRS.items():
        if path.is_relative_to(directory):
            return f"/media/{name}/{quote(path.relative_to(directory).as_posix())}"
    raise ValueError("File không nằm trong thư mục được phép công khai.")


def find_raw_video(video_id: str) -> Path:
    """Tìm video đã tải lên trong data/raw/ theo video_id (tên file là <video_id>.<đuôi>)."""
    if not re.fullmatch(ID_PATTERN, video_id):
        raise ValueError("video_id không hợp lệ.")
    for extension in sorted(ALLOWED_VIDEO_EXTENSIONS):
        candidate = RAW_DIR / f"{video_id}{extension}"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Không tìm thấy video '{video_id}'.")
