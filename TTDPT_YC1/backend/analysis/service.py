"""TV3: hàm công khai của module phân tích."""

from backend.models import EncodingResult, EvaluationResult, ExperimentResult


def analyze(encoding_result: EncodingResult, evaluation_result: EvaluationResult) -> ExperimentResult:
    """Ghép kết quả M1/M2 theo experiment_id, tính chỉ số và lưu vào SQLite.

    Cần kiểm tra dữ liệu thiếu hoặc trùng trước khi lưu.
    """
    # TODO(TV3): dùng compression và repository.
    raise NotImplementedError("Module phân tích (TV3) chưa sẵn sàng: analyze().")
