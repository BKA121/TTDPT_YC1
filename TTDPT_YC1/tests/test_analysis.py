"""TV3: kiểm thử module phân tích (SQLite và CSV dùng thư mục tạm)."""

import csv

import pytest
from pydantic import ValidationError

from backend import config
from backend.analysis import compression, export, repository, statistics
from backend.analysis.service import analyze
from backend.models import ImportRequest


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "experiments.db")
    monkeypatch.setattr(config, "REPORT_CSV_PATH", tmp_path / "final_report.csv")


def make(experiment_result, experiment_id, *, qscale, ratio, psnr, video_id="video-001"):
    """Bản sao experiment_result với tham số khác (dùng cho test thống kê)."""
    params = experiment_result.encoding.params.model_copy(update={"qscale": qscale})
    encoding = experiment_result.encoding.model_copy(
        update={
            "experiment_id": experiment_id,
            "video_id": video_id,
            "params": params,
            "compression_ratio": ratio,
        }
    )
    evaluation = experiment_result.evaluation.model_copy(
        update={"experiment_id": experiment_id, "psnr_db": psnr}
    )
    return experiment_result.model_copy(
        update={"experiment_id": experiment_id, "encoding": encoding, "evaluation": evaluation}
    )


# --- compression ---


def test_saving_percent():
    assert compression.saving_percent(1000, 50) == 95.0
    assert compression.saving_percent(1000, 1500) == -50.0


def test_actual_bitrate_kbps():
    # 1 250 000 byte trong 10 s = 1000 kbit/s
    assert compression.actual_bitrate_kbps(1_250_000, 10.0) == 1000.0


@pytest.mark.parametrize("args", [(0, 10), (10, 0), (-1, 10)])
def test_saving_percent_rejects_invalid(args):
    with pytest.raises(ValueError):
        compression.saving_percent(*args)


def test_bitrate_rejects_invalid_duration():
    with pytest.raises(ValueError):
        compression.actual_bitrate_kbps(100, 0)


# --- analyze + repository ---


def test_analyze_computes_and_saves(encoding_result, evaluation_result):
    result = analyze(encoding_result, evaluation_result)
    assert result.experiment_id == "exp-001"
    assert result.saving_percent == pytest.approx(95.0)
    assert result.actual_bitrate_kbps == pytest.approx(1520.64)
    assert repository.list_experiments() == [result]


def test_analyze_rejects_duplicate(encoding_result, evaluation_result):
    analyze(encoding_result, evaluation_result)
    with pytest.raises(repository.DuplicateExperimentError):
        analyze(encoding_result, evaluation_result)
    assert len(repository.list_experiments()) == 1


def test_analyze_rejects_mismatched_ids(encoding_result, evaluation_result):
    other = evaluation_result.model_copy(update={"experiment_id": "exp-002"})
    with pytest.raises(ValueError):
        analyze(encoding_result, other)
    assert repository.list_experiments() == []


def test_analyze_rejects_missing_data(encoding_result):
    with pytest.raises(ValueError):
        analyze(encoding_result, None)


def test_list_experiments_filters(experiment_result):
    repository.save_experiment(make(experiment_result, "a1", qscale=2, ratio=10, psnr=40))
    repository.save_experiment(make(experiment_result, "b1", qscale=2, ratio=10, psnr=40, video_id="video-002"))
    bitrate_params = experiment_result.encoding.params.model_copy(
        update={"rate_control": "bitrate", "qscale": None, "bitrate_kbps": 800}
    )
    bitrate = make(experiment_result, "c1", qscale=2, ratio=10, psnr=40)
    bitrate = bitrate.model_copy(
        update={"encoding": bitrate.encoding.model_copy(update={"params": bitrate_params})}
    )
    repository.save_experiment(bitrate)

    assert [r.experiment_id for r in repository.list_experiments()] == ["a1", "b1", "c1"]
    assert [r.experiment_id for r in repository.list_experiments(video_id="video-002")] == ["b1"]
    assert [r.experiment_id for r in repository.list_experiments(rate_control="bitrate")] == ["c1"]
    assert repository.list_experiments(video_id="video-001", rate_control="bitrate")[0].experiment_id == "c1"


# --- statistics ---


def test_compare_configs_groups_and_sorts(experiment_result):
    results = [
        make(experiment_result, "a", qscale=20, ratio=40, psnr=28),
        make(experiment_result, "b", qscale=5, ratio=15, psnr=36),
        make(experiment_result, "c", qscale=5, ratio=15, psnr=36, video_id="video-002"),
    ]
    groups = statistics.compare_configs(results)
    assert [[r.experiment_id for r in g] for g in groups] == [["b", "a"], ["c"]]


def test_find_balanced_config(experiment_result):
    results = [
        make(experiment_result, "q2", qscale=2, ratio=8, psnr=44),
        make(experiment_result, "q10", qscale=10, ratio=25, psnr=33),
        make(experiment_result, "q20", qscale=20, ratio=45, psnr=27),
    ]
    assert statistics.find_balanced_config(results).experiment_id == "q10"
    assert statistics.find_balanced_config(results, min_psnr_db=45) is None
    assert statistics.find_balanced_config([]) is None


# --- export ---


def test_export_csv(tmp_path, experiment_result):
    path = export.export_csv([experiment_result], tmp_path / "out" / "report.csv")
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 1
    assert rows[0]["experiment_id"] == "exp-001"
    assert rows[0]["qscale"] == "5"
    assert rows[0]["bitrate_kbps"] == ""
    assert float(rows[0]["psnr_db"]) == 34.2


# --- API ---


def import_body(encoding_result, evaluation_result):
    return {
        "encoding": encoding_result.model_dump(),
        "evaluation": evaluation_result.model_dump(),
    }


def test_mismatched_experiment_id_is_rejected(encoding_result, evaluation_result):
    other = evaluation_result.model_copy(update={"experiment_id": "exp-002"})
    with pytest.raises(ValidationError):
        ImportRequest(encoding=encoding_result, evaluation=other)


def test_api_import_list_analysis_export(client, encoding_result, evaluation_result):
    assert client.get("/api/experiments").json() == []

    body = import_body(encoding_result, evaluation_result)
    response = client.post("/api/experiments/import", json=body)
    assert response.status_code == 200
    assert response.json()["evaluation"]["preview_path"] == "/media/preview/exp-001.mp4"

    assert client.post("/api/experiments/import", json=body).status_code == 409

    listed = client.get("/api/experiments", params={"video_id": "video-001"}).json()
    assert [item["experiment_id"] for item in listed] == ["exp-001"]
    assert client.get("/api/experiments", params={"rate_control": "bitrate"}).json() == []

    groups = client.get("/api/experiments/analysis").json()
    assert len(groups) == 1 and groups[0]["balanced"]["experiment_id"] == "exp-001"

    export_response = client.get("/api/export-csv")
    assert export_response.status_code == 200
    assert export_response.headers["content-type"].startswith("text/csv")
    assert "exp-001" in export_response.content.decode("utf-8-sig")


def test_api_import_rejects_path_outside_data(client, encoding_result, evaluation_result):
    bad = evaluation_result.model_copy(update={"preview_path": "../secret.mp4"})
    response = client.post("/api/experiments/import", json=import_body(encoding_result, bad))
    assert response.status_code == 400


def test_api_import_rejects_unknown_field(client, encoding_result, evaluation_result):
    body = import_body(encoding_result, evaluation_result)
    body["extra"] = 1
    assert client.post("/api/experiments/import", json=body).status_code == 422
