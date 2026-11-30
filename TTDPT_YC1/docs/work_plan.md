# Kế hoạch phân công – Yêu cầu 1 (TTDPT)

**Mục tiêu:** Thay đổi tham số mã hóa MPEG-1, khảo sát tỷ số nén và độ tổn hao. Dựa trên sơ đồ Web Studio – FastAPI – Local Storage, chia công việc theo chức năng thay vì tách riêng frontend/backend. Mỗi thành viên phụ trách cả giao diện, API và core của mình.

## 1. Thành viên 1 – Nhập video và thực nghiệm mã hóa MPEG-1

- **Giao diện:** Kéo thả/chọn video, xem thông tin nguồn, chỉnh GOP, B-frame, Qscale, MB decision, bitrate; chạy một hoặc nhiều kịch bản và theo dõi trạng thái.
- **Backend/Core:** Xây dựng `POST /api/upload`, `POST /api/encode`; kiểm tra tham số, chuẩn hóa video tham chiếu, gọi FFmpeg (`mpeg1video`), đo dung lượng trước/sau nén và thời gian mã hóa; tính tỷ số nén.
- **Lưu trữ:** Quản lý video nguồn trong `data/raw/`, video tham chiếu trong `data/reference/` và file MPEG-1 trong `data/encoded/`.
- **Đầu ra:** Pydantic object `EncodingResult` chứa đường dẫn video tham chiếu/MPEG-1, mã thực nghiệm, cấu hình, dung lượng, tỷ số nén và thời gian mã hóa.
- **Kiểm thử độc lập:** Dùng video mẫu, chạy mã hóa qua giao diện và kiểm tra file đầu ra bằng FFprobe/VLC.

## 2. Thành viên 2 – Giải mã và đánh giá độ tổn hao

- **Giao diện:** Chọn cặp video cần đánh giá, phát video gốc và video tái tạo song song, đồng bộ phát/tua, hiển thị PSNR và SSIM.
- **Backend/Core:** Xây dựng `POST /api/evaluate`; giải mã MPEG-1 bằng FFmpeg, kiểm tra độ phân giải và đồng bộ khung hình; tính PSNR, SSIM bằng OpenCV/Scikit-image; tạo preview MP4 tương thích trình duyệt và phục vụ URL video.
- **Lưu trữ:** Quản lý preview trong `data/preview/` theo mã thực nghiệm.
- **Đầu vào/đầu ra:** Nhận `EncodingResult` từ bộ điều phối hoặc cặp video nhập thủ công; trả object `EvaluationResult` chứa mã thực nghiệm, PSNR, SSIM và đường dẫn preview.
- **Kiểm thử độc lập:** Tự tạo cặp video tham chiếu/MPEG-1 bằng FFmpeg, không cần chờ M1. Đo chất lượng trên MPEG-1 đã giải mã, không đo trên preview MP4.

## 3. Thành viên 3 – Tổng hợp, phân tích và báo cáo thực nghiệm

- **Giao diện:** Bảng số liệu, lịch sử thực nghiệm, bộ lọc theo video/tham số, biểu đồ tương tác (Chart.js hoặc Plotly), nút xuất CSV.
- **Backend/Core:** Xây dựng `GET /api/experiments`, `GET /api/export-csv` và giao diện nhập kết quả; ghép dữ liệu M1/M2 theo mã thực nghiệm, kiểm tra dữ liệu thiếu/trùng, tính tỷ lệ tiết kiệm dung lượng và bitrate thực tế, phân tích quan hệ tham số–tỷ số nén–PSNR/SSIM, so sánh các cấu hình cùng điều kiện và xác định cấu hình cân bằng theo tiêu chí chất lượng/dung lượng.
- **Lưu trữ:** Chịu trách nhiệm duy nhất lưu lịch sử vào `results/experiments.db` (SQLite) và xuất `results/final_report.csv`.
- **Đầu vào/đầu ra:** Nhận `EncodingResult` và `EvaluationResult`; trả object `ExperimentResult` chứa số liệu tổng hợp, phục vụ bảng, biểu đồ và xuất CSV.
- **Kiểm thử độc lập:** Dùng các Pydantic object mẫu theo hợp đồng chung để kiểm thử cả API, tính toán và giao diện mà không cần M1/M2.

