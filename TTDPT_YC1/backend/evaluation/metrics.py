"""TV2: tính PSNR, SSIM bằng NumPy / scikit-image.

Cả hai chỉ số đo trên kênh Y (độ chói), trên mọi khung hình.
- PSNR tính từ MSE trung bình của toàn video, chặn trên MAX_PSNR_DB (hai video giống hệt).
- SSIM là trung bình SSIM của các khung.
"""

import math
from contextlib import closing
from fractions import Fraction
from itertools import zip_longest
from pathlib import Path

import numpy as np
from skimage.metrics import structural_similarity

from backend.evaluation.decoder import decode_frames, read_video_info

MAX_PSNR_DB = 100.0

# fps mà MPEG-1 hỗ trợ. Video tham chiếu có fps khác thì file MPEG-1 chắc chắn lệch số khung.
_MPEG1_FPS = (24000 / 1001, 24, 25, 30000 / 1001, 30, 50, 60000 / 1001, 60)


def compute_psnr_ssim(reference_path: Path, encoded_path: Path) -> tuple[float, float]:
    """Trả về (PSNR theo dB, SSIM trung bình) trên toàn bộ khung hình."""
    reference = read_video_info(reference_path)
    encoded = read_video_info(encoded_path)
    if (reference.width, reference.height) != (encoded.width, encoded.height):
        raise ValueError(
            f"Khác độ phân giải: tham chiếu {reference.width}x{reference.height}, "
            f"MPEG-1 {encoded.width}x{encoded.height}."
        )
    # Kiểm tra trước khi giải mã để không phải chờ lâu rồi mới báo lỗi.
    fps = float(Fraction(reference.frame_rate))
    if not any(abs(fps - allowed) < 0.001 for allowed in _MPEG1_FPS):
        raise ValueError(
            f"Video tham chiếu có {fps:.3f} fps, MPEG-1 không hỗ trợ nên hai video lệch số khung. "
            "Hãy mã hóa lại video này."
        )

    mse_sum = 0.0
    ssim_sum = 0.0
    frame_count = 0
    with closing(decode_frames(reference_path)) as reference_frames, \
            closing(decode_frames(encoded_path)) as encoded_frames:
        for original, decoded in zip_longest(reference_frames, encoded_frames):
            if original is None or decoded is None:
                reference_total = frame_count + (original is not None) + sum(1 for _ in reference_frames)
                encoded_total = frame_count + (decoded is not None) + sum(1 for _ in encoded_frames)
                raise ValueError(
                    f"Lệch số khung: tham chiếu {reference_total}, MPEG-1 {encoded_total}."
                )
            difference = original.astype(np.float64) - decoded
            mse_sum += float(np.mean(difference * difference))
            ssim_sum += float(structural_similarity(original, decoded, data_range=255))
            frame_count += 1

    if frame_count == 0:
        raise ValueError("Video không có khung hình nào.")

    mse = mse_sum / frame_count
    psnr = MAX_PSNR_DB if mse == 0 else min(MAX_PSNR_DB, 10 * math.log10(255**2 / mse))
    return psnr, min(1.0, ssim_sum / frame_count)
