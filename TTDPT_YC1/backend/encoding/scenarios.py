"""TV1: các kịch bản khảo sát tham số."""

from backend.models import EncodingConfig


def default_scenarios() -> list[EncodingConfig]:
    """Danh sách kịch bản mẫu thay đổi GOP, B-frame, Qscale, MB decision, bitrate.

    Qscale và bitrate mục tiêu là hai chế độ khảo sát riêng.
    """
    raise NotImplementedError("Chưa cài đặt default_scenarios() (TV1).")
