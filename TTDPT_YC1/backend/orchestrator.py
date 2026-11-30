"""Bộ điều phối: gọi M1 → M2 → M3 trong cùng tiến trình Python."""

from pathlib import Path

from backend.analysis.service import analyze
from backend.encoding.service import encode
from backend.evaluation.service import evaluate
from backend.models import EncodingConfig, ExperimentResult


def run_experiment(video_path: Path, config: EncodingConfig) -> ExperimentResult:
    """Chạy trọn một kịch bản. Bước nào lỗi thì dừng, không tạo kết quả giả."""
    encoding_result = encode(video_path, config)  # M1
    evaluation_result = evaluate(encoding_result)  # M2
    return analyze(encoding_result, evaluation_result)  # M3
