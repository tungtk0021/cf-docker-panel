# Mở rộng

## Thêm dịch vụ

Tạo thư mục `apps/<id>/` (chữ thường, số, dấu `-`) gồm hai file. Không cần sửa mã.

`app.json`:

```json
{"name": "Whoami", "order": 20, "subdomain": "whoami", "port": 80, "data_dirs": []}
```

`compose.yaml` — **tên service phải trùng `<id>`**:

```yaml
services:
  whoami:
    image: traefik/whoami:v1.11.0
    restart: unless-stopped
    security_opt: ["no-new-privileges:true"]
    networks: [edge]
networks:
  edge:
    external: true
    name: ${CFP_NETWORK:?}
```

Sau đó thêm `"app.whoami.desc"` vào mọi file trong `lang/`, rồi tải lại trang.

| Trường trong app.json | Ý nghĩa |
| --- | --- |
| `name`, `order` | Tên hiển thị, thứ tự |
| `subdomain`, `port` | Tên miền con gợi ý, cổng HTTP trong container |
| `data_dirs` | Thư mục con tạo trong `data/<id>/` (mặc định `["data"]`) |
| `owner` | UID sở hữu thư mục dữ liệu |
| `provision` | Tên hàm tạo tài khoản trong `panel/provision.py` |
| `manual_account` | Hiện cảnh báo phải tự tạo tài khoản |
| `show_secret` | Cho xem `CFP_APP_SECRET`; cần thêm `app.<id>.secret` |
| `required` | Luôn cài, không gỡ được |

Biến dùng được trong compose: `CFP_DATA`, `CFP_NETWORK`, `CFP_HOSTNAME`, `CFP_APP_SECRET`, `TZ`. Luôn ghim phiên bản image, không `publish` cổng ra máy chủ.

Dịch vụ cần cơ sở dữ liệu: khai báo thêm service trong cùng file, đặt trong một mạng nội bộ riêng của file đó.

## Gợi ý dịch vụ có thể thêm

Chưa đóng gói và chưa thử:

| Nhóm | Dịch vụ |
| --- | --- |
| Trang chủ | Homepage, Homarr |
| Lưu trữ, tài liệu | Nextcloud, Immich, Paperless-ngx, Syncthing |
| Lập trình | Gitea, code-server |
| Website | WordPress + MariaDB, Ghost |
| Ghi chú, tiện ích | Memos, Stirling-PDF |
| Giám sát | Grafana + Prometheus, Beszel |
| Nhà thông minh | Home Assistant |
| Media | Jellyfin (kiểm tra điều khoản Cloudflare về phát video qua proxy) |

Dịch vụ web đang chạy sẵn thì không cần đóng gói: dùng **Gán tên miền**.

## Thêm ngôn ngữ

1. Chép `lang/en.json` thành `lang/<mã>.json`.
2. Dịch phần giá trị, sửa `lang.name`. Giữ nguyên khóa và các chỗ `{...}`.
3. Tải lại trang: ngôn ngữ mới tự xuất hiện.

## Kiểm thử

```bash
python3 -m unittest discover -s tests
```

Không cần Docker hay mạng; có kiểm tra file ngôn ngữ thiếu khóa.
