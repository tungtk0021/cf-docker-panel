# CF Docker Panel

Cài các dịch vụ Docker trên Ubuntu/Debian và đưa ra Internet qua Cloudflare Tunnel, cấu hình bằng web hoặc terminal.
Self-host Docker services behind a Cloudflare Tunnel, configured from a web wizard or the terminal.

Một lệnh cho cả cài mới lẫn đã có mã nguồn (có rồi thì `git pull`, chưa có thì `git clone`):
One command, whether or not the code is already there (pull if it is, clone if not):

```bash
sudo bash -c 'set -e
apt-get update && apt-get install -y git
D=/opt/cf-docker-panel
if [ -d $D/.git ]; then git -C $D pull --ff-only; else git clone https://github.com/tungtk0021/cf-docker-panel.git $D; fi
$D/install.sh'
```

Repo riêng tư thì thêm khóa SSH của máy vào **Deploy keys**, rồi clone bằng `git@github.com:tungtk0021/cf-docker-panel.git`.
For a private repo, add the server's SSH key to **Deploy keys**, then clone `git@github.com:tungtk0021/cf-docker-panel.git`.

Chạy lại lệnh này để nâng cấp, hoặc sau khi chép thư mục sang máy khác.
Run it again to upgrade, or after copying the folder to a new server.

### IP ngoài dải nội bộ / Non-private server IP

Nếu IP máy chủ không thuộc 10.x, 192.168.x hay 172.16–31.x, trang quản lý mặc định chỉ mở trên chính máy đó. Chọn một trong hai cách:
If the server IP is not in 10.x, 192.168.x or 172.16–31.x, the panel listens on the server itself only. Pick one:

- SSH tunnel từ máy của bạn, rồi mở `https://localhost:8443` (đổi `22` nếu SSH dùng cổng khác).
  Open an SSH tunnel from your computer, then browse to `https://localhost:8443` (replace `22` if SSH uses another port).

  ```bash
  ssh -p 22 -L 8443:127.0.0.1:8443 root@SERVER_IP
  ```

- Chỉ trong mạng tin cậy: mở thẳng bằng `https://SERVER_IP:8443`.
  Trusted networks only: open `https://SERVER_IP:8443` directly.

  ```bash
  sudo CFP_BIND=0.0.0.0 ./install.sh
  ```

## Cloudflare API token

- Tạo token / Create the token: <https://dash.cloudflare.com/profile/api-tokens> → **Create Token** → **Create Custom Token** (**Start from scratch**)
- Hướng dẫn của Cloudflare / Official guide: <https://developers.cloudflare.com/fundamentals/api/get-started/create-token/>

| Phạm vi / Scope | Quyền / Permission | Mức / Level |
| --- | --- | --- |
| Account | Cloudflare Tunnel | Edit |
| Account | Access: Apps and Policies (chỉ khi dùng Access / only with Access) | Edit |
| Zone | DNS | Edit |
| Zone | Zone | Read |

Chi tiết / Details: [Tiếng Việt](docs/vi/02-cloudflare.md) · [English](docs/en/02-cloudflare.md)

## Lệnh / Commands

| Lệnh | Tác dụng |
| --- | --- |
| `sudo ./cfp status` | Trạng thái và địa chỉ các dịch vụ |
| `sudo ./cfp setup` | Cài lần đầu ngay trên terminal |
| `sudo ./cfp up` | Áp dụng lại cấu hình đã lưu |
| `sudo ./cfp backup` | Sao lưu `config/` và `data/` vào `backups/` |
| `sudo ./cfp update` | Sao lưu rồi cập nhật dịch vụ |
| `sudo ./cfp upgrade` | Kiểm tra bản mới của bộ này: cài, bỏ qua hoặc xem lại sau |
| `sudo ./cfp reset-password` | Đổi mật khẩu trang quản lý |

## Chuyển máy / Move to another server

1. Máy cũ: `sudo ./cfp backup`, rồi dừng mọi container của bộ này (hai máy không được cùng chạy một tunnel).
2. Máy mới: chép mã nguồn, giải nén bản sao lưu vào thư mục dự án bằng `sudo tar -xzpf backup-....tar.gz -C <thư-mục>`.
3. `sudo ./install.sh`

`config/` chứa token Cloudflare và `data/` chứa dữ liệu: coi bản sao lưu như mật khẩu, không đưa lên Git.

## Cấu trúc / Layout

```
apps/<id>/   app.json + compose.yaml   (thêm dịch vụ = thêm một thư mục)
lang/        <code>.json               (thêm ngôn ngữ = thêm một file)
panel/       mã Python (chỉ thư viện chuẩn)
web/         giao diện
docs/        hướng dẫn
config/ data/ backups/                 (sinh ra khi chạy)
```

Hướng dẫn: [Tiếng Việt](docs/vi/01-install.md) · [English](docs/en/01-install.md) · [mục lục](docs/README.md).
