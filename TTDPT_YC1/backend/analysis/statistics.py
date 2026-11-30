"""TV3: phân tích quan hệ tham số - tỷ số nén - PSNR/SSIM."""

from backend.models import ExperimentResult


def compare_configs(results: list[ExperimentResult]) -> list[list[ExperimentResult]]:
    """Gom các thực nghiệm cùng điều kiện (cùng video, cùng chế độ) để so sánh."""
    raise NotImplementedError("Chưa cài đặt compare_configs() (TV3).")


def find_balanced_config(results: list[ExperimentResult]) -> ExperimentResult | None:
    """Chọn cấu hình cân bằng giữa chất lượng và dung lượng."""
    raise NotImplementedError("Chưa cài đặt find_balanced_config() (TV3).")
