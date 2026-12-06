# Kế hoạch Triển khai Hoàn thiện VietDesk theo Thiết kế

**Tài liệu đi kèm** · [Thiết kế giai đoạn Windows](thiet-ke-windows.md) · [Thiết kế giao diện](thiet-ke-giao-dien.md) · [Thiết kế hệ thống](thiet-ke-he-thong.md) · [Bản mẫu giao diện (HTML)](giao-dien-mau.html)

Tài liệu này lập lộ trình code chi tiết để hoàn thành toàn bộ các bản thiết kế của VietDesk, dựa trên nền tảng đã có kiểm thử tự động (19 test pass) tại nhánh `main`.

> [!NOTE]
> **Phần nền đã hoàn thành trong mã nguồn hiện tại:**
> Ghép nối QR / mã 6 số đối chiếu mDNS TLS GUID ([adb.py](../vietdesk/adb.py)), điều khiển UHID chuột/phím/nút hông ([session.py](../vietdesk/session.py), [protocol.py](../vietdesk/protocol.py)), **Clipboard chung hai chiều** có công tắc tạm dừng OTP/mật khẩu ([win_clipboard.py](../vietdesk/win_clipboard.py)), **Khóa chuột ở laptop**, **Nhớ màn hình & vị trí Redmi** kèm tự tạm dừng khi rút màn hình ngoài ([settings.py](../vietdesk/settings.py), [win_input.py](../vietdesk/win_input.py)), **3 nấc trạng thái kèm bước còn thiếu** ([app.py](../vietdesk/app.py)) và **Thử cổng mép tại chỗ + HUD xuyên chuột** ([hud.py](../vietdesk/hud.py)).

---

## Sơ đồ phụ thuộc các giai đoạn triển khai

```mermaid
flowchart LR
    P1["Giai đoạn 1\nWatchdog rảnh & Khay hệ thống"] --> P2["Giai đoạn 2\nUI Sáng/Tối, Kéo thả Map &\nCửa sổ Màn hình ĐT"]
    P2 --> P3["Giai đoạn 3\nCông cụ Zero-APK &\nKệ thả Tệp / Link / VietQR"]
    P2 --> P4["Giai đoạn 4\nĐồng bộ Ubuntu\n(Xorg & Wayland Portal)"]
    P3 --> P5["Giai đoạn 5\nPhụ kiện Web nội bộ\n(TouchDeck · Laser · Trackpad)"]
    P4 --> P6["Giai đoạn 6\nNghiệm thu Redmi K70 Pro\n& Đóng gói"]
    P5 --> P6
```

---

## Giai đoạn 1 — Độ bền kết nối khi rảnh & Menu Khay hệ thống (Ưu tiên số 1 cho Windows)

Giải quyết trọn vẹn các mục còn lại trong [thiet-ke-windows.md](thiet-ke-windows.md):

### Tệp sửa đổi / tạo mới
- **Sửa [session.py](../vietdesk/session.py):**
  - Thêm luồng giám sát nhẹ `_watchdog` (chu kỳ `3.5s`, chạy tách biệt hoàn toàn với luồng hook chuột/phím) kiểm tra `process.poll()` và trạng thái `device` của `serial` qua `adb devices`. Phát hiện ngay trường hợp điện thoại tắt Wi‑Fi hoặc đi khỏi vùng phủ sóng trong lúc máy tính đang để không (vì kết nối TCP `127.0.0.1` tới `adb forward` không tự đóng ngay khi rảnh), từ đó nhả chuột/phím về Windows tức thì.
  - Đảm bảo mọi luồng kết nối lại chỉ đưa phiên về trạng thái *Đã kết nối (chuột ở Windows)* cho tới lần đẩy chuột qua cổng mép tiếp theo.
- **Sửa [win_input.py](../vietdesk/win_input.py):**
  - Lắng nghe thêm thông điệp `WM_DISPLAYCHANGE` (`0x007E`) trên cửa sổ ẩn để phát hiện việc rút/cắm màn hình ngoài ngay lập tức kể cả khi người dùng chưa chạm vào chuột.
- **Tạo mới `vietdesk/tray.py`:**
  - Triển khai biểu tượng Khay hệ thống bằng Win32 `Shell_NotifyIconW` thuần `ctypes` (không phụ thuộc thư viện ngoài).
  - Hỗ trợ thu gọn cửa sổ chính xuống khay hệ thống; nhấp đúp để mở lại; menu chuột phải truy cập nhanh: *Mở VietDesk*, *Hiện màn hình điện thoại*, *Khóa / Mở khóa chuột ở laptop*, *Tạm dừng / Tiếp tục Clipboard chung*, *Ngắt kết nối* và *Thoát hẳn*.