## 4. Luồng dữ liệu và quy ước tích hợp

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

**Quy ước:** JSON chỉ dùng để trao đổi dữ liệu có cấu trúc giữa Frontend và Backend qua REST API. Upload video dùng `multipart/form-data`; phát/tải video và tải CSV dùng HTTP trả file. Bên trong Backend, các module chạy cùng tiến trình Python, truyền Pydantic object trực tiếp qua lời gọi hàm, không dùng HTTP nội bộ hoặc file JSON trung gian. Video lưu trên ổ cứng; object chứa đường dẫn, không chứa toàn bộ dữ liệu video hay file handle đang mở.

### Hợp đồng object dùng chung (`backend/models.py`)

| Object | Trường tối thiểu |
|---|---|
| `EncodingConfig` | `gop_size`, `b_frames`, `mbd`, `rate_control`, `qscale`, `bitrate_kbps` (chỉ một trong hai trường điều khiển tốc độ được sử dụng) |
| `EncodingResult` | `experiment_id`, `video_id`, `params: EncodingConfig`, `reference_path`, `encoded_path`, `raw_size_bytes`, `encoded_size_bytes`, `duration_sec`, `encode_time_sec`, `compression_ratio` |
| `EvaluationResult` | `experiment_id`, `psnr_db`, `ssim`, `preview_path`, `reference_preview_path` |
| `ExperimentResult` | Kết quả mã hóa và đánh giá cùng mã thực nghiệm, `saving_percent`, `actual_bitrate_kbps` |

Thống nhất kiểu dữ liệu, đơn vị, trường bắt buộc/tùy chọn và định dạng video trước khi lập trình. Đường dẫn nội bộ được chuyển thành URL media khi trả về trình duyệt; không công khai đường dẫn tuyệt đối trên máy.

### Giao diện hàm công khai

```python
# backend/orchestrator.py — minh họa hợp đồng, chưa phải mã triển khai
def run_experiment(video_path, config):
    encoding_result = encode(video_path, config)  # M1
    evaluation_result = evaluate(encoding_result)  # M2
    return analyze(encoding_result, evaluation_result)  # M3
```

`encode`, `evaluate`, `analyze` là các hàm công khai trong `service.py` của từng module. Bộ điều phối gọi chúng theo thứ tự và lặp lại cho từng kịch bản; các module không gọi hàm nội bộ của nhau. FastAPI cung cấp thêm `POST /api/experiments/run` cho luồng đầy đủ; các API riêng vẫn phục vụ kiểm thử độc lập. Khi một bước lỗi, trả trạng thái lỗi và không ghi kết quả hoàn chỉnh giả.

**Quy ước làm việc:** Cả nhóm dùng chung một frontend, một backend, thống nhất layout, models, giao diện hàm và video mẫu trước khi lập trình. Mỗi thành viên sở hữu các file chức năng của mình trong cả hai thư mục. M2 dùng cặp video và object mẫu, M3 dùng object mẫu Python; không cần chờ module khác. Cả nhóm thống nhất file dùng chung và kiểm thử tích hợp sau khi merge.

**Lưu ý kỹ thuật:** CR tính từ dung lượng pixel video tham chiếu chưa nén chia cho dung lượng MPEG-1; không lấy dung lượng MP4 nguồn làm dung lượng chưa nén. Qscale và bitrate mục tiêu là hai chế độ khảo sát riêng; kích thước MB/Block giữ đúng chuẩn MPEG-1. Preview MP4 chỉ phục vụ hiển thị, không đảm bảo bảo toàn tuyệt đối mọi sai lệch hình ảnh. Phân chia trên là đề xuất theo sơ đồ, bổ sung API đánh giá và cơ chế nhập kết quả để giảm phụ thuộc; chưa gán tên thành viên hay thời hạn.


## 5. Cấu trúc thư mục GitHub

