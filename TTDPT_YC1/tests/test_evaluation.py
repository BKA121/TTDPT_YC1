"""TV2: kiểm thử giải mã, PSNR/SSIM, preview và API đánh giá.

Dùng video giả rất nhỏ tạo bằng FFmpeg trong thư mục tạm, không đụng tới data/ thật.
"""

import re
import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

import backend.encoding.preprocess as preprocess_module
import backend.encoding.service as encoding_service
from backend import config
from backend.evaluation import service
from backend.evaluation.decoder import decode_frames, read_video_info
from backend.evaluation.metrics import MAX_PSNR_DB, compute_psnr_ssim
from backend.models import EncodingResult, EvaluationResult

RATE = "30000/1001"


def run_ffmpeg(*arguments: str) -> str:
    process = subprocess.run(
        [config.FFMPEG_BIN, "-nostdin", "-y", *arguments], capture_output=True, text=True
    )
    assert process.returncode == 0, process.stderr
    return process.stderr


@pytest.fixture
def data_root(tmp_path: Path, monkeypatch) -> Path:
    """Chuyển data/ sang thư mục tạm."""
    root = tmp_path.resolve()
    directories = {name: root / "data" / name for name in ("reference", "encoded", "preview")}
    for directory in directories.values():
        directory.mkdir(parents=True)
    monkeypatch.setattr(config, "PROJECT_ROOT", root)
    monkeypatch.setattr(config, "DATA_DIR", root / "data")
    monkeypatch.setattr(config, "REFERENCE_DIR", directories["reference"])
    monkeypatch.setattr(config, "ENCODED_DIR", directories["encoded"])
    monkeypatch.setattr(config, "PREVIEW_DIR", directories["preview"])
    monkeypatch.setitem(config.MEDIA_DIRS, "encoded", directories["encoded"])
    monkeypatch.setitem(config.MEDIA_DIRS, "preview", directories["preview"])
    monkeypatch.setattr(preprocess_module, "REFERENCE_DIR", directories["reference"])
    monkeypatch.setattr(encoding_service, "ENCODED_DIR", directories["encoded"])
    return root


def make_reference(root: Path, name: str, size: str = "160x128", rate: str = RATE) -> Path:
    path = root / "data" / "reference" / f"{name}.y4m"
    run_ffmpeg(
        "-f", "lavfi", "-i", f"testsrc2=duration=1:size={size}:rate={rate}",
        "-pix_fmt", "yuv420p", str(path),
    )
    return path


def make_encoded(root: Path, reference: Path, name: str, qscale: int = 5, *extra: str) -> Path:
    path = root / "data" / "encoded" / f"{name}.mpg"
    run_ffmpeg(
        "-i", str(reference), "-c:v", "mpeg1video", "-g", "12", "-bf", "2",
        "-q:v", str(qscale), *extra, "-f", "mpeg1video", str(path),
    )
    return path


def make_result(base: EncodingResult, experiment_id: str) -> EncodingResult:
    return base.model_copy(
        update={
            "experiment_id": experiment_id,
            "reference_path": f"data/reference/{experiment_id}.y4m",
            "encoded_path": f"data/encoded/{experiment_id}.mpg",
        }
    )


def count_frames(path: Path) -> int:
    return sum(1 for _ in decode_frames(path))


def test_ssim_out_of_range_is_rejected(evaluation_result):
    data = evaluation_result.model_dump() | {"ssim": 1.5}
    with pytest.raises(ValidationError):
        EvaluationResult(**data)


def test_public_result_uses_media_urls(evaluation_result):
    public = evaluation_result.to_public()
    assert public.preview_path == "/media/preview/exp-001.mp4"
    assert public.reference_preview_path == "/media/preview/exp-001_reference.mp4"


def test_identical_videos(data_root):
    reference = make_reference(data_root, "same")
    assert compute_psnr_ssim(reference, reference) == (MAX_PSNR_DB, 1.0)


def test_lower_qscale_gives_better_quality(data_root):
    reference = make_reference(data_root, "q")
    good = compute_psnr_ssim(reference, make_encoded(data_root, reference, "good", qscale=2))
    bad = compute_psnr_ssim(reference, make_encoded(data_root, reference, "bad", qscale=31))
    assert good[0] > bad[0]
    assert good[1] > bad[1]


