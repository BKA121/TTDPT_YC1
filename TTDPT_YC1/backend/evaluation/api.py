"""TV2: REST API đánh giá chất lượng."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict

from fastapi import APIRouter, HTTPException

from backend.config import resolve_data_path
from backend.evaluation import service
from backend.models import EncodingResult, EvaluationResult, Identifier, StrictModel

router = APIRouter(prefix="/api", tags=["evaluation"])


class PairInfo(StrictModel):
    experiment_id: Identifier
    reference_path: str
    encoded_path: str


class PairRequest(StrictModel):
    experiment_id: Identifier


@contextmanager
def _http_errors() -> Iterator[None]:
    """Đổi lỗi của service thành mã HTTP."""
    try:
        yield
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@router.post("/evaluate", response_model=EvaluationResult)
def evaluate_video(encoding_result: EncodingResult) -> EvaluationResult:
    """Đánh giá kết quả vừa mã hóa."""
    with _http_errors():
        # Đường dẫn đến từ trình duyệt nên phải kiểm tra trước khi dùng.
        resolve_data_path(encoding_result.reference_path)
        resolve_data_path(encoding_result.encoded_path)
        return service.evaluate(encoding_result).to_public()


@router.get("/evaluate/pairs", response_model=list[PairInfo])
def get_pairs() -> list[PairInfo]:
    """Danh sách cặp video đã mã hóa để chọn thủ công."""
    return [PairInfo(**asdict(pair)) for pair in service.list_pairs()]


@router.post("/evaluate/pair", response_model=EvaluationResult)
def evaluate_selected_pair(request: PairRequest) -> EvaluationResult:
    """Đánh giá một cặp chọn thủ công."""
    with _http_errors():
        return service.evaluate_pair(request.experiment_id).to_public()
