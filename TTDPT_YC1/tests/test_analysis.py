"""TV3. Các test "chưa sẵn sàng" được thay bằng test thật khi cài đặt xong."""

import pytest
from pydantic import ValidationError

from backend.analysis.service import analyze
from backend.models import ImportRequest


def test_mismatched_experiment_id_is_rejected(encoding_result, evaluation_result):
    other = evaluation_result.model_copy(update={"experiment_id": "exp-002"})
    with pytest.raises(ValidationError):
        ImportRequest(encoding=encoding_result, evaluation=other)


def test_analyze_stub_reports_not_ready(encoding_result, evaluation_result):
    with pytest.raises(NotImplementedError):
        analyze(encoding_result, evaluation_result)


@pytest.mark.parametrize("url", ["/api/experiments", "/api/export-csv"])
def test_get_apis_return_501(client, url):
    assert client.get(url).status_code == 501


def test_import_returns_501(client, encoding_result, evaluation_result):
    body = {
        "encoding": encoding_result.model_dump(),
        "evaluation": evaluation_result.model_dump(),
    }
    assert client.post("/api/experiments/import", json=body).status_code == 501
