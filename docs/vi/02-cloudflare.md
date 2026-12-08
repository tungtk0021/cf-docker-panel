# Cloudflare

## Tạo API token

Hướng dẫn chính thức của Cloudflare: <https://developers.cloudflare.com/fundamentals/api/get-started/create-token/>

Mở <https://dash.cloudflare.com/profile/api-tokens> → **Create Token** → **Start from scratch**. Tạo **hai policy**:

| Policy | Phạm vi | Quyền | Mức |
| --- | --- | --- | --- |
| 1 | Tài khoản | Cloudflare Tunnel | Edit |
| 1 | Tài khoản | Access: Apps and Policies (chỉ khi dùng Access) | Edit |
| 2 | Tên miền của bạn | DNS | Edit |
| 2 | Tên miền của bạn | Zone | Read |

- Quyền cấp tài khoản không hiện ra khi phạm vi đang chọn là tên miền.
- `DNS Settings` và `DNS Views` **không phải** quyền `DNS`.
- Không dùng Global API Key.
- Cloudflare chỉ hiện token một lần. Nếu lộ, bấm **Roll** rồi dán giá trị mới vào mục **Thay API token**.

Giao diện Cloudflare có thể thay đổi; tên quyền là phần cần đối chiếu.

Nút **Kiểm tra token** trên web chỉ xác nhận token đọc được tên miền. Quyền còn lại được kiểm tra khi triển khai.

## Bộ cài làm gì trên Cloudflare

- Tạo một tunnel riêng tên `cfp-<máy>-<mã>`.
- Khai báo route cho tunnel và tạo bản ghi `CNAME` (proxied) cho từng tên miền, ghi chú `managed-by:cf-docker-panel`.
- Tạo hoặc xóa ứng dụng Access cho các trang bạn bật bảo vệ.

Không ghi đè bản ghi DNS không do bộ cài tạo, trừ khi bạn tick **Ghi đè**. Route của tunnel được quản lý hoàn toàn từ trang quản lý: sửa tay trên Cloudflare sẽ bị thay ở lần áp dụng sau.

## Cloudflare Access

Access chặn trước trang web: người truy cập phải nhập mã gửi qua email trước khi thấy trang đăng nhập của dịch vụ. Mặc định **tắt**.

Điều kiện: tài khoản đã kích hoạt **Zero Trust** (có gói miễn phí) và có phương thức đăng nhập **One-time PIN**.

Nên bật cho: trang quản lý (nếu mở qua tunnel), Portainer, Nginx Proxy Manager, Dozzle, SSH.

Lưu ý: Access cũng chặn ứng dụng di động, webhook và API. Không bật cho n8n nếu cần nhận webhook từ bên ngoài, hoặc cho Vaultwarden nếu dùng ứng dụng Bitwarden.