---

## Giai đoạn 2 — Giao diện "Spatial Desk Studio" & Cửa sổ Màn hình Điện thoại trực tiếp

Hiện thực hóa thiết kế trực quan tại [thiet-ke-giao-dien.md](thiet-ke-giao-dien.md) và yêu cầu tương tác màn hình điện thoại ngay trên máy tính:

### Tệp sửa đổi / tạo mới
- **Tạo mới `vietdesk/theme.py`:**
  - Định nghĩa bộ style `ttk` hiện đại theo bảng Design Tokens Sáng/Tối (`#0F172A` / `#1E293B` / `#38BDF8` cho Chế độ Tối và `#F8FAFC` / `#FFFFFF` / `#0284C7` cho Chế độ Sáng), đồng bộ màu thanh tiêu đề Windows 11 qua `DwmSetWindowAttribute` và lưu lựa chọn giao diện trong `settings.json`.
- **Sửa [app.py](../vietdesk/app.py):**
  - **Kéo thả trực tiếp trên Bản đồ Bàn làm việc (`portal_map`):** Cho phép dùng chuột nắm hình chiếc điện thoại trên Canvas kéo qua cạnh Trái/Phải và trượt lên/xuống để chỉnh vị trí cổng mép trực quan (đồng bộ hai chiều với thanh trượt và HUD).
  - **Nút `"📱 Hiện màn hình điện thoại"` + tùy chọn `"Tắt màn hình thật trên ĐT"`:**
    - Khởi chạy cửa sổ `scrcpy` có hình từ gói đã xác minh SHA‑256 trong [runtime.py](../vietdesk/runtime.py) (chế độ chuột cảm ứng tự nhiên để không khóa con trỏ máy tính vào cửa sổ, hỗ trợ `--turn-screen-off --stay-awake`, đồng bộ cờ `--clipboard-autosync` theo cài đặt hiện tại).
    - Khi cửa sổ màn hình điện thoại đang mở trên PC, tự động tạm ngắt bắt cổng mép toàn màn hình để chuột đi lại tự do giữa cửa sổ điện thoại và các ứng dụng Windows; tự khôi phục cổng mép ngay khi đóng cửa sổ màn hình điện thoại.

---

## Giai đoạn 3 — Bộ công cụ "Zero-APK" & Kệ thả Mép màn hình

Triển khai Mục 6.2 & 6.4 của [thiet-ke-he-thong.md](thiet-ke-he-thong.md) (mọi công cụ chỉ chạy khi người dùng kích hoạt, không chạy ngầm):

### Tệp tạo mới / sửa đổi
- **Tạo mới `vietdesk/actions.py`:**
  1. **Chụp màn hình điện thoại → Clipboard ảnh PC (`Ctrl+Alt+S` + nút bấm):** Chạy `adb exec-out screencap -p` đọc thẳng PNG qua RAM (không sinh tệp tạm trên điện thoại), giải mã qua GDI+ và đặt đồng thời định dạng `CF_DIB` + `PNG` vào Clipboard Windows để bấm `Ctrl+V` dán ngay vào Word, Zalo PC, PowerPoint, trình duyệt.
  2. **Bắn Link mở thẳng App gốc & Gửi Tệp / Cài APK:** Kiểm tra chặt scheme `http`/`https` và bọc `shlex.quote` chống lỗi ký tự `&`/injection trước khi gọi `am start -a android.intent.action.VIEW`; đẩy tệp vào `/sdcard/Download/VietDesk/` kèm quét `MediaStore`; cài `.apk` sau khi người dùng xác nhận hộp thoại.
  3. **Mở riêng từng App Android thành cửa sổ độc lập:** Đọc danh sách gói ứng dụng người dùng (`pm list packages -3`), cho phép tìm nhanh và mở ứng dụng trên màn hình ảo độc lập (`scrcpy --new-display=1080x2400/420 --start-app=<pkg>`) mà không làm lộ màn hình thật của điện thoại.
  4. **Khoanh vùng mã VietQR gửi sang Điện thoại (`Ctrl+Alt+Q`):** Mở lớp phủ chọn vùng mã QR trên màn hình máy tính, chụp vùng chọn thành PNG trong bộ nhớ và đẩy sang `/sdcard/Pictures/VietDesk/` kèm quét thư viện để mở ứng dụng Ngân hàng chọn ảnh quét nhanh.
  5. **Đổ chuông tìm điện thoại & Tự khóa Laptop khi rời bàn (`Proximity Lock`):** Phát thông báo đánh thức tìm máy; tùy chọn *opt-in* khóa máy tính (`LockWorkStation`) nếu điện thoại mất kết nối liên tục quá ngưỡng (30 giây).
