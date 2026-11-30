"""TV1: REST API tải video và mã hóa."""

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.config import find_raw_video
from backend.encoding import service
from backend.models import EncodeRequest, EncodingResult, UploadResponse

router = APIRouter(prefix="/api", tags=["encoding"])


@router.post("/upload", response_model=UploadResponse)
def upload_video(file: UploadFile = File(...)) -> UploadResponse:
    """Nhận video (multipart/form-data) và lưu vào data/raw/<video_id>.<đuôi>."""
    # TODO(TV1): kiểm tra phần mở rộng, sinh video_id, lưu file, đọc thông tin bằng FFprobe.
    raise NotImplementedError("Chức năng tải video (TV1) chưa sẵn sàng.")


@router.post("/encode", response_model=EncodingResult)
def encode_video(request: EncodeRequest) -> EncodingResult:
    """Mã hóa một kịch bản trên video đã tải lên."""
    try:
        video_path = find_raw_video(request.video_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return service.encode(video_path, request.params)
