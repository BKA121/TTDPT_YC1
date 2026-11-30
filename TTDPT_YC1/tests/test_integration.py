"""Cả nhóm: kiểm thử ghép nối."""

from pathlib import Path

import pytest

from backend import orchestrator


def test_orchestrator_calls_modules_in_order(
    monkeypatch, encoding_config, encoding_result, evaluation_result, experiment_result
):
    calls = []

    def fake_encode(video_path, config):
        calls.append("encode")
        return encoding_result

    def fake_evaluate(result):
        calls.append("evaluate")
        assert result is encoding_result
        return evaluation_result

    def fake_analyze(encoding, evaluation):
        calls.append("analyze")
        assert (encoding, evaluation) == (encoding_result, evaluation_result)
        return experiment_result

    monkeypatch.setattr(orchestrator, "encode", fake_encode)
    monkeypatch.setattr(orchestrator, "evaluate", fake_evaluate)
    monkeypatch.setattr(orchestrator, "analyze", fake_analyze)

    result = orchestrator.run_experiment(Path("video.mp4"), encoding_config)

    assert result is experiment_result
    assert calls == ["encode", "evaluate", "analyze"]


def test_run_unknown_video_returns_404(client, encoding_config):
    body = {"video_id": "khong-ton-tai", "scenarios": [encoding_config.model_dump()]}
    assert client.post("/api/experiments/run", json=body).status_code == 404


@pytest.mark.parametrize(
    "url",
    [
        "/",
        "/sections/encoding.html",
        "/sections/evaluation.html",
        "/sections/analysis.html",
        "/css/common.css",
    ],
)
def test_frontend_is_served(client, url):
    assert client.get(url).status_code == 200


def test_javascript_mime_type(client):
    response = client.get("/js/main.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
