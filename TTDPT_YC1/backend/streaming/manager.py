"""TV1: Quản lý danh sách nguồn video có sẵn và tiến trình nền FFmpeg streaming."""
from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from pathlib import Path

from fastapi import HTTPException
from backend.config import ENCODED_DIR, FFMPEG_BIN, RAW_DIR, to_relative_path
from backend.models import (
    AvailableVideoItem,
    EncodingConfig,
    StreamSourcesResponse,
    StreamStartRequest,
    StreamStatusResponse,
)

RAW_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".y4m", ".mpg", ".mpeg"}
ENCODED_EXTS = {".mpg", ".mpeg"}

def _scan_dir(directory: Path, source_type: str, allowed_exts: set[str]) -> list[AvailableVideoItem]:
    if not directory.exists():
        return []
    items: list[AvailableVideoItem] = []
    for path in sorted(directory.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not path.is_file() or path.suffix.lower() not in allowed_exts:
            continue
        items.append(
            AvailableVideoItem(
                source_type=source_type,  # type: ignore[arg-type]
                filename=path.name,
                relative_path=to_relative_path(path),
                size_bytes=path.stat().st_size,
            )
        )
    return items

def list_available_sources() -> StreamSourcesResponse:
    return StreamSourcesResponse(
        raw_videos=_scan_dir(RAW_DIR, "raw", RAW_EXTS),
        encoded_videos=_scan_dir(ENCODED_DIR, "encoded", ENCODED_EXTS),
    )

def _resolve_source_path(source_type: str, filename: str) -> Path:
    safe_name = Path(filename).name
    base_dir = RAW_DIR if source_type == "raw" else ENCODED_DIR
    candidate = (base_dir / safe_name).resolve()
    if candidate.parent != base_dir.resolve() or not candidate.is_file():
        raise HTTPException(status_code=404, detail=f"Không tìm thấy file nguồn: {safe_name}")
    return candidate

def _build_mpeg1_encode_args(cfg: EncodingConfig) -> list[str]:
    args = [
        "-c:v",
        "mpeg1video",
        "-g",
        str(cfg.gop_size),
        "-bf",
        str(cfg.b_frames),
        "-mbd",
        str(cfg.mbd),
        "-pix_fmt",
        "yuv420p",
    ]
    if cfg.rate_control == "qscale":
        args.extend(["-q:v", str(cfg.qscale)])
    else:
        kbps = f"{cfg.bitrate_kbps}k"
        buf_kbps = f"{cfg.bitrate_kbps * 2}k"
        args.extend(["-b:v", kbps, "-maxrate", kbps, "-bufsize", buf_kbps])
    return args

def build_ffmpeg_stream_command(req: StreamStartRequest) -> tuple[list[str], str]:
    target_url = f"udp://{req.target_ip}:{req.target_port}?pkt_size={req.pkt_size}"
    cmd: list[str] = [FFMPEG_BIN, "-hide_banner", "-loglevel", "error"]

    if req.source_type == "encoded":
        assert req.filename is not None
        src_path = _resolve_source_path("encoded", req.filename)
        cmd.append("-re")
        if req.loop:
            cmd.extend(["-stream_loop", "-1"])
        cmd.extend(["-i", str(src_path), "-c:v", "copy"])
        label = f"encoded/{src_path.name}"

    elif req.source_type == "raw":
        assert req.filename is not None
        assert req.params is not None
        src_path = _resolve_source_path("raw", req.filename)
        cmd.append("-re")
        if req.loop:
            cmd.extend(["-stream_loop", "-1"])
        cmd.extend(["-i", str(src_path)])
        cmd.extend(_build_mpeg1_encode_args(req.params))
        label = f"raw/{src_path.name}"

    else:
        assert req.live_input is not None
        cfg = req.params or EncodingConfig(
            gop_size=12, b_frames=0, mbd=0, rate_control="bitrate", bitrate_kbps=1000
        )
        if os.name == "nt":
            cmd.extend(["-rtbufsize", "100M", "-f", "dshow", "-i", req.live_input])
        else:
            cmd.extend(["-f", "v4l2", "-i", req.live_input])
        cmd.extend(_build_mpeg1_encode_args(cfg))
        cmd.extend(["-r", "25"])
        label = f"live/{req.live_input}"

    cmd.extend(["-an", "-f", "mpegts", target_url])
    return cmd, label

class StreamManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._started_at: float | None = None
        self._source_type: str | None = None
        self._source_label: str | None = None
        self._target_url: str | None = None
        self._vlc_url: str | None = None
        self._command: list[str] = []
        self._last_error: str | None = None

    def _refresh_state_locked(self) -> None:
        if self._proc is None:
            return
        ret = self._proc.poll()
        if ret is not None:
            stderr_out = ""
            if self._proc.stderr is not None:
                stderr_out = self._proc.stderr.read().strip()
            if ret != 0 and stderr_out:
                self._last_error = f"FFmpeg dừng (mã {ret}): {stderr_out}"
            self._proc = None
            self._started_at = None

    def start(self, req: StreamStartRequest) -> StreamStatusResponse:
        with self._lock:
            self._refresh_state_locked()
            if self._proc is not None:
                raise HTTPException(
                    status_code=409,
                    detail=f"Đang có một luồng phát hoạt động tới {self._target_url}. Hãy dừng luồng cũ trước.",
                )

            cmd, label = build_ffmpeg_stream_command(req)
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                )
            except OSError as exc:
                raise HTTPException(status_code=500, detail=f"Không khởi chạy được FFmpeg: {exc}") from exc

            time.sleep(0.25)
            if proc.poll() is not None:
                err_msg = proc.stderr.read().strip() if proc.stderr else "FFmpeg thoát ngay khi khởi chạy"
                raise HTTPException(status_code=400, detail=f"Lỗi phát luồng: {err_msg}")

            self._proc = proc
            self._started_at = time.monotonic()
            self._source_type = req.source_type
            self._source_label = label
            self._target_url = f"udp://{req.target_ip}:{req.target_port}?pkt_size={req.pkt_size}"
            self._vlc_url = f"udp://@:{req.target_port}"
            self._command = cmd
            self._last_error = None
            return self._build_status_locked()

    def stop(self) -> StreamStatusResponse:
        with self._lock:
            self._refresh_state_locked()
            if self._proc is not None:
                proc = self._proc
                try:
                    if proc.stdin is not None:
                        proc.stdin.write("q\n")
                        proc.stdin.flush()
                    proc.wait(timeout=1.5)
                except Exception:
                    if os.name == "nt":
                        proc.terminate()
                    else:
                        proc.send_signal(signal.SIGINT)
                    try:
                        proc.wait(timeout=1.5)
                    except Exception:
                        proc.kill()
                        proc.wait(timeout=1.0)
                finally:
                    if proc.stderr is not None:
                        proc.stderr.close()
                    if proc.stdin is not None:
                        proc.stdin.close()
                self._proc = None
                self._started_at = None
            return self._build_status_locked()

    def status(self) -> StreamStatusResponse:
        with self._lock:
            self._refresh_state_locked()
            return self._build_status_locked()

    def _build_status_locked(self) -> StreamStatusResponse:
        is_running = self._proc is not None
        elapsed = (time.monotonic() - self._started_at) if (is_running and self._started_at) else 0.0
        return StreamStatusResponse(
            is_streaming=is_running,
            pid=self._proc.pid if self._proc else None,
            source_type=self._source_type if is_running else None,  # type: ignore[arg-type]
            source_label=self._source_label if is_running else None,
            target_url=self._target_url if is_running else None,
            vlc_connect_url=self._vlc_url if is_running else None,
            elapsed_sec=round(elapsed, 2),
            command=self._command if is_running else [],
            last_error=self._last_error,
        )

stream_manager = StreamManager()