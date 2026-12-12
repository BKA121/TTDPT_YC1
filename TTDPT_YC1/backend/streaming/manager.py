"""TV1: Quản lý nguồn video, phát luồng UDP/RTP và tách nhánh Live Preview cho Web UI."""

from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from collections.abc import Iterator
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


def build_ffmpeg_stream_command(req: StreamStartRequest) -> tuple[list[str], str, str, str]:
    scheme = "rtp" if req.protocol == "rtp" else "udp"
    muxer = "rtp_mpegts" if req.protocol == "rtp" else "mpegts"
    target_url = f"{scheme}://{req.target_ip}:{req.target_port}?pkt_size={req.pkt_size}"
    vlc_url = f"{scheme}://@:{req.target_port}"

    cmd: list[str] = [FFMPEG_BIN, "-hide_banner", "-loglevel", "error"]

    if req.source_type == "encoded":
        assert req.filename is not None
        src_path = _resolve_source_path("encoded", req.filename)
        cmd.append("-re")
        if req.loop:
            cmd.extend(["-stream_loop", "-1"])
        cmd.extend(["-i", str(src_path)])
        # Đẩy nguyên bản file .mpg đã nén sang UDP/RTP cho VLC & Wireshark
        cmd.extend(["-map", "0:v:0", "-c:v", "copy", "-an", "-f", muxer, target_url])
        # Giải mã nhẹ sang MJPEG qua stdout để hiển thị trên trình duyệt Web
        cmd.extend(["-map", "0:v:0", "-c:v", "mjpeg", "-q:v", "7", "-r", "15", "-an", "-f", "mpjpeg", "pipe:1"])
        label = f"encoded/{src_path.name}"

    elif req.source_type == "raw":
        assert req.filename is not None
        assert req.params is not None
        src_path = _resolve_source_path("raw", req.filename)
        cmd.append("-re")
        if req.loop:
            cmd.extend(["-stream_loop", "-1"])
        cmd.extend(["-i", str(src_path)])
        # Nén MPEG-1 theo cấu hình YC1 đẩy qua UDP/RTP
        cmd.extend(["-map", "0:v:0"])
        cmd.extend(_build_mpeg1_encode_args(req.params))
        cmd.extend(["-an", "-f", muxer, target_url])
        # MJPEG preview cho Web UI
        cmd.extend(["-map", "0:v:0", "-c:v", "mjpeg", "-q:v", "7", "-r", "15", "-an", "-f", "mpjpeg", "pipe:1"])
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
        # Live MPEG-1 qua UDP/RTP
        cmd.extend(["-map", "0:v:0"])
        cmd.extend(_build_mpeg1_encode_args(cfg))
        cmd.extend(["-r", "25", "-an", "-f", muxer, target_url])
        # MJPEG preview cho Web UI
        cmd.extend(["-map", "0:v:0", "-c:v", "mjpeg", "-q:v", "7", "-r", "15", "-an", "-f", "mpjpeg", "pipe:1"])
        label = f"live/{req.live_input}"

    return cmd, label, target_url, vlc_url


class StreamManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._reader_thread: threading.Thread | None = None
        self._frame_cond = threading.Condition()
        self._latest_jpeg: bytes | None = None
        self._frame_seq: int = 0

        self._started_at: float | None = None
        self._protocol: str | None = None
        self._source_type: str | None = None
        self._source_label: str | None = None
        self._target_url: str | None = None
        self._vlc_url: str | None = None
        self._command: list[str] = []
        self._last_error: str | None = None

    def _read_mjpeg_stdout(self, proc: subprocess.Popen[bytes]) -> None:
        """Đọc liên tục các khung JPEG từ stdout của FFmpeg để phục vụ Web Live Preview."""
        stdout = proc.stdout
        if stdout is None:
            return
        buf = bytearray()
        try:
            while True:
                chunk = stdout.read(4096)
                if not chunk:
                    break
                buf.extend(chunk)
                while True:
                    soi = buf.find(b"\xff\xd8")
                    if soi == -1:
                        buf.clear()
                        break
                    eoi = buf.find(b"\xff\xd9", soi + 2)
                    if eoi == -1:
                        if soi > 0:
                            del buf[:soi]
                        break
                    jpeg_frame = bytes(buf[soi : eoi + 2])
                    del buf[: eoi + 2]
                    with self._frame_cond:
                        self._latest_jpeg = jpeg_frame
                        self._frame_seq += 1
                        self._frame_cond.notify_all()
        except Exception:
            pass

    def iter_preview_frames(self) -> Iterator[bytes]:
        """Generator xuất luồng multipart/x-mixed-replace cho thẻ <img> trên Web UI."""
        last_seq = -1
        while True:
            with self._frame_cond:
                if self._proc is None:
                    break
                self._frame_cond.wait_for(
                    lambda: self._frame_seq != last_seq or self._proc is None,
                    timeout=1.0,
                )
                if self._proc is None:
                    break
                if self._latest_jpeg is None or self._frame_seq == last_seq:
                    continue
                frame = self._latest_jpeg
                last_seq = self._frame_seq

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(frame)}\r\n\r\n".encode("ascii")
                + frame
                + b"\r\n"
            )

    def _refresh_state_locked(self) -> None:
        if self._proc is None:
            return
        ret = self._proc.poll()
        if ret is not None:
            stderr_out = ""
            if self._proc.stderr is not None:
                stderr_out = self._proc.stderr.read().decode("utf-8", errors="ignore").strip()
            if ret != 0 and stderr_out:
                self._last_error = f"FFmpeg dừng (mã {ret}): {stderr_out}"
            self._proc = None
            self._started_at = None
            with self._frame_cond:
                self._frame_cond.notify_all()

    def start(self, req: StreamStartRequest) -> StreamStatusResponse:
        with self._lock:
            self._refresh_state_locked()
            if self._proc is not None:
                raise HTTPException(
                    status_code=409,
                    detail=f"Đang có một luồng phát hoạt động tới {self._target_url}. Hãy dừng luồng cũ trước.",
                )

            cmd, label, target_url, vlc_url = build_ffmpeg_stream_command(req)
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            except OSError as exc:
                raise HTTPException(status_code=500, detail=f"Không khởi chạy được FFmpeg: {exc}") from exc

            time.sleep(0.3)
            if proc.poll() is not None:
                err_msg = (
                    proc.stderr.read().decode("utf-8", errors="ignore").strip()
                    if proc.stderr
                    else "FFmpeg thoát ngay khi khởi chạy"
                )
                raise HTTPException(status_code=400, detail=f"Lỗi phát luồng: {err_msg}")

            with self._frame_cond:
                self._latest_jpeg = None
                self._frame_seq = 0

            self._proc = proc
            self._started_at = time.monotonic()
            self._protocol = req.protocol
            self._source_type = req.source_type
            self._source_label = label
            self._target_url = target_url
            self._vlc_url = vlc_url
            self._command = cmd
            self._last_error = None

            self._reader_thread = threading.Thread(
                target=self._read_mjpeg_stdout, args=(proc,), daemon=True
            )
            self._reader_thread.start()

            return self._build_status_locked()

    def stop(self) -> StreamStatusResponse:
        with self._lock:
            self._refresh_state_locked()
            if self._proc is not None:
                proc = self._proc
                try:
                    if proc.stdin is not None:
                        proc.stdin.write(b"q\n")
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
                    for pipe in (proc.stdout, proc.stderr, proc.stdin):
                        if pipe is not None:
                            pipe.close()
                self._proc = None
                self._started_at = None
                with self._frame_cond:
                    self._latest_jpeg = None
                    self._frame_cond.notify_all()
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
            protocol=self._protocol if is_running else None,  # type: ignore[arg-type]
            pid=self._proc.pid if self._proc else None,
            source_type=self._source_type if is_running else None,  # type: ignore[arg-type]
            source_label=self._source_label if is_running else None,
            target_url=self._target_url if is_running else None,
            vlc_connect_url=self._vlc_url if is_running else None,
            preview_url="/api/stream/preview" if is_running else None,
            elapsed_sec=round(elapsed, 2),
            command=self._command if is_running else [],
            last_error=self._last_error,
        )

stream_manager = StreamManager()