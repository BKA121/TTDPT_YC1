"""TV1: gọi FFmpeg với codec mpeg1video."""

from pathlib import Path

from backend.models import EncodingConfig


def encode_mpeg1(reference_path: Path, output_path: Path, config: EncodingConfig) -> float:
    """Mã hóa video tham chiếu thành MPEG-1 và trả về thời gian mã hóa (giây)."""
    raise NotImplementedError("Chưa cài đặt encode_mpeg1() (TV1).")
