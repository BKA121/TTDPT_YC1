"""TV3: phân tích quan hệ tham số - tỷ số nén - PSNR/SSIM."""

from backend.models import ExperimentResult

# Ngưỡng chất lượng chấp nhận được khi tìm cấu hình cân bằng (PSNR kênh Y, dB).
MIN_PSNR_DB = 30.0


def _control_value(result: ExperimentResult) -> float:
    params = result.encoding.params
    return params.qscale if params.rate_control == "qscale" else params.bitrate_kbps


def compare_configs(results: list[ExperimentResult]) -> list[list[ExperimentResult]]:
    """Gom các thực nghiệm cùng điều kiện (cùng video, cùng chế độ) để so sánh.

    Mỗi nhóm sắp theo giá trị qscale/bitrate tăng dần; các nhóm theo thứ tự xuất hiện.
    """
    groups: dict[tuple[str, str], list[ExperimentResult]] = {}
    for result in results:
        key = (result.encoding.video_id, result.encoding.params.rate_control)
        groups.setdefault(key, []).append(result)
    return [sorted(group, key=_control_value) for group in groups.values()]


def find_balanced_config(
    results: list[ExperimentResult], min_psnr_db: float = MIN_PSNR_DB
) -> ExperimentResult | None:
    """Chọn cấu hình cân bằng giữa chất lượng và dung lượng.

    Tiêu chí: trong các cấu hình có PSNR >= min_psnr_db, lấy cấu hình có tỷ số nén cao
    nhất (hòa thì PSNR cao hơn). Không có cấu hình nào đạt ngưỡng thì trả None.
    """
    candidates = [r for r in results if r.evaluation.psnr_db >= min_psnr_db]
    if not candidates:
        return None
    return max(candidates, key=lambda r: (r.encoding.compression_ratio, r.evaluation.psnr_db))
