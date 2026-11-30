"""Fixture Pydantic object mẫu theo hợp đồng chung (cả nhóm dùng)."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Cho phép "import backend" khi chạy lệnh pytest từ bất kỳ đâu.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.main import app  # noqa: E402
from backend.models import (  # noqa: E402
    EncodingConfig,
    EncodingResult,
    EvaluationResult,
    ExperimentResult,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def encoding_config() -> EncodingConfig:
    return EncodingConfig(gop_size=12, b_frames=2, mbd=0, rate_control="qscale", qscale=5)


@pytest.fixture
def encoding_result(encoding_config) -> EncodingResult:
    # 352x288, YUV 4:2:0, 25 fps, 10 giây = 250 khung hình x 152064 byte.
    return EncodingResult(
        experiment_id="exp-001",
        video_id="video-001",
        params=encoding_config,
        reference_path="data/reference/exp-001.y4m",
        encoded_path="data/encoded/exp-001.mpg",
        raw_size_bytes=38_016_000,
        encoded_size_bytes=1_900_800,
        duration_sec=10.0,
        encode_time_sec=1.5,
        compression_ratio=20.0,
    )


@pytest.fixture
def evaluation_result() -> EvaluationResult:
    return EvaluationResult(
        experiment_id="exp-001",
        psnr_db=34.2,
        ssim=0.93,
        preview_path="data/preview/exp-001.mp4",
        reference_preview_path="data/preview/exp-001_reference.mp4",
    )


@pytest.fixture
def experiment_result(encoding_result, evaluation_result) -> ExperimentResult:
    return ExperimentResult(
        experiment_id="exp-001",
        encoding=encoding_result,
        evaluation=evaluation_result,
        saving_percent=95.0,
        actual_bitrate_kbps=1520.64,
    )
