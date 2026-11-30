"""TV3: lưu và truy xuất SQLite (results/experiments.db).

Chỉ module này được ghi lịch sử thực nghiệm. Dùng thư viện chuẩn sqlite3.
"""

from backend.models import ExperimentResult, RateControl


def save_experiment(result: ExperimentResult) -> None:
    """Lưu một kết quả; từ chối experiment_id bị trùng."""
    raise NotImplementedError("Chưa cài đặt save_experiment() (TV3).")


def list_experiments(
    video_id: str | None = None, rate_control: RateControl | None = None
) -> list[ExperimentResult]:
    """Đọc lịch sử thực nghiệm theo bộ lọc."""
    raise NotImplementedError("Lịch sử thực nghiệm (TV3) chưa sẵn sàng.")
