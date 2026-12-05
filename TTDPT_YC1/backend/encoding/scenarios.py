"""TV1: các kịch bản khảo sát tham số."""

from backend.models import EncodingConfig


def default_scenarios() -> list[EncodingConfig]:
    """Danh sách kịch bản mẫu thay đổi GOP, B-frame, Qscale, MB decision, bitrate.

    Qscale và bitrate mục tiêu là hai chế độ khảo sát riêng.
    """
    return [
        # Nhóm 1: Khảo sát Qscale (VBR)
        EncodingConfig(gop_size=12, b_frames=2, mbd=0, rate_control="qscale", qscale=2),
        EncodingConfig(gop_size=12, b_frames=2, mbd=0, rate_control="qscale", qscale=8),
        EncodingConfig(gop_size=12, b_frames=2, mbd=0, rate_control="qscale", qscale=20),
        # Nhóm 2: Khảo sát cấu trúc GOP & B-frame
        EncodingConfig(gop_size=1, b_frames=0, mbd=0, rate_control="qscale", qscale=8),
        EncodingConfig(gop_size=30, b_frames=2, mbd=0, rate_control="qscale", qscale=8),
        # Nhóm 3: Khảo sát thuật toán quyết định Macroblock (mbd: 0=simple, 1=bits, 2=rd)
        EncodingConfig(gop_size=12, b_frames=2, mbd=2, rate_control="qscale", qscale=8),
        # Nhóm 4: Khảo sát Bitrate mục tiêu (CBR/ABR)
        EncodingConfig(gop_size=12, b_frames=2, mbd=1, rate_control="bitrate", bitrate_kbps=500),
        EncodingConfig(gop_size=12, b_frames=2, mbd=1, rate_control="bitrate", bitrate_kbps=1500),
    ]