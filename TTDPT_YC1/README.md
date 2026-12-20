# TTDPT – Yêu cầu 1: Khảo sát tỷ số nén và độ tổn hao MPEG-1

Web Studio – FastAPI – Local Storage. Kế hoạch đầy đủ: [docs/work_plan.md](docs/work_plan.md).

> **Trạng thái:** mới là khung dự án. Giao diện, router và hợp đồng object đã có; chức năng
> của cả ba module còn là stub, API trả HTTP 501 "chưa sẵn sàng".

## Cài đặt (Windows, PowerShell)

Cần Python 3.10 trở lên (khuyến nghị 3.12) và FFmpeg/FFprobe trong `PATH`.

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
# Mở lại terminal rồi kiểm tra: python --version ; ffmpeg -version ; ffprobe -version

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Nếu PowerShell chặn `Activate.ps1`, không cần kích hoạt mà gọi trực tiếp
`.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

## Chạy

Từ thư mục gốc của project:

```powershell
uvicorn backend.main:app --reload --port 8000
```

- Giao diện: <http://localhost:8000>
- Tài liệu API tự sinh: <http://localhost:8000/docs>

## Streaming client-server

Chạy thêm RTSP server: `python -m backend.streaming.server`, rồi mở
<http://localhost:8000/streaming.html>. Chi tiết: [docs/streaming.md](docs/streaming.md).

## Kiểm thử

```powershell
pytest                          # toàn bộ
pytest tests/test_encoding.py   # riêng một module
```

Khi cài đặt xong một chức năng, thay test "chưa sẵn sàng" (mong đợi 501 hoặc
`NotImplementedError`) bằng test thật.

## Phân công

| Thành viên | Nhánh | Backend | Frontend | Test |
|---|---|---|---|---|
| TV1 – Mã hóa | `feature/encoding` | `backend/encoding/` | `encoding.{html,css,js}` | `test_encoding.py` |
| TV2 – Đánh giá | `feature/evaluation` | `backend/evaluation/` | `evaluation.{html,css,js}` | `test_evaluation.py` |
| TV3 – Phân tích | `feature/analysis` | `backend/analysis/` | `analysis.{html,css,js}` | `test_analysis.py` |

File dùng chung (cần thống nhất trước khi sửa): `backend/main.py`, `config.py`, `models.py`,
`orchestrator.py`, `frontend/index.html`, `js/main.js`, `css/common.css`, `tests/conftest.py`.
Mỗi người làm trên nhánh riêng và tạo Pull Request.

## Tài liệu

- [Kiến trúc](docs/architecture.md)
- [Hợp đồng API và hàm công khai](docs/api_contract.md)
