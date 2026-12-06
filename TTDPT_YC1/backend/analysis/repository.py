"""TV3: lưu và truy xuất SQLite (results/experiments.db).

Chỉ module này được ghi lịch sử thực nghiệm. Dùng thư viện chuẩn sqlite3.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from backend import config
from backend.models import ExperimentResult, RateControl

_SCHEMA = """
CREATE TABLE IF NOT EXISTS experiments (
    experiment_id TEXT PRIMARY KEY,
    video_id      TEXT NOT NULL,
    rate_control  TEXT NOT NULL,
    payload       TEXT NOT NULL
)
"""


class DuplicateExperimentError(ValueError):
    """experiment_id đã có trong lịch sử."""


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(config.DB_PATH)
    try:
        connection.execute(_SCHEMA)
        with connection:  # commit / rollback
            yield connection
    finally:
        connection.close()


def save_experiment(result: ExperimentResult) -> None:
    """Lưu một kết quả; từ chối experiment_id bị trùng."""
    try:
        with _connect() as connection:
            connection.execute(
                "INSERT INTO experiments VALUES (?, ?, ?, ?)",
                (
                    result.experiment_id,
                    result.encoding.video_id,
                    result.encoding.params.rate_control,
                    result.model_dump_json(),
                ),
            )
    except sqlite3.IntegrityError as error:
        raise DuplicateExperimentError(
            f"Thực nghiệm '{result.experiment_id}' đã tồn tại."
        ) from error


def list_experiments(
    video_id: str | None = None, rate_control: RateControl | None = None
) -> list[ExperimentResult]:
    """Đọc lịch sử thực nghiệm theo bộ lọc, theo thứ tự lưu."""
    conditions, args = [], []
    if video_id:
        conditions.append("video_id = ?")
        args.append(video_id)
    if rate_control:
        conditions.append("rate_control = ?")
        args.append(rate_control)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    with _connect() as connection:
        rows = connection.execute(
            f"SELECT payload FROM experiments {where} ORDER BY rowid", args
        ).fetchall()
    return [ExperimentResult.model_validate_json(payload) for (payload,) in rows]