def test_psnr_matches_ffmpeg(data_root):
    reference = make_reference(data_root, "check")
    encoded = make_encoded(data_root, reference, "check", qscale=8)
    log = run_ffmpeg(
        "-r", RATE, "-i", str(encoded), "-r", RATE, "-i", str(reference),
        "-lavfi", "psnr", "-f", "null", "-",
    )
    expected = float(re.search(r"PSNR y:([\d.]+)", log).group(1))
    assert compute_psnr_ssim(reference, encoded)[0] == pytest.approx(expected, abs=0.05)


def test_frame_count_mismatch_is_rejected(data_root):
    reference = make_reference(data_root, "short")
    encoded = make_encoded(data_root, reference, "short", 5, "-frames:v", "20")
    with pytest.raises(ValueError, match="Lệch số khung"):
        compute_psnr_ssim(reference, encoded)


def test_resolution_mismatch_is_rejected(data_root):
    reference = make_reference(data_root, "big")
    other = make_reference(data_root, "small", size="128x96")
    with pytest.raises(ValueError, match="độ phân giải"):
        compute_psnr_ssim(reference, make_encoded(data_root, other, "small"))


def test_unsupported_reference_fps_is_rejected(data_root):
    reference = make_reference(data_root, "odd", rate="2912/100")
    with pytest.raises(ValueError, match="mã hóa lại"):
        compute_psnr_ssim(reference, make_encoded(data_root, make_reference(data_root, "ok"), "odd"))


def test_evaluate_creates_previews(data_root, encoding_result):
    reference = make_reference(data_root, "exp-eval")
    make_encoded(data_root, reference, "exp-eval")

    result = service.evaluate(make_result(encoding_result, "exp-eval"))

    assert result.experiment_id == "exp-eval"
    assert result.preview_path == "data/preview/exp-eval.mp4"
    assert result.reference_preview_path == "data/preview/exp-eval_reference.mp4"
    previews = [data_root / result.preview_path, data_root / result.reference_preview_path]
    for preview in previews:
        assert read_video_info(preview).frame_rate == RATE
        assert count_frames(preview) == count_frames(reference)
    assert len(list((data_root / "data" / "preview").iterdir())) == 2  # không còn file tạm


def test_pair_api(data_root, client):
    reference = make_reference(data_root, "exp-pair")
    make_encoded(data_root, reference, "exp-pair")
    make_reference(data_root, "chi-co-tham-chieu")  # thiếu file .mpg nên không thành cặp

    pairs = client.get("/api/evaluate/pairs").json()
    assert [pair["experiment_id"] for pair in pairs] == ["exp-pair"]

    response = client.post("/api/evaluate/pair", json={"experiment_id": "exp-pair"})
    assert response.status_code == 200, response.text
    assert response.json()["preview_path"] == "/media/preview/exp-pair.mp4"

    missing = client.post("/api/evaluate/pair", json={"experiment_id": "khong-co"})
    assert missing.status_code == 404
    unsafe = client.post("/api/evaluate/pair", json={"experiment_id": "../secret"})
    assert unsafe.status_code == 422


def test_evaluate_api_missing_files_returns_404(data_root, client, encoding_result):
    response = client.post("/api/evaluate", json=encoding_result.model_dump())
    assert response.status_code == 404


@pytest.mark.parametrize("path", ["../secret.mpg", "backend/main.py", "C:/Windows/win.ini"])
def test_evaluate_rejects_paths_outside_data(client, encoding_result, path):
    body = encoding_result.model_dump() | {"encoded_path": path}
    assert client.post("/api/evaluate", json=body).status_code == 400


@pytest.mark.parametrize("source_rate", ["2912/100", "15", "25"])
def test_encode_then_evaluate(data_root, encoding_config, source_rate):
    """Ghép M1 → M2 qua hàm công khai: fps nào cũng không được lệch khung."""
    source = data_root / "source.mp4"
    run_ffmpeg(
        "-f", "lavfi", "-i", f"testsrc2=duration=3:size=160x128:rate={source_rate}",
        "-pix_fmt", "yuv420p", str(source),
    )

    encoding = encoding_service.encode(source, encoding_config)
    result = service.evaluate(encoding)

    assert result.experiment_id == encoding.experiment_id
    assert result.psnr_db > 20
    assert count_frames(data_root / encoding.reference_path) == count_frames(
        data_root / encoding.encoded_path
    )