```text
TTDPT_YC1/
├── frontend/
│   ├── index.html                 # Layout chung
│   ├── sections/
│   │   ├── encoding.html          # TV1: nhập video, cấu hình
│   │   ├── evaluation.html        # TV2: so sánh video
│   │   └── analysis.html          # TV3: bảng, biểu đồ
│   ├── css/
│   │   ├── common.css
│   │   ├── encoding.css           # TV1
│   │   ├── evaluation.css         # TV2
│   │   └── analysis.css           # TV3
│   └── js/
│       ├── main.js                # Nạp các section, điều phối UI
│       ├── encoding.js            # TV1
│       ├── evaluation.js          # TV2
│       └── analysis.js            # TV3
├── backend/
│   ├── __init__.py
│   ├── main.py                    # FastAPI, đăng ký router, phục vụ frontend
│   ├── config.py                  # Đường dẫn và cấu hình chung
│   ├── models.py                  # Pydantic object dùng chung
│   ├── orchestrator.py            # Điều phối M1 → M2 → M3
│   ├── encoding/                 # TV1
│   │   ├── __init__.py
│   │   ├── api.py
│   │   ├── service.py             # Hàm encode công khai
│   │   ├── preprocess.py
│   │   ├── encoder.py
│   │   └── scenarios.py
│   ├── evaluation/               # TV2
│   │   ├── __init__.py
│   │   ├── api.py
│   │   ├── service.py             # Hàm evaluate công khai
│   │   ├── decoder.py
│   │   ├── metrics.py
│   │   └── preview.py
│   └── analysis/                 # TV3
│       ├── __init__.py
│       ├── api.py
│       ├── service.py             # Hàm analyze công khai
│       ├── compression.py         # Bitrate, tiết kiệm dung lượng
│       ├── statistics.py
│       ├── repository.py          # Lưu/truy xuất SQLite
│       └── export.py
├── data/
│   ├── samples/                   # Video mẫu nhỏ dùng chung
│   ├── raw/                       # TV1: video tải lên
│   ├── reference/                 # TV1: video tham chiếu
│   ├── encoded/                   # TV1: video MPEG-1
│   └── preview/                   # TV2: preview MP4
├── results/
│   ├── experiments.db             # TV3: sinh khi chạy
│   └── final_report.csv           # TV3: sinh khi xuất
├── tests/
│   ├── conftest.py                # Fixture Pydantic object mẫu
│   ├── test_encoding.py           # TV1
│   ├── test_evaluation.py         # TV2
│   ├── test_analysis.py           # TV3
│   └── test_integration.py        # Cả nhóm
├── docs/
│   ├── architecture.md
│   ├── api_contract.md            # Hợp đồng API và hàm công khai
│   └── work_plan.md
├── requirements.txt
├── .gitignore
└── README.md
```

## 6. Phát triển và chạy local

- Mỗi người clone toàn bộ repository, cài Python, FFmpeg/FFprobe và `pip install -r requirements.txt`.
- Thống nhất khung `main.py`, layout, models và các service stub ngay từ đầu để mọi nhánh đều khởi chạy được; stub chưa triển khai phải báo rõ trạng thái chưa sẵn sàng. Dùng fixture để kiểm thử từng module.
- Sau khi cấu hình FastAPI phục vụ frontend, chạy từ thư mục gốc: `uvicorn backend.main:app --reload --port 8000`, mở `http://localhost:8000`.
- Mỗi người làm trên nhánh riêng (`feature/encoding`, `feature/evaluation`, `feature/analysis`), tạo Pull Request; thay đổi file chung cần thống nhất trước.
- `.gitignore` loại trừ môi trường ảo, cache, video phát sinh, database và CSV kết quả; giữ mã nguồn, fixture Python và video mẫu nhỏ trên GitHub.

**Ghi chú:** Đây là kế hoạch kiến trúc, chưa phải mã nguồn chạy được. SQLite được đề xuất thay cho file JSON lịch sử để giữ đúng quy ước chỉ sử dụng JSON tại ranh giới Frontend–Backend; SQLite có sẵn qua thư viện chuẩn Python.
