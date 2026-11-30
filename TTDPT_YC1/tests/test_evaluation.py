"""TV2. Các test "chưa sẵn sàng" được thay bằng test thật khi cài đặt xong."""

import pytest
from pydantic import ValidationError

from backend.evaluation.service import evaluate
from backend.models import EvaluationResult


def test_ssim_out_of_range_is_rejected(evaluation_result):
    data = evaluation_result.model_dump() | {"ssim": 1.5}
    with pytest.raises(ValidationError):
        EvaluationResult(**data)


def test_public_result_uses_media_urls(evaluation_result):
    public = evaluation_result.to_public()
    assert public.preview_path == "/media/preview/exp-001.mp4"
    assert public.reference_preview_path == "/media/preview/exp-001_reference.mp4"


def test_evaluate_stub_reports_not_ready(encoding_result):
    with pytest.raises(NotImplementedError):
        evaluate(encoding_result)


def test_evaluate_api_returns_501(client, encoding_result):
    response = client.post("/api/evaluate", json=encoding_result.model_dump())
    assert response.status_code == 501


@pytest.mark.parametrize("path", ["../secret.mpg", "backend/main.py", "C:/Windows/win.ini"])
def test_evaluate_rejects_paths_outside_data(client, encoding_result, path):
    body = encoding_result.model_dump() | {"encoded_path": path}
    assert client.post("/api/evaluate", json=body).status_code == 400
