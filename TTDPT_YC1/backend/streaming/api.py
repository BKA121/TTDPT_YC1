"""REST API của client streaming. Chỉ trình duyệt trên chính máy này được gọi."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from backend.models import (
    LocalSourcesResponse,
    PublishRequest,
    PublishStatus,
    RemoteSourcesResponse,
    WatchStatus,
)
from backend.streaming.client.media import local_sources
from backend.streaming.client.session import list_remote, publisher, rtsp_url, viewer


def require_local(request: Request) -> None:
    # Các API này bật được webcam/micro, nên không cho máy khác trong mạng gọi.
    if request.client is None or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(status_code=403, detail="Chỉ dùng được từ chính máy đang chạy client.")


router = APIRouter(prefix="/api/stream", tags=["streaming"], dependencies=[Depends(require_local)])

Host = Annotated[str, Query(pattern=r"^[A-Za-z0-9.-]{1,253}$")]
Port = Annotated[int, Query(ge=1, le=65535)]
Name = Annotated[str, Query(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


@router.get("/local-sources", response_model=LocalSourcesResponse)
def get_local_sources() -> LocalSourcesResponse:
    return local_sources()


@router.post("/publish", response_model=PublishStatus)
def start_publish(request: PublishRequest) -> PublishStatus:
    return publisher.start(request)


@router.post("/publish/stop", response_model=PublishStatus)
def stop_publish() -> PublishStatus:
    return publisher.stop()


@router.get("/publish/status", response_model=PublishStatus)
def publish_status() -> PublishStatus:
    return publisher.status()


@router.get("/remote", response_model=RemoteSourcesResponse)
def remote_sources(host: Host, port: Port = 8554) -> RemoteSourcesResponse:
    return list_remote(host, port)


@router.get("/watch")
def watch(host: Host, name: Name, port: Port = 8554) -> StreamingResponse:
    if not any(source.name == name for source in list_remote(host, port).sources):
        raise HTTPException(status_code=404, detail=f"Server không có nguồn '{name}'.")
    process = viewer.open(rtsp_url(host, port, name))
    return StreamingResponse(
        viewer.chunks(process), media_type="video/webm", headers={"Cache-Control": "no-store"}
    )


@router.post("/watch/stop", response_model=WatchStatus)
def stop_watch() -> WatchStatus:
    return viewer.stop()


@router.get("/watch/status", response_model=WatchStatus)
def watch_status() -> WatchStatus:
    return viewer.status()
