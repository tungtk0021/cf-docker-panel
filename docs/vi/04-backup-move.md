# Sao lưu và chuyển máy

## Sao lưu

```bash
sudo ./cfp backup
```

Hoặc bấm **Sao lưu ngay**. Dịch vụ tạm dừng trong lúc nén `config/` và `data/` vào `backups/`. Giữ 5 bản mới nhất.

- Bản sao lưu chứa token và dữ liệu: cất như cất mật khẩu, không đưa lên Git.
- Bản sao lưu nằm cùng ổ đĩa. Hãy chép ra nơi khác.
- Chưa có lịch sao lưu tự động.

## Khôi phục trên cùng máy

```bash
sudo docker ps -q --filter "name=^cfp-" | xargs -r sudo docker stop
```

```bash
sudo mkdir old && sudo mv config data old/
```

```bash
sudo tar -xzpf backups/backup-NGAY-GIO.tar.gz -C .
```

```bash
sudo ./install.sh
```

Kiểm tra xong thì xóa thư mục `old/`.

## Chuyển sang máy khác

1. Máy cũ: `sudo ./cfp backup`, chép file sao lưu đi.
2. Máy cũ: dừng toàn bộ. **Hai máy không được cùng chạy một tunnel.**

```bash
sudo docker ps -q --filter "name=^cfp-" | xargs -r sudo docker stop
```

3. Máy mới: tải mã nguồn, vào thư mục dự án.
4. Giải nén (giữ quyền file):

```bash
sudo tar -xzpf /duong-dan/backup-NGAY-GIO.tar.gz -C .
```

5. `sudo ./install.sh`

Đường dẫn thư mục được phép khác máy cũ. File `.env` (địa chỉ và cổng của trang quản lý) không nằm trong bản sao lưu, bộ cài tạo lại theo máy mới.
