"""FastAPI: đăng ký router, phục vụ media và frontend.

Chạy từ thư mục gốc:  uvicorn backend.main:app --reload --port 8000
"""

import mimetypes

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import config
from backend.analysis.api import router as analysis_router
from backend.encoding.api import router as encoding_router
from backend.evaluation.api import router as evaluation_router
from backend.models import ExperimentResult, RunRequest
from backend.orchestrator import run_experiment

# Một số máy Windows khai báo sai MIME của .js, khiến trình duyệt không nạp được ES module.
mimetypes.add_type("text/javascript", ".js")

config.ensure_directories()

app = FastAPI(title="TTDPT - Khảo sát mã hóa MPEG-1")


@app.exception_handler(NotImplementedError)
async def handle_not_ready(request: Request, exc: NotImplementedError) -> JSONResponse:
    """Chức năng còn là stub: trả 501 thay vì kết quả giả."""
    return JSONResponse(status_code=501, content={"status": "not_ready", "detail": str(exc)})


app.include_router(encoding_router)
app.include_router(evaluation_router)
app.include_router(analysis_router)


@app.post("/api/experiments/run", response_model=list[ExperimentResult], tags=["orchestrator"])
def run_experiments(request: RunRequest) -> list[ExperimentResult]:
    """Luồng đầy đủ M1 → M2 → M3 cho từng kịch bản."""
    try:
        video_path = config.find_raw_video(request.video_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return [run_experiment(video_path, scenario).to_public() for scenario in request.scenarios]


for name, directory in config.MEDIA_DIRS.items():
    app.mount(f"/media/{name}", StaticFiles(directory=directory), name=f"media-{name}")

# Mount "/" phải đặt cuối cùng để không che các route /api và /media.
app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
