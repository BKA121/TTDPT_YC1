"""TV3: REST API lịch sử thực nghiệm, nhập kết quả và xuất CSV."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.analysis import export, repository, service
from backend.config import REPORT_CSV_PATH
from backend.models import ExperimentResult, ImportRequest, RateControl

router = APIRouter(prefix="/api", tags=["analysis"])


@router.get("/experiments", response_model=list[ExperimentResult])
def get_experiments(
    video_id: str | None = None, rate_control: RateControl | None = None
) -> list[ExperimentResult]:
    """Lịch sử thực nghiệm, lọc theo video và chế độ điều khiển tốc độ."""
    results = repository.list_experiments(video_id=video_id, rate_control=rate_control)
    return [result.to_public() for result in results]


@router.post("/experiments/import", response_model=ExperimentResult)
def import_experiment(request: ImportRequest) -> ExperimentResult:
    """Nhập thủ công một cặp kết quả M1/M2."""
    try:
        request.evaluation.to_public()
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return service.analyze(request.encoding, request.evaluation).to_public()


@router.get("/export-csv", response_class=FileResponse)
def export_csv() -> FileResponse:
    """Xuất toàn bộ kết quả ra results/final_report.csv."""
    path = export.export_csv(repository.list_experiments(), REPORT_CSV_PATH)
    return FileResponse(path, media_type="text/csv", filename=path.name)
