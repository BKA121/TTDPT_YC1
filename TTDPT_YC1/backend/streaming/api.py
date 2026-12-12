"""TV1: REST API quản lý nguồn, phát luồng UDP/RTP và Live Preview trên Web."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from backend.models import StreamSourcesResponse, StreamStartRequest, StreamStatusResponse
from backend.streaming.manager import list_available_sources, stream_manager

router = APIRouter(prefix="/api/stream", tags=["streaming"])


@router.get("/sources", response_model=StreamSourcesResponse)
def get_stream_sources() -> StreamSourcesResponse:
    return list_available_sources()


@router.post("/start", response_model=StreamStatusResponse)
def start_stream(request: StreamStartRequest) -> StreamStatusResponse:
    return stream_manager.start(request)


@router.post("/stop", response_model=StreamStatusResponse)
def stop_stream() -> StreamStatusResponse:
    return stream_manager.stop()


@router.get("/status", response_model=StreamStatusResponse)
def get_stream_status() -> StreamStatusResponse:
    return stream_manager.status()


@router.get("/preview")
def stream_web_preview() -> StreamingResponse:
    if not stream_manager.status().is_streaming:
        raise HTTPException(status_code=404, detail="Hiện không có luồng phát nào đang hoạt động")
    return StreamingResponse(
        stream_manager.iter_preview_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )