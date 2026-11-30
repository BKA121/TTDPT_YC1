"""TV2: tính PSNR, SSIM bằng OpenCV / scikit-image."""

from pathlib import Path


def compute_psnr_ssim(reference_path: Path, encoded_path: Path) -> tuple[float, float]:
    """Trả về (PSNR trung bình theo dB, SSIM trung bình) trên toàn bộ khung hình."""
    raise NotImplementedError("Chưa cài đặt compute_psnr_ssim() (TV2).")
