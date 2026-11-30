"""TV1: hàm công khai của module mã hóa."""

from pathlib import Path

from backend.models import EncodingConfig, EncodingResult


def encode(video_path: Path, config: EncodingConfig) -> EncodingResult:
    """Chuẩn hóa video tham chiếu, mã hóa MPEG-1, đo dung lượng và thời gian.

    Tỷ số nén = dung lượng pixel chưa nén của video tham chiếu / dung lượng MPEG-1
    (không dùng dung lượng MP4 nguồn).
    """
    # TODO(TV1): dùng preprocess.build_reference() và encoder.encode_mpeg1().
    raise NotImplementedError("Module mã hóa (TV1) chưa sẵn sàng: encode().")
