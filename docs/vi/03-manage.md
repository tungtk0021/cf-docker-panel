# Quản lý

Mở trang quản lý và đăng nhập. Phiên tự hết hạn sau 30 phút không dùng. Mỗi lúc chỉ chạy một thao tác.

## Dịch vụ

| Dịch vụ | Tên miền con mặc định | Công dụng | Tài khoản |
| --- | --- | --- | --- |
| Portainer | `portainer` | Quản lý container | tự tạo |
| Nginx Proxy Manager | `npm` | Luật proxy bổ sung | tự tạo |
| Uptime Kuma | `status` | Giám sát, cảnh báo | tạo tay |
| Dozzle | `logs` | Xem log container | tự tạo |
| File Browser | `files` | Quản lý file (`data/filebrowser/files`) | tự tạo |
| Vaultwarden | `vault` | Quản lý mật khẩu | mời qua `/admin` |
| n8n | `n8n` | Tự động hóa | tự tạo |
| PostgreSQL | không có (nội bộ) | [Database dùng chung](#database) | tạo trong tab Database |
| Adminer | `db` | Xem dữ liệu PostgreSQL | đăng nhập bằng tài khoản database |

- **Cài đặt:** gạt nút của dịch vụ chưa cài. Muốn đổi tên miền con hay bật Access trước thì mở **Cấu hình**. Nếu lỗi, gạt lại.
- **Tắt / bật:** gạt nút. Tắt thì dịch vụ dừng, tên miền và Access bị gỡ khỏi Cloudflare, dữ liệu và cấu hình vẫn giữ; khởi động lại máy hay nâng cấp không tự bật lại. PostgreSQL, Portainer và NPM không tắt được.
- **Lưu:** (trong **Cấu hình**) đổi tên miền con hoặc bật/tắt Access.
- **Gỡ:** giữ dữ liệu trong `data/<dịch vụ>/`, trừ khi tick **Xóa luôn dữ liệu**. PostgreSQL, Portainer và NPM không gỡ được.

Dịch vụ chỉ được đưa ra Internet sau khi tạo tài khoản thành công. Mật khẩu của dịch vụ đổi ngay trong dịch vụ đó.

### Vaultwarden

1. Bấm **Hiện** để xem token quản trị.
2. Mở `https://vault.<tên-miền>/admin`, nhập token, mời email của bạn.
3. Mở trang chính của Vaultwarden và đăng ký bằng đúng email đó.

## Database

PostgreSQL chỉ chạy nội bộ: không có tên miền, không mở cổng ra ngoài.

1. PostgreSQL luôn được cài cùng Cloudflare Tunnel, Portainer và NPM.
2. Tab **Database** (chỉ quản trị): đặt tên, bấm **Tạo database**. Mỗi dự án hay mỗi người một database.
3. Chép ngay chuỗi kết nối `postgresql://ten:matkhau@cfp-postgres:5432/ten`. Mật khẩu không được lưu; quên thì **Đặt mật khẩu mới**.

- Tài khoản của database này không vào được database khác (vẫn thấy được *tên* các database và tài khoản khác).
- `cfp-postgres` chỉ phân giải được từ container trong mạng của bộ cài (n8n, dịch vụ tự thêm, hoặc `sudo docker network connect cfp_edge TEN_CONTAINER`).
- **Xem dữ liệu trên web:** bật **Adminer**, mở đường dẫn trên thẻ dịch vụ (đã chọn sẵn PostgreSQL và `cfp-postgres`), đăng nhập bằng tên và mật khẩu database, **điền cả ô Database bằng tên đó** (để trống sẽ báo không có quyền vào `postgres`). Link **Adminer** trên từng dòng ở tab Database điền sẵn mọi ô trừ mật khẩu. Adminer luôn nằm sau Cloudflare Access và không tắt Access được; cần [bật Access trên Cloudflare](02-cloudflare.md) trước. Ai qua được Access đều tới được màn hình đăng nhập Adminer, và từ đó thử kết nối tới máy chủ khác trong mạng của Adminer, nên chỉ cho người tin cậy.
- Tài khoản `postgres` thấy mọi database: mật khẩu ở **PostgreSQL → Cấu hình → Hiện**.
- **Sao lưu** của panel đã gồm database (dịch vụ tạm dừng trong lúc chép). Bản sao vẫn nằm trên máy này: hãy tự chép ra nơi khác.
- Bộ này dùng PostgreSQL 18. Đừng tự đổi sang bản lớn khác trong `compose.yaml`: dữ liệu sẽ không mở được, phải xuất ra rồi nhập lại.

### Dịch vụ nào dùng database chung

| Dịch vụ | Lưu dữ liệu ở |
| --- | --- |
| Nginx Proxy Manager, n8n, Vaultwarden | PostgreSQL (database `cfp_<dịch vụ>`, panel tự tạo và quản lý) |
| Portainer, Uptime Kuma, Dozzle, File Browser | kho riêng trong `data/<dịch vụ>/` (không hỗ trợ PostgreSQL) |
| Trang quản lý | file trong `config/` |

- Dịch vụ **cài từ trước** đã có dữ liệu SQLite thì **giữ nguyên SQLite** sau khi nâng cấp: panel không tự chuyển dữ liệu. Thẻ dịch vụ ghi đang dùng loại nào.
- n8n và Vaultwarden: muốn chuyển sang PostgreSQL thì tự xuất dữ liệu cần giữ, **Gỡ** kèm **Xóa luôn dữ liệu**, rồi cài lại và nhập vào. NPM là dịch vụ bắt buộc nên không gỡ được trên panel.
- Gỡ một dịch vụ kèm **Xóa luôn dữ liệu** thì database của nó cũng bị xóa.

Trên terminal:

```bash
sudo ./cfp db list
sudo ./cfp db add ten_du_an
sudo ./cfp db reset ten_du_an
sudo ./cfp db delete ten_du_an
```

## Gán tên miền

Trỏ một tên miền bất kỳ tới một đích, không cần vào trang Cloudflare:

| Đích | Địa chỉ |
| --- | --- |
| Máy khác trong mạng | `http://192.168.1.10:8080` |
| Chương trình chạy trên máy chủ | `http://host.docker.internal:3000` (chương trình không được chỉ nghe trên `127.0.0.1`) |
| Container khác | nối mạng rồi dùng `http://<tên-container>:<cổng>` |
| Nginx Proxy Manager | `http://npm:80`, sau đó tạo Proxy Host cùng tên miền trong NPM |

Nối một container có sẵn vào mạng của bộ cài:

```bash
sudo docker network connect cfp_edge TEN_CONTAINER
```

Đích HTTPS dùng chứng chỉ tự ký: tick ô tương ứng.

### SSH qua tunnel

Gán `ssh://host.docker.internal:22` và **bật Access**. Trên máy của bạn cần cài `cloudflared`:

```bash
ssh -o ProxyCommand="cloudflared access ssh --hostname ssh.example.com" user@ssh.example.com
```

## Bảo mật

- Trang quản lý điều khiển được Docker, tức gần như quyền root. Chỉ mở qua tunnel khi bật Access.
- Đổi mật khẩu trang quản lý (không đổi mật khẩu các dịch vụ):

```bash
sudo ./cfp reset-password
```

## Người dùng và phân quyền

Tab **Người dùng** (chỉ quản trị thấy) để thêm, đổi vai trò, khóa (gạt công tắc), đặt lại mật khẩu và xóa (phải tick xác nhận). Tài khoản tạo lúc cài đặt là quản trị đầu tiên.

| Vai trò | Được làm |
| --- | --- |
| Quản trị | Mọi việc |
| Vận hành | Bật/tắt dịch vụ đã cài, sao lưu, cập nhật image, sửa chữa, kiểm tra bản mới |
| Chỉ xem | Xem trạng thái và đường dẫn dịch vụ |

- Ai cũng tự đổi được mật khẩu của mình.
- Nếu trang quản lý được bảo vệ bằng Cloudflare Access, thêm email người mới ở **Bảo mật → email được phép**, nếu không họ không tới được trang đăng nhập. Danh sách này cũng mở mọi dịch vụ bật Access.
- Không sửa được email; xóa người dùng rồi thêm lại.
- Khóa, xóa, đổi vai trò hay đặt lại mật khẩu có hiệu lực ngay, kể cả với người đang đăng nhập.
- Luôn phải còn một quản trị đang hoạt động; không ai tự khóa hay tự xóa mình trên web.
- Tài khoản này chỉ của trang quản lý. Dịch vụ được cài mang tài khoản của quản trị bấm cài; khóa hay xóa người dùng ở đây **không** đổi tài khoản trong các dịch vụ.

Trên terminal (cũng dùng khi bị khóa ngoài):

```bash
sudo ./cfp user list
sudo ./cfp user add lan lan@example.com operator
sudo ./cfp user disable lan
sudo ./cfp user role lan viewer
sudo ./cfp reset-password lan
```

## Lệnh terminal

| Lệnh | Tác dụng |
| --- | --- |
| `sudo ./cfp status` | Trạng thái và địa chỉ |
| `sudo ./cfp setup` | Hỏi cài tại terminal hay trên web. Chọn web: tự chạy bộ cài và mở panel qua IP (`CFP_BIND=0.0.0.0`). Bỏ qua câu hỏi: `--terminal`, `--web` |
| `sudo ./cfp up` | Áp dụng lại cấu hình đã lưu |
| `sudo ./cfp backup` | Sao lưu |
| `sudo ./cfp disable <dịch-vụ>` / `enable` | Tắt hoặc bật một dịch vụ |
| `sudo ./cfp update` | Sao lưu rồi cập nhật dịch vụ |
| `sudo ./cfp upgrade` | Kiểm tra và nâng cấp bộ này |
| `sudo ./cfp db list` | [Database](#database): `add`, `reset`, `delete` |
| `sudo ./cfp code` | Xem mã cài đặt |

## Cập nhật

Phiên bản dịch vụ được ghim trong `apps/*/compose.yaml`. **Cập nhật dịch vụ** tải đúng các phiên bản đó, nên muốn có bản mới hơn thì lấy mã mới (`sudo git pull` rồi `sudo ./install.sh`) hoặc tự sửa số phiên bản. Đọc ghi chú phát hành trước khi nâng phiên bản lớn.

## Nâng cấp bộ này

Máy chủ tự kiểm tra bản mới mỗi ngày (so với nhánh Git đang theo dõi), và kiểm tra lại khi bạn mở trang web nếu lần trước đã quá 10 phút. Có bản mới thì trang web (cả màn hình cài lần đầu) hiện thông báo với ba lựa chọn:

- **Cài bản mới:** lấy mã mới, chạy lại bộ cài (sao lưu trước). Trang quản lý khởi động lại, cần đăng nhập lại.
- **Bỏ qua bản này:** không nhắc nữa cho tới khi có bản mới hơn.
- **Xem lại sau:** nhắc lại sau 24 giờ.

Trên terminal:

```bash
sudo ./cfp upgrade
```

Terminal hỏi hai bước: **tải bản mới về** (hoặc bỏ qua, xem lại sau), rồi **cài ngay** hay cài sau. Tải về mà chưa cài thì panel vẫn chạy phần xử lý cũ cho tới khi khởi động lại, nhưng giao diện web đã là bản mới, nên cài sớm.

Bộ cài không tự cài khi bạn chưa chọn, và dừng lại nếu mã nguồn có sửa đổi chưa commit. Nếu lỗi, xem log:

```bash
sudo journalctl -u cfp-upgrade.service
```

## Gỡ cài đặt

```bash
sudo ./cfp uninstall
```

Hiện danh sách có ô tick. Gõ số để tick hoặc bỏ tick (gõ nhiều số cách nhau bằng dấu cách), `a` chọn tất cả, Enter để tiếp tục, `q` để thoát:

- từng dịch vụ đã cài: gỡ container và tên miền của riêng dịch vụ đó;
- **TOÀN BỘ:** panel, mọi dịch vụ, tunnel, mạng và lịch kiểm tra bản mới;
- gỡ tunnel, DNS, Access trên Cloudflare (đã tick sẵn, chỉ áp dụng khi gỡ toàn bộ);
- xóa vĩnh viễn dữ liệu của mục đã chọn;
- xóa Docker image của mục đã chọn;
- xóa thư mục mã nguồn (tự kèm gỡ toàn bộ và xóa dữ liệu, **mất cả bản sao lưu** trong thư mục đó; muốn giữ thì chép `backups/` ra ngoài trước).

Sau đó nó tóm tắt việc sẽ làm và yêu cầu **tick xác nhận**; có xóa dữ liệu thì phải tick thêm ô thứ hai. Thiếu một ô là không gỡ gì.

Không chọn xóa dữ liệu thì `sudo ./install.sh` khôi phục lại, gồm cả tên miền (tunnel mới được tạo). Docker không bị gỡ.

Chạy tự động, không hỏi (thêm `--yes`):

| Lệnh | Tác dụng |
| --- | --- |
| `sudo ./cfp uninstall --yes` | gỡ toàn bộ, giữ dữ liệu |
| `sudo ./cfp uninstall --service n8n --yes` | gỡ một dịch vụ (lặp lại `--service` để gỡ nhiều) |
| `sudo ./cfp uninstall --purge --yes` | gỡ sạch: dữ liệu, image, thư mục mã nguồn |
| `--delete-data`, `--images`, `--remove-code` | bật riêng từng phần |
| `--keep-cloudflare` | không đụng tới Cloudflare (ví dụ đã chuyển sang máy khác) |

Nếu bước Cloudflare lỗi, chưa có gì trên máy bị xóa: sửa lỗi rồi chạy lại.
