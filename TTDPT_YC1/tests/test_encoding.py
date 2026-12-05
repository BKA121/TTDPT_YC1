"""TV1: Kiểm thử độc lập cho module mã hóa MPEG-1."""

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.encoding.api as api_mod
import backend.encoding.preprocess as prep_mod
import backend.encoding.service as svc_mod
from backend import config
from backend.encoding import scenarios, service
from backend.main import app
from backend.models import EncodingConfig

client = TestClient(app)


@pytest.fixture
def sample_mp4(tmp_path: Path) -> Path:
    """Tạo video mẫu 320x240, 25fps, dài 1 giây bằng FFmpeg để test nhanh."""
    video_file = tmp_path / "sample_test.mp4"
    cmd = [
        config.FFMPEG_BIN,
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=1:size=320x240:rate=25",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(video_file),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0 and video_file.is_file(), f"Không tạo được video mẫu: {proc.stderr}"
    return video_file


@pytest.fixture
def isolated_data_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Chuyển hướng PROJECT_ROOT và data/ sang tmp_path để to_relative_path() hoạt động đúng."""
    root = tmp_path.resolve()
    data_dir = root / "data"
    raw_dir = data_dir / "raw"
    ref_dir = data_dir / "reference"
    enc_dir = data_dir / "encoded"
    for d in (raw_dir, ref_dir, enc_dir):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(config, "PROJECT_ROOT", root)
    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    monkeypatch.setattr(config, "RAW_DIR", raw_dir)
    monkeypatch.setattr(config, "REFERENCE_DIR", ref_dir)
    monkeypatch.setattr(config, "ENCODED_DIR", enc_dir)

    monkeypatch.setattr(api_mod, "RAW_DIR", raw_dir)
    monkeypatch.setattr(prep_mod, "REFERENCE_DIR", ref_dir)
    monkeypatch.setattr(svc_mod, "ENCODED_DIR", enc_dir)
    return root


def test_encoding_config_validation() -> None:
    """Kiểm tra ràng buộc loại trừ giữa qscale và bitrate_kbps."""
    valid_q = EncodingConfig(gop_size=12, b_frames=2, mbd=0, rate_control="qscale", qscale=6)
    assert valid_q.qscale == 6

    valid_b = EncodingConfig(gop_size=12, b_frames=2, mbd=1, rate_control="bitrate", bitrate_kbps=800)
    assert valid_b.bitrate_kbps == 800

    with pytest.raises(ValueError):
        EncodingConfig(
            gop_size=12, b_frames=2, mbd=0, rate_control="qscale", qscale=6, bitrate_kbps=800
        )

    with pytest.raises(ValueError):
        EncodingConfig(gop_size=12, b_frames=2, mbd=0, rate_control="bitrate")


def test_default_scenarios() -> None:
    """Danh sách kịch bản mẫu phải hợp lệ và bao gồm cả hai chế độ rate_control."""
    items = scenarios.default_scenarios()
    assert len(items) >= 4
    modes = {item.rate_control for item in items}
    assert modes == {"qscale", "bitrate"}


def test_service_encode_qscale_and_bitrate(sample_mp4: Path, isolated_data_dirs: Path) -> None:
    """Chạy hàm encode() trực tiếp với cả hai chế độ và kiểm tra thông số đầu ra."""
    cfg_qscale = EncodingConfig(gop_size=12, b_frames=2, mbd=1, rate_control="qscale", qscale=5)
    res_q = service.encode(sample_mp4, cfg_qscale)

    assert res_q.raw_size_bytes > res_q.encoded_size_bytes
    assert res_q.compression_ratio > 1.0
    assert res_q.encode_time_sec >= 0
    assert res_q.reference_path.startswith("data/reference/")
    assert res_q.encoded_path.startswith("data/encoded/")
    assert (isolated_data_dirs / res_q.encoded_path).is_file()

    cfg_bitrate = EncodingConfig(
        gop_size=15, b_frames=0, mbd=2, rate_control="bitrate", bitrate_kbps=500
    )
    res_b = service.encode(sample_mp4, cfg_bitrate)
    assert res_b.compression_ratio > 1.0
    assert (isolated_data_dirs / res_b.encoded_path).is_file()


def test_api_upload_and_encode_flow(sample_mp4: Path, isolated_data_dirs: Path) -> None:
    """Kiểm thử luồng REST API: POST /api/upload -> POST /api/encode."""
    bad_resp = client.post(
        "/api/upload",
        files={"file": ("malware.exe", b"dummy content", "application/octet-stream")},
    )
    assert bad_resp.status_code == 400

    with sample_mp4.open("rb") as f:
        up_resp = client.post("/api/upload", files={"file": ("clip.mp4", f, "video/mp4")})
    assert up_resp.status_code == 200
    up_data = up_resp.json()
    video_id = up_data["video_id"]
    assert up_data["width"] == 320
    assert up_data["height"] == 240
    assert up_data["fps"] == 25.0

    enc_resp = client.post(
        "/api/encode",
        json={
            "video_id": video_id,
            "params": {
                "gop_size": 12,
                "b_frames": 2,
                "mbd": 0,
                "rate_control": "qscale",
                "qscale": 8,
            },
        },
    )
    assert enc_resp.status_code == 200
    enc_data = enc_resp.json()
    assert enc_data["video_id"] == video_id
    assert enc_data["compression_ratio"] > 1.0

    not_found_resp = client.post(
        "/api/encode",
        json={
            "video_id": "non_existent_video_999",
            "params": {
                "gop_size": 12,
                "b_frames": 2,
                "mbd": 0,
                "rate_control": "qscale",
                "qscale": 8,
            },
        },
    )
    assert not_found_resp.status_code == 404