"""Nguồn phát trên máy client và lệnh FFmpeg nén MPEG-1 (hình) + MPEG-1 Layer II (tiếng)."""

from __future__ import annotations

import json
import os
import re
import subprocess
from fractions import Fraction
from pathlib import Path

from fastapi import HTTPException

from backend import config
from backend.models import AvailableVideoItem, EncodingConfig, LocalSourcesResponse, PublishRequest

# Các tốc độ khung hình chuẩn MPEG-1 cho phép.
MPEG1_FRAME_RATES = ("24000/1001", "24", "25", "30000/1001", "30", "50", "60000/1001", "60")
EXTENSIONS = {"raw": config.ALLOWED_VIDEO_EXTENSIONS | {".webm", ".mpg", ".mpeg"}, "encoded": {".mpg", ".mpeg"}}


def _directory(source_type: str) -> Path:
    return config.RAW_DIR if source_type == "raw" else config.ENCODED_DIR


def _scan(source_type: str) -> list[AvailableVideoItem]:
    directory = _directory(source_type)
    if not directory.exists():
        return []
    files = [p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS[source_type]]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        AvailableVideoItem(source_type=source_type, filename=p.name, size_bytes=p.stat().st_size)
        for p in files
    ]


def list_devices() -> tuple[list[str], list[str]]:
    """Danh sách (webcam, micro) do DirectShow báo. Hệ điều hành khác Windows trả rỗng."""
    if os.name != "nt":
        return [], []
    proc = subprocess.run(
        [config.FFMPEG_BIN, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
        capture_output=True, encoding="utf-8", errors="replace", check=False, timeout=15,
    )
    found = re.findall(r'"([^"]+)" \((video|audio)\)', proc.stderr)
    return [n for n, kind in found if kind == "video"], [n for n, kind in found if kind == "audio"]


def local_sources() -> LocalSourcesResponse:
    cameras, microphones = list_devices()
    return LocalSourcesResponse(
        raw_videos=_scan("raw"), encoded_videos=_scan("encoded"), cameras=cameras, microphones=microphones
    )


def resolve_source(source_type: str, filename: str) -> Path:
    safe_name = Path(filename).name
    base = _directory(source_type).resolve()
    candidate = (base / safe_name).resolve()
    if candidate.parent != base or not candidate.is_file():
        raise HTTPException(status_code=404, detail=f"Không tìm thấy file nguồn: {safe_name}")
    return candidate


def probe(path: Path) -> tuple[float, bool]:
    """Trả (fps, có âm thanh hay không)."""
    proc = subprocess.run(
        [config.FFPROBE_BIN, "-v", "error", "-show_entries", "stream=codec_type,avg_frame_rate,r_frame_rate",
         "-of", "json", str(path)],
        capture_output=True, encoding="utf-8", errors="replace", check=False,
    )
    if proc.returncode != 0:
        raise HTTPException(status_code=400, detail=f"Không đọc được video: {proc.stderr.strip()}")
    streams = json.loads(proc.stdout or "{}").get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise HTTPException(status_code=400, detail="File không có luồng hình.")
    fps = 0.0
    for key in ("avg_frame_rate", "r_frame_rate"):
        try:
            fps = float(Fraction(video.get(key, "0")))
        except (ValueError, ZeroDivisionError):
            continue
        if fps:
            break
    return fps or 25.0, any(s.get("codec_type") == "audio" for s in streams)


def nearest_frame_rate(fps: float) -> str:
    return min(MPEG1_FRAME_RATES, key=lambda rate: abs(float(Fraction(rate)) - fps))


def video_encode_args(cfg: EncodingConfig) -> list[str]:
    args = ["-c:v", "mpeg1video", "-g", str(cfg.gop_size), "-bf", str(cfg.b_frames),
            "-mbd", str(cfg.mbd), "-pix_fmt", "yuv420p"]
    if cfg.rate_control == "qscale":
        args += ["-q:v", str(cfg.qscale)]
    else:
        kbps = f"{cfg.bitrate_kbps}k"
        args += ["-b:v", kbps, "-maxrate", kbps, "-bufsize", f"{cfg.bitrate_kbps * 2}k"]
    return args


AUDIO_ARGS = ["-c:a", "mp2", "-ar", "48000", "-ac", "2", "-b:a", "128k"]


def build_publish_command(request: PublishRequest, url: str) -> list[str]:
    cmd = [config.FFMPEG_BIN, "-hide_banner", "-loglevel", "warning"]

    if request.source_type == "live":
        cameras, microphones = list_devices()
        if request.camera not in cameras:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy webcam: {request.camera}")
        if request.microphone and request.microphone not in microphones:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy micro: {request.microphone}")
        device = f"video={request.camera}"
        if request.microphone:
            device += f":audio={request.microphone}"
        cmd += ["-f", "dshow", "-rtbufsize", "100M", "-i", device, "-map", "0:v:0",
                *video_encode_args(request.params), "-vf", "scale=640:-2", "-r", "30000/1001"]
        if request.microphone:
            cmd += ["-map", "0:a:0", *AUDIO_ARGS]
    else:
        path = resolve_source(request.source_type, request.filename or "")
        cmd.append("-re")
        if request.loop:
            cmd += ["-stream_loop", "-1"]
        if request.source_type == "encoded":
            # Luồng MPEG-1 thô không có PTS cho khung B: phải sinh lại trước khi đóng gói RTP.
            cmd += ["-fflags", "+genpts", "-i", str(path), "-map", "0:v:0", "-c:v", "copy"]
        else:
            fps, has_audio = probe(path)
            cmd += ["-i", str(path), "-map", "0:v:0", *video_encode_args(request.params),
                    "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-r", nearest_frame_rate(fps)]
            if has_audio:
                cmd += ["-map", "0:a:0", *AUDIO_ARGS]

    return cmd + ["-f", "rtsp", "-rtsp_transport", "udp", url]
