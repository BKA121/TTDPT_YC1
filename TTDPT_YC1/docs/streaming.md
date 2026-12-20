# Kịch bản Video streaming theo mô hình client-server

Sơ đồ: [streaming_kien_truc.drawio](streaming_kien_truc.drawio) · [bản Mermaid](streaming_kien_truc.md)

## 1. Mô hình

| Vai | Làm gì | Mã nguồn |
|---|---|---|
| Client A (phát) | Nén MPEG-1, đăng ký nguồn, gửi lên server | `backend/streaming/client/` |
| Server | Quản lý phiên, danh sách nguồn; chép gói cho người xem, không nén lại | `backend/streaming/server/` |
| Client B (xem) | Hỏi danh sách, yêu cầu nguồn, nhận và hiển thị | `backend/streaming/client/` |

Client luôn là bên gửi yêu cầu. A và B chỉ biết địa chỉ server, không trao đổi trực tiếp.

## 2. Chuẩn nén video và âm thanh: MPEG-1

**Hình (MPEG-1 Part 2)**

- Ảnh được đổi sang YCbCr 4:2:0, chia thành **macroblock** 16×16, mỗi macroblock gồm các **block** 8×8.
- **DCT** biến mỗi block sang miền tần số, sau đó **lượng tử hóa** (Qscale càng lớn thì file càng nhỏ, tổn hao càng nhiều) và mã hóa entropy (RLE, Huffman).
- **Bù chuyển động:** khung P dự đoán từ khung tham chiếu trước; khung B dự đoán từ cả khung trước và sau; khung I mã hóa độc lập.
- **GOP** là nhóm khung bắt đầu bằng khung I. Người xem vào giữa chừng phải chờ khung I kế tiếp, nên GOP càng lớn thì chờ càng lâu.
- **MB decision** là cách bộ mã hóa chọn kiểu mã hóa macroblock (simple, bits, rd).
- MPEG-1 chỉ cho phép một số tốc độ khung hình (23,976 · 24 · 25 · 29,97 · 30 · 50 · 59,94 · 60), nên video khác được đổi về mức gần nhất trước khi nén.

**Tiếng (MPEG-1 Part 3, Layer II - MP2)**

- Chia tín hiệu thành 32 băng tần con, dùng mô hình tâm lý thính giác để cấp ít bit cho phần tai khó nghe thấy.
- Cấu hình: 48 kHz, stereo, 128 kbit/s.

## 3. Giao thức truyền dòng

| Giao thức | Chạy trên | Nhiệm vụ |
|---|---|---|
| RTSP | TCP, cổng 8554 | Điều khiển: yêu cầu, đáp ứng |
| RTP | UDP | Mang hình (payload type 32) và tiếng (payload type 14) |
| RTCP | UDP, cổng kế tiếp RTP | Thống kê, đồng hồ để đồng bộ hình và tiếng |

- RTP đóng gói MPEG-1 theo RFC 2250. Mỗi gói có số thứ tự và timestamp.
- TCP dùng cho lệnh vì lệnh không được mất. UDP dùng cho hình, tiếng vì gói đến muộn cũng vô dụng.
- Không dùng MPEG-TS hay codec MPEG-2.

| Lệnh RTSP | Ai gửi | Ý nghĩa |
|---|---|---|
| `OPTIONS` | A, B | Server hỗ trợ lệnh nào |
| `ANNOUNCE` | A | Đăng ký nguồn, kèm mô tả SDP |
| `SETUP` | A, B | Thỏa thuận cổng UDP cho từng track, nhận mã phiên |
| `RECORD` | A | Bắt đầu gửi lên |
| `GET_PARAMETER` | B | Xin danh sách nguồn (**quy ước riêng của hệ thống này**) |
| `DESCRIBE` | B | Xin mô tả SDP của một nguồn |
| `PLAY` | B | Bắt đầu nhận |
| `TEARDOWN` | A, B | Kết thúc phiên |

Trình duyệt không nhận được RTSP/RTP, nên chương trình client đổi sang WebM (VP8 + Opus) **chỉ để hiển thị trên chính máy đó**. Dữ liệu giữa các máy là MPEG-1.

## 4. Cách chạy

Trên máy server:

```powershell
.\.venv\Scripts\python.exe -m backend.streaming.server
```

Trên mỗi máy client (A và B):

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
```

Mở <http://localhost:8000/streaming.html>, nhập IP server (cửa sổ server in ra địa chỉ này).

- Máy A: chọn nguồn, bấm **Phát lên server**.
- Máy B: bấm **Lấy danh sách**, rồi **Xem**.

Một máy có thể chạy cả server và client, dùng IP `127.0.0.1`.

### Demo trên nhiều máy

1. Cho các máy vào cùng một mạng. Nên dùng hotspot điện thoại, vì Wi-Fi công cộng thường chặn các máy kết nối với nhau.
2. Mở firewall trên máy server và máy xem (PowerShell quyền quản trị):

   ```powershell
   New-NetFirewallRule -DisplayName "RTSP TCP" -Direction Inbound -Protocol TCP -LocalPort 8554 -RemoteAddress LocalSubnet -Action Allow
   New-NetFirewallRule -DisplayName "RTP UDP" -Direction Inbound -Protocol UDP -RemoteAddress LocalSubnet -Action Allow
   ```

   Demo xong thì xóa: `Remove-NetFirewallRule -DisplayName "RTSP TCP","RTP UDP"`.
3. Bắt gói bằng Wireshark với bộ lọc `rtsp || rtp || rtcp`. Cần thấy: lệnh RTSP trên TCP, gói RTP loại 32 và 14, và không có gói nào đi thẳng giữa A và B.

## 5. Giới hạn

- Server không có đăng nhập: máy nào trong mạng cũng phát và xem được.
- Chỉ hỗ trợ RTP qua UDP, không hỗ trợ RTP lồng trong TCP.
- Mỗi chương trình client phát một nguồn và xem một nguồn tại một thời điểm.
- API điều khiển client chỉ nhận yêu cầu từ chính máy đó.
