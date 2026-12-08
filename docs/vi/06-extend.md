# Mở rộng

## Thêm dịch vụ từ trang quản lý

Tab **Dịch vụ** → **Thêm dịch vụ**. Chọn nguồn:

- **Image Docker**, ví dụ `owner/image:1.0` (nên ghi rõ phiên bản).
- **Repo git** `https://…` có `Dockerfile` ở gốc (thêm `#nhánh` hoặc `#nhánh:thư-mục` nếu cần). Repo phải công khai.

Điền cổng web trong container, thư mục dữ liệu và biến môi trường (`{{secret}}` = mật khẩu ngẫu nhiên, `{{hostname}}` = tên miền). Dịch vụ mới có thẻ và nút gạt như dịch vụ có sẵn.

- Định nghĩa nằm trong `config/apps/<id>/`: có trong bản sao lưu, không cản việc nâng cấp.
- File compose do trang quản lý tạo: không mở cổng máy chủ, không đặc quyền, chỉ gắn thư mục trong `data/<id>/`. Compose trong repo nguồn không được dùng, nên dịch vụ cần cơ sở dữ liệu riêng thì làm theo cách thủ công bên dưới.
- Cập nhật dịch vụ: image được tải lại theo đúng tên đã ghi; repo git được build lại.
- Cài lỗi thì thẻ vẫn còn: mở **Cấu hình** để **Xóa khỏi danh sách** rồi thêm lại.
- **Mã từ nguồn đó chạy trên máy chủ của bạn.** Chỉ thêm thứ bạn tin tưởng.

## Thêm dịch vụ thủ công (đưa vào mã nguồn)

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
| `database` | Đường dẫn file SQLite dịch vụ tự dùng (trong `data/<id>/`). Có khai báo thì cài mới dùng PostgreSQL chung qua `CFP_DB_HOST`, `CFP_DB_NAME` (cũng là tên đăng nhập), `CFP_DB_PASSWORD`, `CFP_DB_URL`, `CFP_DB_TYPE` |
| `internal` | `true`: chỉ chạy nội bộ, không tên miền (để `subdomain` rỗng, bỏ `port`) |
| `require_access` | `true`: luôn bật Cloudflare Access |
| `path` | Phần thêm sau tên miền trong đường dẫn trên thẻ dịch vụ |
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
