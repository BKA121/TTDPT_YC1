"""Kiểm thử tự động cho module Streaming MPEG-1 qua UDP/IP."""

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from collections.abc import Iterator
import backend.streaming.manager as mgr_mod
from backend import config
from backend.main import app
from backend.models import EncodingConfig, StreamStartRequest

client = TestClient(app)

@pytest.fixture
def isolated_stream_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Path]]:
    """Tạo thư mục dữ liệu tạm có sẵn 1 file raw (.mp4) và 1 file encoded (.mpg)."""
    root = tmp_path.resolve()
    raw_dir = root / "data" / "raw"
    enc_dir = root / "data" / "encoded"
    raw_dir.mkdir(parents=True, exist_ok=True)
    enc_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(config, "PROJECT_ROOT", root)
    monkeypatch.setattr(config, "RAW_DIR", raw_dir)
    monkeypatch.setattr(config, "ENCODED_DIR", enc_dir)
    monkeypatch.setattr(mgr_mod, "RAW_DIR", raw_dir)
    monkeypatch.setattr(mgr_mod, "ENCODED_DIR", enc_dir)

    raw_file = raw_dir / "source_clip.mp4"
    enc_file = enc_dir / "encoded_clip.mpg"

    subprocess.run(
        [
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
            str(raw_file),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            config.FFMPEG_BIN,
            "-y",
            "-i",
            str(raw_file),
            "-c:v",
            "mpeg1video",
            "-q:v",
            "8",
            "-an",
            "-f",
            "mpeg1video",
            str(enc_file),
        ],
        check=True,
        capture_output=True,
    )

    yield {"raw": raw_file, "encoded": enc_file}
    mgr_mod.stream_manager.stop()

def test_list_available_sources(isolated_stream_env: dict[str, Path]) -> None:
    """Kiểm tra API liệt kê file có sẵn trong data/raw và data/encoded."""
    resp = client.get("/api/stream/sources")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["raw_videos"]) == 1
    assert data["raw_videos"][0]["filename"] == "source_clip.mp4"
    assert len(data["encoded_videos"]) == 1
    assert data["encoded_videos"][0]["filename"] == "encoded_clip.mpg"

def test_build_command_flags(isolated_stream_env: dict[str, Path]) -> None:
    """Đảm bảo lệnh FFmpeg có cờ -re, -stream_loop -1, -f mpegts và pkt_size=1316."""
    req_enc = StreamStartRequest(
        source_type="encoded",
        filename="encoded_clip.mpg",
        target_ip="127.0.0.1",
        target_port=12345,
        loop=True,
    )
    cmd_enc, *_ = mgr_mod.build_ffmpeg_stream_command(req_enc)
    assert "-re" in cmd_enc
    assert "-stream_loop" in cmd_enc
    assert "copy" in cmd_enc
    assert "mpegts" in cmd_enc
    assert "udp://127.0.0.1:12345?pkt_size=1316" in cmd_enc

    req_raw = StreamStartRequest(
        source_type="raw",
        filename="source_clip.mp4",
        target_ip="127.0.0.1",
        target_port=12345,
        loop=False,
        params=EncodingConfig(gop_size=12, b_frames=2, mbd=1, rate_control="bitrate", bitrate_kbps=600),
    )
    cmd_raw, *_ = mgr_mod.build_ffmpeg_stream_command(req_raw)
    assert "mpeg1video" in cmd_raw
    assert "600k" in cmd_raw
    assert "-stream_loop" not in cmd_raw

def test_stream_lifecycle_start_conflict_and_stop(isolated_stream_env: dict[str, Path]) -> None:
    """Kiểm thử vòng đời Start -> Conflict (409) -> Status -> Stop."""
    start_payload = {
        "source_type": "encoded",
        "filename": "encoded_clip.mpg",
        "target_ip": "127.0.0.1",
        "target_port": 14567,
        "loop": True,
    }
    res1 = client.post("/api/stream/start", json=start_payload)
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["is_streaming"] is True
    assert body1["pid"] is not None
    assert body1["vlc_connect_url"] == "udp://@:14567"

    # Không cho phép bật thêm luồng thứ 2 khi đang phát
    res_conflict = client.post("/api/stream/start", json=start_payload)
    assert res_conflict.status_code == 409

    # Kiểm tra trạng thái đang chạy
    res_status = client.get("/api/stream/status")
    assert res_status.status_code == 200
    assert res_status.json()["is_streaming"] is True

    # Dừng phát luồng
    res_stop = client.post("/api/stream/stop")
    assert res_stop.status_code == 200
    assert res_stop.json()["is_streaming"] is False