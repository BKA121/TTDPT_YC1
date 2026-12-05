"""TV1: REST API tải video và mã hóa."""

import re
import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.config import (
    ALLOWED_VIDEO_EXTENSIONS,
    ID_PATTERN,
    RAW_DIR,
    ensure_directories,
    find_raw_video,
)
from backend.encoding import service
from backend.encoding.preprocess import probe_video
from backend.models import EncodeRequest, EncodingResult, UploadResponse

router = APIRouter(prefix="/api", tags=["encoding"])


def _build_video_id(original_filename: str | None) -> str:
    stem = Path(original_filename or "video").stem
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_-")
    prefix = cleaned[:40] if cleaned else "video"
    candidate = f"{prefix}_{uuid4().hex[:8]}"
    if not re.fullmatch(ID_PATTERN, candidate):
        return f"vid_{uuid4().hex[:12]}"
    return candidate


@router.post("/upload", response_model=UploadResponse)
def upload_video(file: UploadFile = File(...)) -> UploadResponse:
    """Nhận video (multipart/form-data) và lưu vào data/raw/<video_id>.<đuôi>."""
    ensure_directories()

    original_name = file.filename or ""
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Định dạng '{ext}' không được hỗ trợ. Chỉ chấp nhận: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}.",
        )

    video_id = _build_video_id(original_name)
    dest_path = RAW_DIR / f"{video_id}{ext}"

    try:
        with dest_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    finally:
        file.file.close()

    size_bytes = dest_path.stat().st_size
    if size_bytes == 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="File tải lên rỗng.")

    try:
        info = probe_video(dest_path)
    except (ValueError, RuntimeError) as error:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(error)) from error

    return UploadResponse(
        video_id=video_id,
        filename=original_name,
        size_bytes=size_bytes,
        width=info["width"],
        height=info["height"],
        fps=info["fps"],
        duration_sec=info["duration_sec"],
    )


@router.post("/encode", response_model=EncodingResult)
def encode_video(request: EncodeRequest) -> EncodingResult:
    """Mã hóa một kịch bản trên video đã tải lên."""
    try:
        video_path = find_raw_video(request.video_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    try:
        return service.encode(video_path, request.params)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error