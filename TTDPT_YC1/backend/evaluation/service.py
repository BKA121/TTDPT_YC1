"""TV2: hàm công khai của module đánh giá."""

from backend.models import EncodingResult, EvaluationResult


def evaluate(encoding_result: EncodingResult) -> EvaluationResult:
    """Giải mã MPEG-1, tính PSNR/SSIM và tạo preview MP4.

    Kiểm tra độ phân giải và đồng bộ khung hình. Chỉ đo trên MPEG-1 đã giải mã,
    không đo trên preview MP4.
    """
    # TODO(TV2): dùng decoder, metrics và preview.
    raise NotImplementedError("Module đánh giá (TV2) chưa sẵn sàng: evaluate().")
