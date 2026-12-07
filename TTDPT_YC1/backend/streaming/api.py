"""REST API quản lý nguồn và luồng phát UDP/IP."""
from fastapi import APIRouter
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