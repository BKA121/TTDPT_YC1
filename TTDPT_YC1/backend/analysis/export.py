"""TV3: xuất báo cáo CSV."""

from pathlib import Path

from backend.models import ExperimentResult


def export_csv(results: list[ExperimentResult], output_path: Path) -> Path:
    """Ghi danh sách kết quả ra CSV và trả về đường dẫn file."""
    raise NotImplementedError("Chức năng xuất CSV (TV3) chưa sẵn sàng.")
