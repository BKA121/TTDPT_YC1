# Hợp đồng API và hàm công khai

Định nghĩa chính thức nằm ở [`backend/models.py`](../backend/models.py).

## Hàm công khai

| Hàm | File | Phụ trách |
|---|---|---|
| `encode(video_path: Path, config: EncodingConfig) -> EncodingResult` | `backend/encoding/service.py` | TV1 |
| `evaluate(encoding_result: EncodingResult) -> EvaluationResult` | `backend/evaluation/service.py` | TV2 |
| `analyze(encoding_result, evaluation_result) -> ExperimentResult` | `backend/analysis/service.py` | TV3 |
| `run_experiment(video_path, config) -> ExperimentResult` | `backend/orchestrator.py` | Chung |

## REST API

| Phương thức và đường dẫn | Request | Response | Phụ trách |
|---|---|---|---|
| `POST /api/upload` | multipart, trường `file` | `UploadResponse` | TV1 |
| `POST /api/encode` | `EncodeRequest` | `EncodingResult` | TV1 |
| `POST /api/evaluate` | `EncodingResult` | `EvaluationResult` (đường dẫn là URL media) | TV2 |
| `GET /api/experiments?video_id=&rate_control=` | – | `list[ExperimentResult]` | TV3 |
| `POST /api/experiments/import` | `ImportRequest` | `ExperimentResult` | TV3 |
| `GET /api/export-csv` | – | file CSV | TV3 |
| `POST /api/experiments/run` | `RunRequest` | `list[ExperimentResult]` | Chung |

Mã lỗi: `400` đường dẫn không hợp lệ, `404` không tìm thấy video, `422` dữ liệu sai hợp đồng,
`501` chức năng chưa sẵn sàng (`{"status": "not_ready", "detail": "..."}`).

## Kiểu dữ liệu và đơn vị

- Mã (`video_id`, `experiment_id`): 1–64 ký tự `A-Z a-z 0-9 _ -`.
- Dung lượng: byte. Thời gian: giây. Bitrate: kbit/s (1 kbit = 1000 bit).
- Đường dẫn trong object: tương đối so với gốc project, ví dụ `data/encoded/exp-001.mpg`.
- Video tải lên lưu thành `data/raw/<video_id>.<đuôi>`; đuôi hợp lệ: `.mp4 .avi .mov .mkv .y4m`.

## Đề xuất cần cả nhóm thống nhất

Những điểm sau không có (hoặc chưa rõ) trong kế hoạch, khung code đang tạm chọn:

1. Giới hạn tham số: GOP 1–600, B-frame 0–16, Qscale 1–31, `mbd` 0–2.
2. `ExperimentResult` lồng hai object: `encoding` và `evaluation`.
3. `POST /api/experiments/import` cho yêu cầu "giao diện nhập kết quả".
4. `psnr_db` phải hữu hạn: cần quy ước khi hai video giống hệt nhau (PSNR vô cùng).
5. `EncodingResult` trả về trình duyệt giữ đường dẫn tương đối (để gửi lại cho
   `/api/evaluate`); chỉ đường dẫn preview được đổi thành URL media.
6. `/api/experiments/import` nhận đường dẫn nội bộ (`data/preview/...`), không nhận URL media.
7. Định dạng video tham chiếu (khung code ví dụ dùng `.y4m`) và định dạng file MPEG-1
   (`.mpg` hay `.m1v`).
8. Cách `/api/evaluate` nhận cặp video nhập thủ công.
