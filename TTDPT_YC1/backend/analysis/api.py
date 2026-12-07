"""TV3: REST API lịch sử thực nghiệm, nhập kết quả và xuất CSV."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend import config
from backend.analysis import export, repository, service, statistics
from backend.models import ExperimentResult, ImportRequest, RateControl, StrictModel

router = APIRouter(prefix="/api", tags=["analysis"])


class ConfigGroup(StrictModel):
    video_id: str
    rate_control: RateControl
    experiments: list[ExperimentResult]
    balanced: ExperimentResult | None


@router.get("/experiments", response_model=list[ExperimentResult])
def get_experiments(
    video_id: str | None = None, rate_control: RateControl | None = None
) -> list[ExperimentResult]:
    """Lịch sử thực nghiệm, lọc theo video và chế độ điều khiển tốc độ."""
    results = repository.list_experiments(video_id=video_id, rate_control=rate_control)
    return [result.to_public() for result in results]


@router.get("/experiments/analysis", response_model=list[ConfigGroup])
def get_analysis(
    video_id: str | None = None, rate_control: RateControl | None = None
) -> list[ConfigGroup]:
    """Nhóm thực nghiệm cùng điều kiện kèm cấu hình cân bằng chất lượng/dung lượng."""
    groups = statistics.compare_configs(
        repository.list_experiments(video_id=video_id, rate_control=rate_control)
    )
    output = []
    for group in groups:
        balanced = statistics.find_balanced_config(group)
        output.append(
            ConfigGroup(
                video_id=group[0].encoding.video_id,
                rate_control=group[0].encoding.params.rate_control,
                experiments=[item.to_public() for item in group],
                balanced=balanced.to_public() if balanced else None,
            )
        )
    return output


@router.post("/experiments/import", response_model=ExperimentResult)
def import_experiment(request: ImportRequest) -> ExperimentResult:
    """Nhập thủ công một cặp kết quả M1/M2."""
    try:
        request.evaluation.to_public()
        result = service.analyze(request.encoding, request.evaluation)
    except repository.DuplicateExperimentError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return result.to_public()


@router.get("/export-csv", response_class=FileResponse)
def export_csv() -> FileResponse:
    """Xuất toàn bộ kết quả ra results/final_report.csv."""
    path = export.export_csv(repository.list_experiments(), config.REPORT_CSV_PATH)
    return FileResponse(path, media_type="text/csv", filename=path.name)
