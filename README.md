# CF Docker Panel

Cài các dịch vụ Docker trên Ubuntu/Debian và đưa ra Internet qua Cloudflare Tunnel, cấu hình bằng web hoặc terminal.
Self-host Docker services behind a Cloudflare Tunnel, configured from a web wizard or the terminal.

**1. Tải hoặc cập nhật mã nguồn** (có rồi thì `git pull`, chưa có thì `git clone`):
**1. Download or update the code** (pull if it is there, clone if not):

```bash
sudo bash -c 'set -e
apt-get update && apt-get install -y git
D=/opt/cf-docker-panel
if [ -d $D/.git ]; then git -C $D pull --ff-only; else git clone https://github.com/tungtk0021/cf-docker-panel.git $D; fi'
```

Repo riêng tư thì thêm khóa SSH của máy vào **Deploy keys**, rồi clone bằng `git@github.com:tungtk0021/cf-docker-panel.git`.
For a private repo, add the server's SSH key to **Deploy keys**, then clone `git@github.com:tungtk0021/cf-docker-panel.git`.

**2. Cài đặt / Install**

```bash
cd /opt/cf-docker-panel && sudo ./install.sh
```

Chạy lại bước 2 để áp dụng bản mới, hoặc sau khi chép thư mục sang máy khác.
Run step 2 again to apply a new version, or after copying the folder to a new server.

### IP ngoài dải nội bộ / Non-private server IP

Bộ cài tự dò IP máy chủ. Nếu IP không thuộc 10.x, 192.168.x hay 172.16–31.x, nó hỏi bạn chọn một trong hai cách (Enter = cách 1).
The installer detects the server IP. Outside 10.x, 192.168.x and 172.16–31.x it asks which of two ways you want (Enter = the first).

1. SSH tunnel: bộ cài in sẵn lệnh có đúng IP và cổng SSH; chạy trên máy của bạn rồi mở `https://localhost:8443`.
   SSH tunnel: the installer prints the command with the right IP and SSH port; run it on your computer, then open `https://localhost:8443`.
2. Mở thẳng `https://IP:8443`, chỉ trong mạng tin cậy:
   Open `https://IP:8443` directly, trusted networks only:

   ```bash
   cd /opt/cf-docker-panel && sudo CFP_BIND=0.0.0.0 ./install.sh
   ```

**Đổi sau khi đã cài vẫn được:** chạy lại lệnh trên bất cứ lúc nào; quay về cách 1 thì dùng `CFP_BIND=127.0.0.1`. Lựa chọn được ghi nhớ. Nếu đã thiết lập xong, chạy lại sẽ sao lưu và khởi động lại các dịch vụ.
**You can change this later:** run it any time; use `CFP_BIND=127.0.0.1` to go back. The choice is remembered. Once setup is done, running it again also backs up and restarts the services.

Xem IP máy chủ / Show the server IP:

```bash
ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p'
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
| `sudo ./cfp setup` | Chọn cài tại terminal hay trên web (web: tự mở panel qua IP, chỉ trong mạng tin cậy) |
| `sudo ./cfp up` | Áp dụng lại cấu hình đã lưu |
| `sudo ./cfp backup` | Sao lưu `config/` và `data/` vào `backups/` |
| `sudo ./cfp update` | Sao lưu rồi cập nhật dịch vụ |
| `sudo ./cfp disable <dịch-vụ>` / `enable` | Tắt hoặc bật một dịch vụ (giữ dữ liệu) |
| `sudo ./cfp upgrade` | Kiểm tra bản mới: tải về, rồi hỏi có cài không; hoặc bỏ qua, xem lại sau |
| `sudo ./cfp reset-password` | Đổi mật khẩu trang quản lý |
| `sudo ./cfp user list` | Quản lý người dùng và vai trò (cũng có trên web) |
| `sudo ./cfp uninstall` | Tick chọn gỡ từng dịch vụ hoặc toàn bộ, rồi tick xác nhận |

## Chuyển máy / Move to another server

1. Máy cũ: `sudo ./cfp backup`, rồi dừng mọi container của bộ này (hai máy không được cùng chạy một tunnel).
2. Máy mới: chép mã nguồn, giải nén bản sao lưu vào thư mục dự án bằng `sudo tar -xzpf backup-....tar.gz -C <thư-mục>`.
3. `sudo ./install.sh`

`config/` chứa token Cloudflare và `data/` chứa dữ liệu: coi bản sao lưu như mật khẩu, không đưa lên Git.

## Scan server service

Publishes the admin page of [smb-scan-server](https://github.com/tungtk0021/smb-scan-server) running on the same machine. Pick it during the first setup or switch it on later; no custom domain mapping is needed. With `CFP_APPS` set, add `scan` to it.

## SSH service

Turn on **SSH** to reach the machine's own SSH server from anywhere, through a browser terminal behind Cloudflare Access (Access is always on for it). Switching it off closes that path only; SSH on the local network keeps working.

**SSH port** under *Configure* moves the SSH server of the machine itself. To do that the panel starts a short-lived privileged container; a configuration that does not work is put back. With `CFP_APPS` set, add `ssh` to it.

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
