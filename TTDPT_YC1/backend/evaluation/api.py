"""TV2: REST API đánh giá chất lượng."""

from fastapi import APIRouter, HTTPException

from backend.config import resolve_data_path
from backend.evaluation import service
from backend.models import EncodingResult, EvaluationResult

router = APIRouter(prefix="/api", tags=["evaluation"])


@router.post("/evaluate", response_model=EvaluationResult)
def evaluate_video(encoding_result: EncodingResult) -> EvaluationResult:
    """Đánh giá một cặp video tham chiếu / MPEG-1."""
    # Đường dẫn đến từ trình duyệt nên phải kiểm tra trước khi dùng.
    try:
        resolve_data_path(encoding_result.reference_path)
        resolve_data_path(encoding_result.encoded_path)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    # TODO(TV2): bổ sung cách nhận cặp video nhập thủ công.
    return service.evaluate(encoding_result).to_public()
