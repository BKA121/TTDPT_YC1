"""TV3: bitrate thực tế và tỷ lệ tiết kiệm dung lượng."""


def saving_percent(raw_size_bytes: int, encoded_size_bytes: int) -> float:
    """Tỷ lệ dung lượng tiết kiệm so với video chưa nén (%). Âm nếu file nén lớn hơn."""
    if raw_size_bytes <= 0 or encoded_size_bytes <= 0:
        raise ValueError("Dung lượng phải lớn hơn 0.")
    return round((1 - encoded_size_bytes / raw_size_bytes) * 100, 4)


def actual_bitrate_kbps(encoded_size_bytes: int, duration_sec: float) -> float:
    """Bitrate thực tế của file MPEG-1 (kbit/s, 1 kbit = 1000 bit)."""
    if encoded_size_bytes <= 0 or duration_sec <= 0:
        raise ValueError("Dung lượng và thời lượng phải lớn hơn 0.")
    return round(encoded_size_bytes * 8 / duration_sec / 1000, 4)
