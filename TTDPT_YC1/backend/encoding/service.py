"""TV1: hàm công khai của module mã hóa."""

from pathlib import Path
from uuid import uuid4

from backend.config import ENCODED_DIR, ensure_directories, to_relative_path
from backend.encoding.encoder import encode_mpeg1
from backend.encoding.preprocess import build_reference, probe_video
from backend.models import EncodingConfig, EncodingResult


def encode(video_path: Path, config: EncodingConfig) -> EncodingResult:
    """Chuẩn hóa video tham chiếu, mã hóa MPEG-1, đo dung lượng và thời gian.

    Tỷ số nén = dung lượng pixel chưa nén của video tham chiếu / dung lượng MPEG-1
    (không dùng dung lượng MP4 nguồn).
    """
    if not video_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy video nguồn: {video_path}")

    ensure_directories()

    video_id = video_path.stem
    experiment_id = f"{video_id}_{uuid4().hex[:8]}"

    reference_path = build_reference(video_path, experiment_id)
    ref_info = probe_video(reference_path)

    width = ref_info["width"]
    height = ref_info["height"]
    nb_frames = ref_info["nb_frames"]
    duration_sec = ref_info["duration_sec"] or 0.0

    # Dung lượng pixel chưa nén chuẩn YUV 4:2:0 (1.5 byte/pixel/frame)
    raw_size_bytes = int(width * height * 3 // 2 * nb_frames)
    if raw_size_bytes <= 0:
        raw_size_bytes = reference_path.stat().st_size

    encoded_path = ENCODED_DIR / f"{experiment_id}.mpg"
    encode_time_sec = encode_mpeg1(reference_path, encoded_path, config)
    encoded_size_bytes = encoded_path.stat().st_size

    if encoded_size_bytes <= 0:
        raise RuntimeError("File đầu ra MPEG-1 rỗng (0 byte).")
    if duration_sec <= 0:
        raise RuntimeError("Không xác định được thời lượng hợp lệ của video.")

    compression_ratio = round(raw_size_bytes / encoded_size_bytes, 6)

    return EncodingResult(
        experiment_id=experiment_id,
        video_id=video_id,
        params=config,
        reference_path=to_relative_path(reference_path),
        encoded_path=to_relative_path(encoded_path),
        raw_size_bytes=raw_size_bytes,
        encoded_size_bytes=encoded_size_bytes,
        duration_sec=duration_sec,
        encode_time_sec=encode_time_sec,
        compression_ratio=compression_ratio,
    )