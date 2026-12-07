# Lưu đồ quy trình

## Kiến trúc

```mermaid
flowchart LR
  U[Người dùng] -->|HTTPS| CF[Cloudflare]
  CF -->|tunnel đi ra| T[cloudflared]
  subgraph S[Máy chủ - mạng cfp_edge]
    T --> A[Các dịch vụ]
    T --> N[Nginx Proxy Manager]
    P[Trang quản lý] -->|Docker socket| A
  end
  T -.-> L[Máy khác trong mạng]
  P -->|API token| CF
  Q[Quản trị viên] -->|HTTPS 8443| P
```

## Cài lần đầu

```mermaid
flowchart TD
  A[sudo ./install.sh] --> B{Đúng hệ điều hành<br>và đồng hồ?}
  B -- Không --> X[Dừng, báo cách sửa]
  B -- Có --> C[Cài Docker nếu thiếu<br>chạy trang quản lý]
  C --> D[Web hoặc terminal:<br>tài khoản, token, tên miền, dịch vụ]
  D --> E{Tên miền đã có<br>bản ghi DNS?}
  E -- Có, không ghi đè --> D
  E -- Không --> F[Tạo tunnel]
  F --> G[Chạy từng dịch vụ<br>và tạo tài khoản]
  G --> H[Bật Access nếu chọn]
  H --> I[Tạo route và DNS]
  I --> J[Xong]
```

Access luôn được bật **trước** khi tên miền công khai, và chỉ gỡ **sau** khi tên miền đã xóa.

## Chạy lại install.sh

```mermaid
flowchart TD
  A[sudo ./install.sh] --> B[Dựng lại trang quản lý]
  B --> C{Đã cài xong?}
  C -- Chưa --> D[In mã cài đặt]
  C -- Rồi --> E[Sao lưu] --> F[Tải phiên bản đã ghim<br>chạy lại dịch vụ] --> G[Đồng bộ Cloudflare]
```
