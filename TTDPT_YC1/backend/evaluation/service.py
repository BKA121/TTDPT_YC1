"""TV2: hàm công khai của module đánh giá."""

import re
from dataclasses import dataclass
from pathlib import Path

from backend import config
from backend.evaluation.decoder import read_video_info
from backend.evaluation.metrics import compute_psnr_ssim
from backend.evaluation.preview import create_preview
from backend.models import EncodingResult, EvaluationResult


@dataclass(frozen=True)
class VideoPair:
    experiment_id: str
    reference_path: str
    encoded_path: str


def evaluate(encoding_result: EncodingResult) -> EvaluationResult:
    """Giải mã MPEG-1, tính PSNR/SSIM và tạo preview MP4.

    Kiểm tra độ phân giải và đồng bộ khung hình. Chỉ đo trên MPEG-1 đã giải mã,
    không đo trên preview MP4.
    """
    return _evaluate_files(
        encoding_result.experiment_id,
        config.resolve_data_path(encoding_result.reference_path),
        config.resolve_data_path(encoding_result.encoded_path),
    )


def list_pairs() -> list[VideoPair]:
    """Các cặp đã mã hóa còn trong data/ (cùng tên file), mới nhất đứng trước."""
    encoded_files = sorted(
        config.ENCODED_DIR.glob("*.mpg"), key=lambda path: path.stat().st_mtime, reverse=True
    )
    pairs = []
    for encoded in encoded_files:
        reference = config.REFERENCE_DIR / f"{encoded.stem}.y4m"
        if re.fullmatch(config.ID_PATTERN, encoded.stem) and reference.is_file():
            pairs.append(
                VideoPair(
                    experiment_id=encoded.stem,
                    reference_path=config.to_relative_path(reference),
                    encoded_path=config.to_relative_path(encoded),
                )
            )
    return pairs


def evaluate_pair(experiment_id: str) -> EvaluationResult:
    """Đánh giá một cặp chọn thủ công theo mã thực nghiệm."""
    for pair in list_pairs():
        if pair.experiment_id == experiment_id:
            return _evaluate_files(
                experiment_id,
                config.resolve_data_path(pair.reference_path),
                config.resolve_data_path(pair.encoded_path),
            )
    raise FileNotFoundError(f"Không tìm thấy cặp video của thực nghiệm '{experiment_id}'.")


def _evaluate_files(experiment_id: str, reference: Path, encoded: Path) -> EvaluationResult:
    for path in (reference, encoded):
        if not path.is_file():
            raise FileNotFoundError(f"Không tìm thấy file video: {path.name}")

    psnr_db, ssim = compute_psnr_ssim(reference, encoded)

    frame_rate = read_video_info(reference).frame_rate
    preview = create_preview(
        encoded, config.PREVIEW_DIR / f"{experiment_id}.mp4", frame_rate=frame_rate
    )
    reference_preview = create_preview(
        reference, config.PREVIEW_DIR / f"{experiment_id}_reference.mp4"
    )

    return EvaluationResult(
        experiment_id=experiment_id,
        psnr_db=round(psnr_db, 4),
        ssim=round(ssim, 6),
        preview_path=config.to_relative_path(preview),
        reference_preview_path=config.to_relative_path(reference_preview),
    )
