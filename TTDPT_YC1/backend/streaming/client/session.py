"""Vòng đời phía client: phát lên server, hỏi danh sách nguồn, nhận nguồn về cho trình duyệt."""

from __future__ import annotations

import json
import socket
import subprocess
import threading
import time
from collections import deque
from collections.abc import AsyncIterator

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from backend import config
from backend.models import PublishRequest, PublishStatus, RemoteSourcesResponse, WatchStatus
from backend.streaming.client.media import build_publish_command
from backend.streaming.protocol import build_message, read_message


def rtsp_url(host: str, port: int, name: str = "") -> str:
    return f"rtsp://{host}:{port}/{name}"


class FfmpegProcess:
    """Một tiến trình FFmpeg; stderr được đọc liên tục để không làm FFmpeg bị treo."""

    def __init__(self, cmd: list[str], pipe_output: bool = False) -> None:
        try:
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE if pipe_output else subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f"Không khởi chạy được FFmpeg: {exc}") from exc
        self.log: deque[str] = deque(maxlen=8)
        self.stopped_by_user = False
        self._reader = threading.Thread(target=self._drain, daemon=True)
        self._reader.start()

    def _drain(self) -> None:
        for line in self.proc.stderr:
            self.log.append(line.decode("utf-8", errors="replace").strip())

    @property
    def running(self) -> bool:
        return self.proc.poll() is None

    def error(self) -> str | None:
        if self.running or self.stopped_by_user or self.proc.returncode == 0:
            return None
        self._reader.join(timeout=1.0)
        return "\n".join(self.log) or f"FFmpeg dừng (mã {self.proc.returncode})"

    def stop(self) -> None:
        """Gửi 'q' để FFmpeg kịp gửi TEARDOWN; quá hạn thì buộc dừng."""
        if not self.running:
            return
        self.stopped_by_user = True
        try:
            self.proc.stdin.write(b"q")
            self.proc.stdin.close()
            self.proc.wait(timeout=3.0)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            self.proc.kill()
            self.proc.wait(timeout=2.0)


class Publisher:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._process: FfmpegProcess | None = None
        self._name: str | None = None
        self._url: str | None = None
        self._command: list[str] = []
        self._started = 0.0

    def start(self, request: PublishRequest) -> PublishStatus:
        with self._lock:
            if self._process is not None and self._process.running:
                raise HTTPException(status_code=409, detail="Đang phát một nguồn. Hãy dừng trước.")
            url = rtsp_url(request.server_host, request.server_port, request.name)
            command = build_publish_command(request, url)
            # Kiểm tra server trước để báo lỗi rõ ràng và tránh trùng tên nguồn.
            if any(s.name == request.name for s in list_remote(request.server_host, request.server_port).sources):
                raise HTTPException(status_code=409, detail=f"Server đã có nguồn tên '{request.name}'.")
            process = FfmpegProcess(command)
            time.sleep(0.8)
            if not process.running and process.error():
                raise HTTPException(status_code=400, detail=f"Lỗi phát: {process.error()}")
            self._process, self._name, self._url = process, request.name, url
            self._command, self._started = command, time.monotonic()
            return self._status()

    def stop(self) -> PublishStatus:
        with self._lock:
            if self._process is not None:
                self._process.stop()
            return self._status()

    def status(self) -> PublishStatus:
        with self._lock:
            return self._status()

    def _status(self) -> PublishStatus:
        if self._process is None or not self._process.running:
            return PublishStatus(is_publishing=False, last_error=self._process and self._process.error())
        return PublishStatus(
            is_publishing=True, name=self._name, url=self._url, command=self._command,
            elapsed_sec=round(time.monotonic() - self._started, 1),
        )


def list_remote(host: str, port: int) -> RemoteSourcesResponse:
    """Hỏi server danh sách nguồn đang phát bằng RTSP GET_PARAMETER."""
    request = build_message(f"GET_PARAMETER {rtsp_url(host, port)} RTSP/1.0", {"CSeq": "1"})
    try:
        with socket.create_connection((host, port), timeout=3.0) as connection:
            connection.sendall(request)
            with connection.makefile("rb") as stream:
                reply = read_message(stream)
        if reply is None or " 200 " not in reply.start_line:
            raise ValueError("phản hồi không hợp lệ")
        return RemoteSourcesResponse(**json.loads(reply.body))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"Không kết nối được server {host}:{port} ({exc})") from exc


class Viewer:
    """Nhận RTSP (MPEG-1 qua RTP) rồi đổi sang WebM chỉ để trình duyệt trên máy này hiển thị."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._process: FfmpegProcess | None = None
        self._url: str | None = None

    def open(self, url: str) -> FfmpegProcess:
        cmd = [
            config.FFMPEG_BIN, "-hide_banner", "-loglevel", "error",
            "-rtsp_transport", "udp", "-timeout", "5000000", "-buffer_size", "4194304",
            "-i", url,
            "-map", "0:v:0", "-map", "0:a:0?",
            "-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "2M", "-g", "25",
            "-c:a", "libopus", "-b:a", "96k",
            "-f", "webm", "-cluster_time_limit", "200", "-flush_packets", "1", "pipe:1",
        ]
        with self._lock:
            if self._process is not None:
                self._process.stop()
            self._process, self._url = FfmpegProcess(cmd, pipe_output=True), url
            return self._process

    async def chunks(self, process: FfmpegProcess) -> AsyncIterator[bytes]:
        try:
            while chunk := await run_in_threadpool(process.proc.stdout.read1, 65536):
                yield chunk
        finally:
            # Trình duyệt đóng video thì tắt FFmpeg, server sẽ nhận TEARDOWN.
            if process.running:
                process.stopped_by_user = True
                process.proc.kill()

    def stop(self) -> WatchStatus:
        with self._lock:
            if self._process is not None:
                self._process.stop()
        return self.status()

    def status(self) -> WatchStatus:
        process = self._process
        running = process is not None and process.running
        return WatchStatus(
            is_watching=running, url=self._url if running else None,
            last_error=None if process is None else process.error(),
        )


publisher = Publisher()
viewer = Viewer()
