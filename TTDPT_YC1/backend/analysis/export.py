"""TV3: xuất báo cáo CSV."""

import csv
from pathlib import Path

from backend.models import ExperimentResult

COLUMNS = [
    "experiment_id", "video_id", "rate_control", "gop_size", "b_frames", "mbd",
    "qscale", "bitrate_kbps", "raw_size_bytes", "encoded_size_bytes",
    "compression_ratio", "saving_percent", "actual_bitrate_kbps",
    "encode_time_sec", "psnr_db", "ssim",
]


def _row(result: ExperimentResult) -> list:
    encoding, params = result.encoding, result.encoding.params
    return [
        result.experiment_id, encoding.video_id, params.rate_control, params.gop_size,
        params.b_frames, params.mbd,
        "" if params.qscale is None else params.qscale,
        "" if params.bitrate_kbps is None else params.bitrate_kbps,
        encoding.raw_size_bytes, encoding.encoded_size_bytes,
        encoding.compression_ratio, result.saving_percent, result.actual_bitrate_kbps,
        encoding.encode_time_sec, result.evaluation.psnr_db, result.evaluation.ssim,
    ]


def export_csv(results: list[ExperimentResult], output_path: Path) -> Path:
    """Ghi danh sách kết quả ra CSV (UTF-8 BOM để Excel đọc được) và trả về đường dẫn."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows(_row(result) for result in results)
    return output_path
