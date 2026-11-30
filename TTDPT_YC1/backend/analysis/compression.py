"""TV3: bitrate thực tế và tỷ lệ tiết kiệm dung lượng."""


def saving_percent(raw_size_bytes: int, encoded_size_bytes: int) -> float:
    """Tỷ lệ dung lượng tiết kiệm so với video chưa nén (%)."""
    raise NotImplementedError("Chưa cài đặt saving_percent() (TV3).")


def actual_bitrate_kbps(encoded_size_bytes: int, duration_sec: float) -> float:
    """Bitrate thực tế của file MPEG-1 (kbit/s)."""
    raise NotImplementedError("Chưa cài đặt actual_bitrate_kbps() (TV3).")
