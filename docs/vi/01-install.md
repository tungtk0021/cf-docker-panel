# Cài đặt

## Yêu cầu

- Ubuntu hoặc Debian, kiến trúc mà Docker hỗ trợ (đã thử trên Ubuntu 26.04 amd64).
- Quyền `sudo`, có Internet, đồng hồ máy chủ đúng giờ.
- Một tên miền đã thêm vào Cloudflare và một [API token](02-cloudflare.md).
- Dung lượng ổ đĩa: riêng Nginx Proxy Manager khoảng 2 GB; n8n và Uptime Kuma mỗi cái cần thêm 1–2 GB.

Không cần mở cổng trên router hay gán IP công cộng.

## Tải hoặc cập nhật mã nguồn

Dùng được cho cả máy mới lẫn máy đã có mã nguồn: chưa có thì `git clone`, có rồi thì `git pull`. Lệnh này chưa cài gì.

```bash
sudo bash -c 'set -e
apt-get update && apt-get install -y git
D=/opt/cf-docker-panel
if [ -d $D/.git ]; then git -C $D pull --ff-only; else git clone https://github.com/tungtk0021/cf-docker-panel.git $D; fi'
```

Nếu repo để riêng tư, thêm khóa SSH của máy chủ (user chạy `sudo` là `root`) vào **Deploy keys** của repo, rồi thay địa chỉ bằng `git@github.com:tungtk0021/cf-docker-panel.git`.

## Máy ít RAM: chỉ cài vài dịch vụ

```bash
cd /opt/cf-docker-panel && sudo CFP_APPS=portainer ./install.sh
```

Chỉ các dịch vụ được liệt kê (cách nhau bằng dấu phẩy) và Cloudflare Tunnel tồn tại; dịch vụ bắt buộc khác như Nginx Proxy Manager, PostgreSQL bị bỏ qua. Lựa chọn được ghi vào `.env`.

## Chạy bộ cài

```bash
cd /opt/cf-docker-panel && sudo ./install.sh
```

Bộ cài sẽ:

1. Kiểm tra hệ điều hành và đồng hồ.
2. Cài Docker nếu máy chưa có.
3. Dựng và chạy trang quản lý.
4. In địa chỉ trang, dấu vân tay chứng chỉ và **mã cài đặt**.
5. Hỏi bạn muốn cài trên web (Enter) hay ngay tại terminal (`2`).

### Trang quản lý mở ở đâu

Bộ cài tự dò IP máy chủ:

| Máy chủ | Bộ cài làm gì | Cách truy cập |
| --- | --- | --- |
| IP nội bộ (10.x, 192.168.x, 172.16–31.x) | mở trên mọi địa chỉ | `https://IP:8443` |
| IP khác | hỏi: chỉ máy chủ (Enter) hay mở theo IP | SSH tunnel theo lệnh được in ra, hoặc `https://IP:8443` |

Đổi lại lúc nào cũng được, kể cả sau khi đã cài (lựa chọn được ghi nhớ):

```bash
sudo CFP_BIND=0.0.0.0 ./install.sh
```

`0.0.0.0` là mở theo IP, chỉ nên dùng trong mạng tin cậy; `127.0.0.1` là chỉ máy chủ. Đổi cổng bằng `CFP_PORT=9443`. Nếu đã thiết lập xong, chạy lại bộ cài sẽ sao lưu và khởi động lại dịch vụ.

Xem IP máy chủ:

```bash
ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p'
```

Trình duyệt cảnh báo chứng chỉ vì chứng chỉ tự ký. Chọn **Advanced → Proceed**.

## Trình cài đặt trên web

1. Nhập **mã cài đặt** (xem lại bằng `sudo ./cfp code`).
2. **Tài khoản dùng chung:** tên đăng nhập 3–32 ký tự, bắt đầu bằng chữ; email; mật khẩu 12–64 ký tự có chữ thường, chữ hoa và số. Hãy lưu mật khẩu lại.
3. **Cloudflare:** dán token, bấm **Kiểm tra token và tải tên miền**, chọn tên miền.
4. **Dịch vụ:** PostgreSQL (nội bộ), Portainer và Nginx Proxy Manager luôn được cài. Tick thêm dịch vụ khác, sửa tên miền con, bật Access nếu muốn.
5. **Bảo mật:** email được phép qua Access; có mở trang quản lý qua tunnel hay không.
6. Bấm **Triển khai** và theo dõi tiến trình.

Nếu thất bại, sửa theo thông báo rồi bấm **Triển khai** lại. Tunnel đã tạo được dùng lại.

Nếu báo trùng DNS: đổi tên miền con. Chỉ tick **Ghi đè** khi bạn chắc chắn muốn chuyển tên miền đó sang bản cài này.

## Đăng nhập các dịch vụ

| Dịch vụ | Đăng nhập bằng |
| --- | --- |
| Trang quản lý | tên đăng nhập hoặc email |
| Portainer, Dozzle, File Browser | tên đăng nhập |
| Nginx Proxy Manager, n8n | email |
| Uptime Kuma | tự tạo ở lần mở đầu tiên — làm ngay sau khi cài |
| Vaultwarden | xem [Quản lý](03-manage.md#vaultwarden) |

## Nâng cấp

```bash
sudo git pull
```

```bash
sudo ./install.sh
```

Khi đã cài rồi, bộ cài tự sao lưu trước, rồi áp dụng phiên bản mới.

## Lỗi thường gặp

| Hiện tượng | Cách xử lý |
| --- | --- |
| Bộ cài báo đồng hồ lệch | Chạy lệnh bộ cài gợi ý (`sudo chronyc makestep` với chrony). Máy ảo dễ lệch sau khi tạm dừng. |
| Không mở được `https://IP:8443` | Kiểm tra `docker ps` có `cfp-panel-panel-1`; nếu máy dùng IP ngoài dải nội bộ, xem mục *Trang quản lý mở ở đâu*. |
| Cloudflare từ chối (403) | Token thiếu quyền, xem [Cloudflare](02-cloudflare.md). |
| Sai mật khẩu nhiều lần bị khóa | Đợi 15 phút, hoặc `sudo docker restart cfp-panel-panel-1`. |
