# VietDesk

VietDesk là dự án chia sẻ chuột, bàn phím và clipboard giữa laptop Windows hoặc Ubuntu với điện thoại Android qua mạng nội bộ. Điện thoại hiển thị giao diện Android và chạy các app của chính nó. Bạn có thể đặt điện thoại cạnh laptop rồi chuyển thao tác sang nó như khi đưa chuột sang một màn hình khác.

VietDesk chạy trên laptop. Điện thoại dùng Gỡ lỗi không dây của Android và không cần cài APK VietDesk. Chế độ điều khiển dùng scrcpy 5.0.1 với video, âm thanh và đồng bộ clipboard tự động tắt.

## Mở VietDesk

**Windows x64.** Chạy `Setup-VietDesk.cmd` một lần nếu chưa có môi trường chạy. Sau đó mở `Start-VietDesk.cmd`. Cần Python 3.10 trở lên có Tk. Bộ cài tải gói scrcpy chính thức và kiểm tra SHA-256 trước khi giải nén.

**Ubuntu x64.** Cài Python, Tk và venv nếu máy chưa có, sau đó chạy:

```sh
sh ./setup-ubuntu.sh
.venv/bin/python -m vietdesk
```

## Kết nối đúng điện thoại

1. Cho laptop và điện thoại vào cùng mạng Wi-Fi. Trên điện thoại bật **Tùy chọn nhà phát triển → Gỡ lỗi không dây**.
2. Bấm **Hiện QR ghép nối** trong VietDesk. Trên điện thoại muốn điều khiển, chọn **Ghép nối thiết bị bằng mã QR** trong chính trang Gỡ lỗi không dây rồi quét. Nếu QR không hoạt động, dùng mục **Ghép bằng mã sáu số**. Cổng ghép và cổng kết nối được hiển thị ở hai màn hình khác nhau trên Android.
3. Kiểm tra tên mẫu máy và kết nối hiện trong VietDesk rồi bấm **Dùng thiết bị này**. Nếu Android đã báo kết nối mà VietDesk chưa hiện tên máy, bấm **Nhận điện thoại đang kết nối**. Khi không phát hiện được điện thoại, có thể điền IP:cổng từ trang Gỡ lỗi không dây và bấm **Kết nối thiết bị đã ghép**.
4. Trên **Windows hoặc Ubuntu Xorg**, chọn bên đặt điện thoại và vùng dọc của **Cổng mép màn hình**. Giữ chuột một nhịp trong vùng đó để sang Android. Lắc nhanh ngang trái–phải để quay về laptop bằng chuột. **F12** vẫn dùng được. Trên **Ubuntu Wayland**, dùng cửa sổ điều khiển scrcpy, với Alt hoặc Super để nhả chuột theo phím tắt của scrcpy.
5. Clipboard văn bản chỉ được gửi khi bấm **Gửi clipboard sang Android** hoặc **Lấy clipboard từ Android**. Trong cửa sổ scrcpy trên Wayland dùng tổ hợp Alt+C hoặc Alt+V thay thế. Nếu Android chưa trả clipboard, mở khóa máy và kiểm tra clipboard có văn bản trước khi mở phiên mới.

Nút **Dừng phiên** trả chuột và phím về laptop. Quyền đã ghép với laptop được quản lý riêng trong Android, tại **Gỡ lỗi không dây → Thiết bị đã ghép nối**. Bản này cần chạy thử trên Redmi K70 Pro để kiểm tra khả năng UHID, gõ tiếng Việt bằng bộ gõ của điện thoại và clipboard của HyperOS.

Tùy chọn mép hiện tại áp dụng cho mép trái/phải ngoài cùng của desktop. Chọn một đoạn mép hoặc màn hình cụ thể trong cụm nhiều màn hình vẫn ở phần thiết kế.

Khi đang điều khiển trên Windows hoặc Xorg, **F8** mở ô soạn tiếng Việt bằng bộ gõ laptop. Bấm **Gửi và dán** để đặt văn bản vào clipboard Android và dán vào ô đang mở. **Ctrl+Alt+C** lấy clipboard và **Ctrl+Alt+V** gửi clipboard sang điện thoại. Nút hông chuột điều hướng **Quay lại** và **Đa nhiệm**; nút giữa về **Màn hình chính**.

Windows có vạch cổng mép và HUD báo trạng thái, không nhận nhấp chuột. Sau lần xác nhận điện thoại, VietDesk có thể lưu định danh ADB để nút **Kết nối lại** tìm đúng thiết bị qua mDNS. VietDesk không lưu mã ghép, QR hoặc nội dung soạn nhanh.

## Kiểm thử

```sh
python -m unittest discover -s tests -v
```

[Thư mục thiết kế](thiet-ke/) · [Thiết kế hệ thống](thiet-ke/thiet-ke-he-thong.md) · [Thiết kế giao diện](thiet-ke/thiet-ke-giao-dien.md) · [Bản mẫu giao diện (HTML)](thiet-ke/giao-dien-mau.html) · [scrcpy 5.0.1](https://github.com/Genymobile/scrcpy/releases/tag/v5.0.1)
