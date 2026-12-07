# CF Docker Panel

Cài các dịch vụ Docker trên Ubuntu/Debian và đưa ra Internet qua Cloudflare Tunnel, cấu hình bằng web hoặc terminal.
Self-host Docker services behind a Cloudflare Tunnel, configured from a web wizard or the terminal.

```bash
sudo ./install.sh
```

Chạy lại lệnh này để nâng cấp, hoặc sau khi chép thư mục sang máy khác.
Run it again to upgrade, or after copying the folder to a new server.

## Lệnh / Commands

| Lệnh | Tác dụng |
| --- | --- |
| `sudo ./cfp status` | Trạng thái và địa chỉ các dịch vụ |
| `sudo ./cfp setup` | Cài lần đầu ngay trên terminal |
| `sudo ./cfp up` | Áp dụng lại cấu hình đã lưu |
| `sudo ./cfp backup` | Sao lưu `config/` và `data/` vào `backups/` |
| `sudo ./cfp update` | Sao lưu rồi cập nhật dịch vụ |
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
