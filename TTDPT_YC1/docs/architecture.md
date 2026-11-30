# Kiến trúc

```mermaid
flowchart TD
    U[Người dùng] --> F[Frontend chung]
    F <-->|JSON qua REST API| A[FastAPI]
    A <--> O[Bộ điều phối]
    O -->|Video path + EncodingConfig| M1[M1: Mã hóa]
    M1 -->|EncodingResult| O
    O -->|EncodingResult| M2[M2: Đánh giá]
    M2 -->|EvaluationResult| O
    O -->|EncodingResult + EvaluationResult| M3[M3: Phân tích]
    M3 -->|ExperimentResult| O
    M3 --> S[(SQLite / CSV)]
```

## Quy ước

- JSON chỉ dùng giữa Frontend và Backend. Upload dùng `multipart/form-data`; video và CSV trả
  về dạng file qua HTTP.
- Trong Backend, các module truyền Pydantic object qua lời gọi hàm, không gọi HTTP nội bộ,
  không dùng file JSON trung gian.
- Module chỉ giao tiếp qua `service.py`; không gọi hàm nội bộ của nhau.
- Object chứa đường dẫn, không chứa dữ liệu video hay file handle đang mở.
- Một bước lỗi thì trả trạng thái lỗi, không ghi kết quả hoàn chỉnh giả.
- Frontend: các file JS của module không import nhau, trao đổi qua `app.emit()` / `app.on()`
  (`encoding:done`, `evaluation:done`).

## Lưu trữ

| Thư mục / file | Phụ trách | Công khai qua URL |
|---|---|---|
| `data/samples/` | Chung | Không |
| `data/raw/` | TV1 | Không |
| `data/reference/` | TV1 | Không |
| `data/encoded/` | TV1 | `/media/encoded/` |
| `data/preview/` | TV2 | `/media/preview/` |
| `results/experiments.db` | TV3 | Không |
| `results/final_report.csv` | TV3 | Qua `GET /api/export-csv` |

## Lưu ý kỹ thuật

- Tỷ số nén = dung lượng pixel video tham chiếu chưa nén / dung lượng MPEG-1. Không lấy dung
  lượng MP4 nguồn làm dung lượng chưa nén.
- Qscale và bitrate mục tiêu là hai chế độ khảo sát riêng; kích thước MB/Block giữ đúng chuẩn
  MPEG-1.
- PSNR/SSIM đo trên MPEG-1 đã giải mã; preview MP4 chỉ để hiển thị.
