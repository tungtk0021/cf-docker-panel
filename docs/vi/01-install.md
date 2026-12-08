# Cài đặt

## Yêu cầu

- Ubuntu hoặc Debian, kiến trúc mà Docker hỗ trợ (đã thử trên Ubuntu 26.04 amd64).
- Quyền `sudo`, có Internet, đồng hồ máy chủ đúng giờ.
- Một tên miền đã thêm vào Cloudflare và một [API token](02-cloudflare.md).
- Dung lượng ổ đĩa: riêng Nginx Proxy Manager khoảng 2 GB; n8n và Uptime Kuma mỗi cái cần thêm 1–2 GB.

Không cần mở cổng trên router hay gán IP công cộng.

## Cài nhanh (một lệnh)

Dùng được cho cả máy mới lẫn máy đã có mã nguồn: chưa có thì `git clone`, có rồi thì `git pull`, sau đó chạy bộ cài.

```bash
sudo bash -c 'set -e
apt-get update && apt-get install -y git
D=/opt/cf-docker-panel
if [ -d $D/.git ]; then git -C $D pull --ff-only; else git clone https://github.com/tungtk0021/cf-docker-panel.git $D; fi
$D/install.sh'
```

Nếu repo để riêng tư, thêm khóa SSH của máy chủ (user chạy `sudo` là `root`) vào **Deploy keys** của repo, rồi thay địa chỉ bằng `git@github.com:tungtk0021/cf-docker-panel.git`.

## Chạy bộ cài

Nếu đã có mã nguồn và không cần lấy bản mới:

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

| Máy chủ | Mặc định | Cách truy cập |
| --- | --- | --- |
| IP nội bộ (10.x, 192.168.x, 172.16–31.x) | mọi địa chỉ | `https://IP:8443` |
| IP khác | chỉ chính máy đó | SSH tunnel theo lệnh bộ cài in ra, rồi mở `https://localhost:8443` |

Đổi mặc định (được ghi nhớ cho các lần sau):

```bash
sudo CFP_BIND=0.0.0.0 CFP_PORT=9443 ./install.sh
```

`CFP_BIND=0.0.0.0` chỉ nên dùng trong mạng tin cậy.

Trình duyệt cảnh báo chứng chỉ vì chứng chỉ tự ký. Chọn **Advanced → Proceed**.

## Trình cài đặt trên web

1. Nhập **mã cài đặt** (xem lại bằng `sudo ./cfp code`).
2. **Tài khoản dùng chung:** tên đăng nhập 3–32 ký tự, bắt đầu bằng chữ; email; mật khẩu 12–64 ký tự có chữ thường, chữ hoa và số. Hãy lưu mật khẩu lại.
3. **Cloudflare:** dán token, bấm **Kiểm tra token và tải tên miền**, chọn tên miền.
4. **Dịch vụ:** Portainer và Nginx Proxy Manager luôn được cài. Tick thêm dịch vụ khác, sửa tên miền con, bật Access nếu muốn.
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