- **Tạo mới `vietdesk/drop_shelf.py`:**
  - Cửa sổ Kệ thả nhỏ gọn sát cổng mép để dán/thả nhanh đường link, chọn tệp/ảnh hoặc kích hoạt khoanh vùng VietQR chỉ với 1 cú nhấp.

---

## Giai đoạn 4 — Đồng bộ nền tảng Ubuntu (Xorg & Wayland)

Hoàn thiện hỗ trợ đa nền tảng theo Mục 3.1 của [thiet-ke-he-thong.md](thiet-ke-he-thong.md):

- **Sửa [x11_input.py](../vietdesk/x11_input.py) & tạo `vietdesk/linux_clipboard.py`:**
  - Đưa chế độ **Thử cổng mép tại chỗ**, chọn màn hình qua XRandR và theo dõi **Clipboard chung hai chiều** (tôn trọng công tắc tạm dừng OTP/mật khẩu) lên Ubuntu Xorg.
- **Tạo `vietdesk/wayland_portal.py`:**
  - Kiểm tra sự hiện diện của `org.freedesktop.portal.InputCapture`; nếu môi trường chưa cấp quyền hoặc thiếu `libei`, hiển thị thông báo rõ ràng và chuyển mượt về nút **Hiện màn hình điện thoại** / cửa sổ điều khiển `scrcpy`.

---

## Giai đoạn 5 — Máy chủ Phụ kiện Web nội bộ (Opt-in Giai đoạn 2)

Triển khai Mục 6.3 của [thiet-ke-he-thong.md](thiet-ke-he-thong.md):

> [!IMPORTANT]
> Theo ghi chú bảo mật trong [thiet-ke-windows.md](thiet-ke-windows.md), trình duyệt di động yêu cầu **Secure Context (HTTPS)** mới cho phép mở camera quét mã trực tiếp trên trang web. Do đó bản đầu của Web Companion tập trung vào 3 mô-đun chạy hoàn toàn qua HTTP LAN xác thực khóa một lần (hoặc nhận chuỗi từ trình quét sẵn có của bàn phím điện thoại), không cần cài chứng chỉ gốc phức tạp.

- **Tạo mới `vietdesk/web_companion.py`:**
  - Máy chủ `ThreadingHTTPServer` nội bộ mặc định **Tắt**, chỉ mở khi người dùng bật hộp thoại **Phụ kiện Web**, sinh khóa phiên ngẫu nhiên một lần (`secrets.token_urlsafe(24)`) nhúng vào mã QR (kèm nút bắn thẳng trang này sang trình duyệt Redmi qua ADB). Đóng hộp thoại là đóng cổng và hủy khóa ngay.
  - Phục vụ giao diện cảm ứng cho điện thoại với:
    1. **Touch Macro Deck:** Tắt/Bật âm thanh/mic, Phát/Tạm dừng/Chuyển bài nhạc, Đổi màn hình ảo Windows, Khóa máy tính.
    2. **Slide & Bút Laser thuyết trình:** Nút Tiến/Lùi slide lớn, đồng hồ đếm giờ bảo vệ đồ án và bàn rê vẽ **chấm đỏ Laser nổi xuyên chuột** chạy mượt trên màn hình máy chiếu của laptop.
    3. **Couch Trackpad & Gửi nhanh văn bản:** Bàn rê chuột từ xa và ô gửi nhanh văn bản/mã quét vào máy tính.

---

## Giai đoạn 6 — Kiểm thử, Đo hiệu năng & Đóng gói

| Hạng mục kiểm tra | Cách xác minh |
| --- | --- |
| **Kiểm thử đơn vị (`tests/`)** | Bổ sung `tests/test_watchdog_and_actions.py` và `tests/test_web_companion.py` kiểm tra: phát hiện rớt mạng khi rảnh, chống shell injection cho URL/tên tệp/tên gói Android, tạo lệnh cửa sổ màn hình ĐT, xác thực token một lần của Web Companion, chuyển đổi trạng thái Khay hệ thống. |
| **Nghiệm thu thiết bị thật (Redmi K70 Pro)** | Đo độ trễ chuyển mép, độ trễ Clipboard chung với Zalo/Messenger trên HyperOS, mức chiếm RAM khi rảnh, thử tắt Wi‑Fi đột ngột khi đang giữ phím/chuột và thử rút màn hình phụ. |
| **Đóng gói bản chạy (sau nghiệm thu)** | Cấu hình script đóng gói gọn nhẹ (`.exe` Portable trên Windows và gói chạy trên Ubuntu) chỉ sau khi hoàn tất kiểm thử thực tế trên Redmi K70 Pro. |
