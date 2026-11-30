"""TV1. Các test "chưa sẵn sàng" được thay bằng test thật khi cài đặt xong."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.encoding.service import encode
from backend.models import EncodingConfig

BASE = {"gop_size": 12, "b_frames": 2, "mbd": 0}


def test_bitrate_mode_is_valid():
    config = EncodingConfig(**BASE, rate_control="bitrate", bitrate_kbps=1500)
    assert config.qscale is None


@pytest.mark.parametrize(
    "extra",
    [
        {"rate_control": "qscale"},
        {"rate_control": "bitrate"},
        {"rate_control": "qscale", "qscale": 5, "bitrate_kbps": 1500},
        {"rate_control": "bitrate", "qscale": 5, "bitrate_kbps": 1500},
        {"rate_control": "qscale", "qscale": 32},
    ],
)
def test_invalid_rate_control_is_rejected(extra):
    with pytest.raises(ValidationError):
        EncodingConfig(**BASE, **extra)


def test_encode_stub_reports_not_ready(encoding_config):
    with pytest.raises(NotImplementedError):
        encode(Path("data/raw/video-001.mp4"), encoding_config)


def test_upload_returns_501(client):
    response = client.post("/api/upload", files={"file": ("a.mp4", b"x", "video/mp4")})
    assert response.status_code == 501
    assert response.json()["status"] == "not_ready"


def test_encode_unknown_video_returns_404(client, encoding_config):
    body = {"video_id": "khong-ton-tai", "params": encoding_config.model_dump()}
    assert client.post("/api/encode", json=body).status_code == 404


def test_encode_rejects_path_like_video_id(client, encoding_config):
    body = {"video_id": "../secret", "params": encoding_config.model_dump()}
    assert client.post("/api/encode", json=body).status_code == 422
