"""TV3: hàm công khai của module phân tích."""

from backend.analysis import compression, repository
from backend.models import EncodingResult, EvaluationResult, ExperimentResult


def analyze(encoding_result: EncodingResult, evaluation_result: EvaluationResult) -> ExperimentResult:
    """Ghép kết quả M1/M2 theo experiment_id, tính chỉ số và lưu vào SQLite.

    Raise ValueError nếu thiếu dữ liệu, không cùng experiment_id hoặc đã lưu trước đó.
    """
    if encoding_result is None or evaluation_result is None:
        raise ValueError("Thiếu kết quả mã hóa hoặc đánh giá.")
    if encoding_result.experiment_id != evaluation_result.experiment_id:
        raise ValueError("Kết quả mã hóa và đánh giá không cùng experiment_id.")

    result = ExperimentResult(
        experiment_id=encoding_result.experiment_id,
        encoding=encoding_result,
        evaluation=evaluation_result,
        saving_percent=compression.saving_percent(
            encoding_result.raw_size_bytes, encoding_result.encoded_size_bytes
        ),
        actual_bitrate_kbps=compression.actual_bitrate_kbps(
            encoding_result.encoded_size_bytes, encoding_result.duration_sec
        ),
    )
    repository.save_experiment(result)
    return result
