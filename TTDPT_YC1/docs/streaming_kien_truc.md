# Kiến trúc Streaming: client-server 3 vai, MPEG-1, có âm thanh

> Đã lập trình theo thiết kế này. Cách chạy và giải thích kỹ thuật: [streaming.md](streaming.md).

## 1. Ba vai

| Vai | Nhiệm vụ |
|---|---|
| **Client phát (A)** | Chọn video gốc hoặc webcam + micro, nén MPEG-1, gửi lên server |
| **Server** | Quản lý phiên và danh sách nguồn, chuyển tiếp dữ liệu cho người xem, không nén lại |
| **Client xem (B)** | Lấy danh sách từ server, chọn nguồn, nhận và phát video |

A và B chỉ biết địa chỉ của server, không biết và không gửi gì cho nhau.

## 2. Sơ đồ thành phần

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryColor': '#ffffff', 'primaryBorderColor': '#000000', 'primaryTextColor': '#000000', 'lineColor': '#000000', 'clusterBkg': '#ffffff', 'clusterBorder': '#000000', 'actorBkg': '#ffffff', 'actorBorder': '#000000', 'noteBkgColor': '#ffffff', 'noteBorderColor': '#000000'}}}%%
flowchart LR
    subgraph A["Client A (phát)"]
        UA["Giao diện (trình duyệt)"] <-->|localhost| CA["Xử lý (Python + FFmpeg)"]
        SRC["File gốc / webcam + micro"] --> CA
    end
    subgraph S["Server"]
        RTSP["RTSP server, TCP 8554"] --- REG["Danh sách nguồn, phiên"]
        RTSP --- REL["Chuyển tiếp RTP/RTCP"]
    end
    subgraph B["Client B (xem)"]
        CB["Xử lý (Python + FFmpeg)"] <-->|localhost, WebM| UB["Giao diện (trình duyệt)"]
    end
    CA <-->|RTSP/TCP: điều khiển| RTSP
    CA -->|RTP/UDP: hình PT 32, tiếng PT 14| REL
    CB <-->|RTSP/TCP: điều khiển| RTSP
    REL -->|RTP/UDP: hình PT 32, tiếng PT 14| CB
```

Server có thể chạy trên máy thứ ba, hoặc chung máy A dưới dạng một chương trình riêng.

## 3. Luồng từ client A đến client B

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryColor': '#ffffff', 'primaryBorderColor': '#000000', 'primaryTextColor': '#000000', 'lineColor': '#000000', 'clusterBkg': '#ffffff', 'clusterBorder': '#000000', 'actorBkg': '#ffffff', 'actorBorder': '#000000', 'noteBkgColor': '#ffffff', 'noteBorderColor': '#000000'}}}%%
sequenceDiagram
    participant A as Client A (phát)
    participant S as Server
    participant B as Client B (xem)

    Note over A,S: Giai đoạn 1: A đăng ký nguồn và phát
    A->>S: OPTIONS
    A->>S: ANNOUNCE (SDP mô tả hình và tiếng)
    A->>S: SETUP track hình (mode=record)
    A->>S: SETUP track tiếng (mode=record)
    A->>S: RECORD
    S-->>A: 200 OK
    A-)S: RTP + RTCP (MPEG-1 Video, MP2)

    Note over S,B: Giai đoạn 2: B yêu cầu và xem
    B->>S: GET_PARAMETER (xin danh sách nguồn)
    S-->>B: Danh sách nguồn đang phát
    B->>S: DESCRIBE
    S-->>B: SDP
    B->>S: SETUP track hình
    B->>S: SETUP track tiếng
    B->>S: PLAY
    S-)B: RTP + RTCP (chuyển tiếp nguyên gói)

    Note over A,B: Giai đoạn 3: Kết thúc
    B->>S: TEARDOWN
    A->>S: TEARDOWN
    Note over S: Xóa nguồn khỏi danh sách, ngắt người còn đang xem
```

Trong sơ đồ, mỗi yêu cầu RTSP đều được server trả lời; một số câu trả lời được lược bớt cho gọn.

## 4. Chuẩn nén và giao thức

| Thành phần | Sử dụng | Vai trò |
|---|---|---|
| Nén hình | MPEG-1 Video (Part 2) | RTP payload type 32 |
| Nén tiếng | MPEG-1 Audio Layer II, MP2 (Part 3) | RTP payload type 14 |
| Điều khiển | RTSP trên TCP | Client yêu cầu phát, xem, dừng |
| Truyền dữ liệu | RTP trên UDP | Mang gói hình và tiếng |
| Giám sát, đồng bộ | RTCP trên UDP | Thống kê truyền nhận, đồng bộ hình và tiếng |

- Không dùng MPEG-TS hay codec MPEG-2.
- Bước đổi sang WebM chỉ để giao diện của client B hiển thị được, không truyền qua mạng.
