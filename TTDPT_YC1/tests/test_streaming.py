"""Kiểm thử streaming client-server: server RTSP thật trên localhost, FFmpeg phát và xem."""

import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.main import app
from backend.models import PublishRequest
from backend.streaming.client import media
from backend.streaming.client.session import publisher
from backend.streaming.protocol import build_message, parse_client_ports, read_message
from backend.streaming.server.rtsp import RtspServer

client = TestClient(app, client=("127.0.0.1", 50000))


def ffmpeg(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([config.FFMPEG_BIN, "-hide_banner", *args], capture_output=True,
                          encoding="utf-8", errors="replace", check=False, timeout=60)


@pytest.fixture
def media_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    raw, encoded = tmp_path / "raw", tmp_path / "encoded"
    raw.mkdir()
    encoded.mkdir()
    monkeypatch.setattr(config, "RAW_DIR", raw)
    monkeypatch.setattr(config, "ENCODED_DIR", encoded)
    # fps 15 không thuộc chuẩn MPEG-1, có kèm tiếng.
    assert ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x240:rate=15", "-f", "lavfi", "-i", "sine",
                  "-t", "2", "-c:v", "libx264", "-c:a", "aac", str(raw / "clip.mp4")).returncode == 0
    assert ffmpeg("-i", str(raw / "clip.mp4"), "-an", "-r", "25", "-c:v", "mpeg1video", "-bf", "2",
                  "-f", "mpeg1video", str(encoded / "done.mpg")).returncode == 0
    yield tmp_path
    publisher.stop()


@pytest.fixture
def server() -> Iterator[RtspServer]:
    instance = RtspServer(("127.0.0.1", 0))
    threading.Thread(target=instance.serve_forever, daemon=True).start()
    yield instance
    publisher.stop()
    instance.shutdown()
    instance.shutdown_all()


def wait_for(condition, timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.1)
    return False


def publish(server: RtspServer, **overrides):
    payload = {"server_port": server.server_address[1], "name": "demo", "source_type": "raw",
               "filename": "clip.mp4", **overrides}
    return client.post("/api/stream/publish", json=payload)


def url_of(server: RtspServer, name: str = "demo") -> str:
    return f"rtsp://127.0.0.1:{server.server_address[1]}/{name}"


def receive(url: str) -> subprocess.CompletedProcess:
    return ffmpeg("-rtsp_transport", "udp", "-timeout", "5000000", "-i", url, "-t", "2", "-f", "null", "-")


def test_local_sources_and_command(media_dirs: Path) -> None:
    body = client.get("/api/stream/local-sources").json()
    assert [v["filename"] for v in body["raw_videos"]] == ["clip.mp4"]
    assert [v["filename"] for v in body["encoded_videos"]] == ["done.mpg"]

    request = PublishRequest(name="demo", source_type="raw", filename="clip.mp4",
                             params={"gop_size": 30, "b_frames": 1, "mbd": 2,
                                     "rate_control": "bitrate", "bitrate_kbps": 600})
    cmd = media.build_publish_command(request, "rtsp://x/demo")
    for flag, value in (("-g", "30"), ("-bf", "1"), ("-mbd", "2"), ("-b:v", "600k"), ("-c:a", "mp2")):
        assert cmd[cmd.index(flag) + 1] == value
    assert "mpeg1video" in cmd and not any("mpegts" in part for part in cmd)


def test_publish_relay_to_two_viewers(media_dirs: Path, server: RtspServer) -> None:
    assert publish(server).status_code == 200
    assert wait_for(lambda: server.list_sources())
    sdp = server.sources["demo"].describe()
    assert "RTP/AVP 32" in sdp and "RTP/AVP 14" in sdp

    listed = client.get("/api/stream/remote",
                        params={"host": "127.0.0.1", "port": server.server_address[1]}).json()
    assert listed["sources"][0]["name"] == "demo"
    assert len(listed["sources"][0]["tracks"]) == 2

    results: list[subprocess.CompletedProcess] = []
    threads = [threading.Thread(target=lambda: results.append(receive(url_of(server)))) for _ in range(2)]
    for thread in threads:
        thread.start()
    assert wait_for(lambda: len(server.sources["demo"].viewers) == 2)
    for thread in threads:
        thread.join()
    for result in results:
        assert result.returncode == 0, result.stderr
        assert "mpeg1video" in result.stderr and "mp2" in result.stderr
    assert wait_for(lambda: not server.sources["demo"].viewers)

    assert publish(server).status_code == 409  # client này đang phát
    client.post("/api/stream/publish/stop")
    assert wait_for(lambda: not server.sources)


def test_publish_encoded_file(media_dirs: Path, server: RtspServer) -> None:
    assert publish(server, source_type="encoded", filename="done.mpg").status_code == 200
    assert wait_for(lambda: server.list_sources())
    result = receive(url_of(server))
    assert result.returncode == 0, result.stderr
    assert "mpeg1video" in result.stderr


def test_watch_returns_webm(media_dirs: Path, server: RtspServer) -> None:
    assert publish(server).status_code == 200
    assert wait_for(lambda: server.list_sources())
    # Nguồn dừng sau vài giây thì luồng WebM cũng kết thúc.
    threading.Timer(4.0, publisher.stop).start()
    response = client.get("/api/stream/watch",
                          params={"host": "127.0.0.1", "port": server.server_address[1], "name": "demo"})
    assert response.status_code == 200
    assert response.content[:4] == b"\x1a\x45\xdf\xa3" and len(response.content) > 10_000


def test_errors(media_dirs: Path, server: RtspServer) -> None:
    port = server.server_address[1]
    assert publish(server, filename="missing.mp4").status_code == 404
    assert publish(server, name="a/b").status_code == 422
    assert client.get("/api/stream/watch",
                      params={"host": "127.0.0.1", "port": port, "name": "none"}).status_code == 404
    assert client.get("/api/stream/remote", params={"host": "127.0.0.1", "port": 1}).status_code == 502
    assert receive(url_of(server, "none")).returncode != 0


def test_other_machines_cannot_control_client() -> None:
    remote = TestClient(app, client=("192.168.1.20", 50000))
    assert remote.get("/api/stream/publish/status").status_code == 403


def test_protocol_helpers() -> None:
    from io import BytesIO

    raw = build_message("OPTIONS * RTSP/1.0", {"CSeq": "7"}, b"abc")
    message = read_message(BytesIO(raw))
    assert message.headers["cseq"] == "7" and message.body == b"abc"
    assert parse_client_ports("RTP/AVP/UDP;unicast;client_port=5000-5001") == (5000, 5001)
    assert parse_client_ports("RTP/AVP/TCP;interleaved=0-1") is None
