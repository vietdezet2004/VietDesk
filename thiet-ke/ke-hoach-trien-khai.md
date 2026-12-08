# Kế hoạch Triển khai Hoàn thiện VietDesk theo Thiết kế

**Tài liệu đi kèm** · [Thiết kế giai đoạn Windows](thiet-ke-windows.md) · [Thiết kế giao diện](thiet-ke-giao-dien.md) · [Thiết kế hệ thống](thiet-ke-he-thong.md) · [Bản mẫu giao diện (HTML)](vietdesk-prototype.html)

Tài liệu lưu lộ trình từ nền điều khiển đến các tiện ích tương tác hai chiều. Các nhãn v1.0–v2.5 đánh dấu nhóm thiết kế. VietDesk dùng Python/Tk và ADB/scrcpy, cùng các phụ thuộc được khai báo trong [requirements.txt](../requirements.txt).

**Đợt tiếp theo** · [App Android, Display 3 và độ bền kết nối](#app-android-display-3-va-do-ben-ket-noi)

> [!NOTE]
> **Đối chiếu với mã hiện tại**
> - **Cốt lõi:** Ghép nối QR / mã 6 số đối chiếu mDNS TLS GUID ([adb.py](../vietdesk/adb.py)), điều khiển UHID chuột/phím/nút hông ([session.py](../vietdesk/session.py), [protocol.py](../vietdesk/protocol.py)), **Clipboard văn bản hai chiều** có công tắc tạm dừng OTP/mật khẩu ([win_clipboard.py](../vietdesk/win_clipboard.py)), **Khóa chuột ở laptop**, **Nhớ màn hình & vị trí ĐT** ([settings.py](../vietdesk/settings.py), [win_input.py](../vietdesk/win_input.py)), **3 nấc trạng thái** ([app.py](../vietdesk/app.py)) và **HUD xuyên chuột** ([hud.py](../vietdesk/hud.py)).
> - **Giai đoạn 1–3 & 5 (v1):** Watchdog rảnh, Khay hệ thống ([tray.py](../vietdesk/tray.py)), giao diện tối xanh lá ([theme.py](../vietdesk/theme.py)), Cửa sổ màn hình ĐT ([preview.py](../vietdesk/preview.py)), Công cụ Zero-APK đợt 1 ([actions.py](../vietdesk/actions.py), [drop_shelf.py](../vietdesk/drop_shelf.py), [win_images.py](../vietdesk/win_images.py)) và Phụ kiện Web v1 qua `adb reverse` ([web_companion.py](../vietdesk/web_companion.py), [web_windows.py](../vietdesk/web_windows.py)).
> - **Mở rộng v2.1 – v2.5 (Giai đoạn 7–11 dưới đây):** Các mục phía dưới ghi mô-đun và tiêu chí nghiệm thu cho từng tính năng. Kiểm thử tự động và chạy thử cửa sổ Windows dùng dữ liệu mô phỏng. Các bài nghiệm thu với điện thoại thật được theo dõi riêng.

---

## Sơ đồ phụ thuộc tổng thể các giai đoạn triển khai

```mermaid
flowchart LR
    subgraph DONE["Đợt 1 · Đã có mã trên Windows"]
        P1["GĐ 1: Watchdog &\nKhay hệ thống"] --> P2["GĐ 2: Giao diện desktop &\nCửa sổ Màn hình ĐT"]
        P2 --> P3["GĐ 3: Zero-APK v1 &\nDropShelf 1 chiều"]
        P3 --> P5["GĐ 5: Phụ kiện Web v1\n(adb reverse)"]
    end

    subgraph NEXT["Đợt 2 · Lộ trình Mở rộng 11 Tính năng Mới (v2.1 – v2.5)"]
        P7["GĐ 7: Tệp & Ảnh 2 chiều\n(Lấy mới nhất · Ảnh Clipboard)"]
        P8["GĐ 8: Web Companion v2\n(Gửi ảnh · Cuộn 2 ngón · Hồ sơ)"]
        P9["GĐ 9: Cầu nối Media scrcpy\n(Audio · Quay màn · Webcam)"]
        P10["GĐ 10: Cầu nối USB→Wi-Fi\n& Giám sát Pin/Bộ nhớ"]
        P11["GĐ 11: Auto DND thuyết trình\n& Toast / Smart OTP"]
    end

    P3 --> P7
    P5 --> P8
    P7 --> P8
    P2 --> P9
    P1 --> P10
    P10 --> P11
    P2 --> P4["GĐ 4: Đồng bộ Ubuntu\n(Xorg & Wayland)"]
    P8 & P9 & P11 & P4 --> P6["GĐ 6: Nghiệm thu Thiết bị thật\n& Đóng gói"]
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
  - Áp dụng nền tối, xanh lá, trắng và đỏ cho desktop. Đồng bộ thanh tiêu đề Windows với giao diện tối. [Bảng màu](thiet-ke-giao-dien.md#4-bảng-màu-và-triển-khai-giao-diện)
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

## Giai đoạn 6 — Kiểm thử, Đo hiệu năng & Đóng gói (Chốt sau cùng)

| Hạng mục kiểm tra | Cách xác minh |
| --- | --- |
| **Kiểm thử đơn vị (`tests/`)** | Chạy toàn bộ bộ kiểm thử tự động (`python -m unittest discover -s tests -v`) bao phủ từ Giai đoạn 1 đến Giai đoạn 11: không có lỗi rớt socket (`WinError 10053`), chống shell injection trên mọi lệnh ADB, giải phóng tài nguyên GDI+/Win32/tiến trình phụ `scrcpy` sạch sẽ. |
| **Nghiệm thu thiết bị thật (Redmi K70 Pro)** | Đo độ trễ chuyển mép, độ trễ Clipboard văn bản & ảnh với Zalo/Messenger trên HyperOS, truyền âm thanh Opus, quay màn hình `.mkv`, mức chiếm RAM khi rảnh, thử tắt Wi‑Fi đột ngột khi đang giữ phím/chuột và thử rút màn hình phụ. |
| **Đóng gói bản chạy (sau nghiệm thu)** | Cấu hình script đóng gói gọn nhẹ (`.exe` Portable trên Windows và gói chạy trên Ubuntu) chỉ sau khi hoàn tất kiểm thử thực tế trên thiết bị thật. |

---

# LỘ TRÌNH MỞ RỘNG ĐỢT 2 — 11 TÍNH NĂNG NÂNG CAO (v2.1 – v2.5)

Thứ tự triển khai dưới đây được sắp xếp theo tiêu chí **giá trị sử dụng hàng ngày cao nhất trước, ít rủi ro phá vỡ luồng cũ và tái sử dụng tối đa hạ tầng sẵn có**.

---

## Giai đoạn 7 — Trao đổi Tệp & Ảnh Hai chiều tức thì (Tính năng #1 & #2)

Hoàn thiện chiều **Điện thoại → PC** và đồng bộ **Clipboard Ảnh PC → Điện thoại** (Mục 6.5 của [thiet-ke-he-thong.md](thiet-ke-he-thong.md)):

### 7.1 Tệp sửa đổi / tạo mới
- **Mở rộng [win_images.py](../vietdesk/win_images.py):**
  - Thêm hàm `read_clipboard_png(owner=None) -> bytes | None`:
    - Mở Clipboard Windows có cơ chế thử lại ngắn (6 lần × 25 ms).
    - Nếu có định dạng đã đăng ký `"PNG"`, đọc trực tiếp mảng byte và kiểm tra chữ ký `PNG_SIGNATURE`.
    - Nếu chỉ có `CF_DIB` (`8`), giải mã `BITMAPINFOHEADER` (`biWidth`, `biHeight`, `biBitCount` 24/32-bit, xử lý ảnh ngược chiều bottom-up lẫn top-down) và đóng gói thành PNG chuẩn qua `zlib` tương tự `capture_region()`.
  - Nâng cấp `_png_to_dib()` thành `image_bytes_to_dib(raw)` (vì `GdipCreateBitmapFromStream` của GDI+ vốn hỗ trợ giải mã tự nhiên cả **JPEG, PNG, BMP, GIF** từ bộ nhớ), cho phép `copy_image(raw, owner)` nạp thẳng cả ảnh `.jpg` chụp từ camera điện thoại vào Clipboard Windows (`CF_DIB` + `PNG` khi nguồn là PNG).
- **Mở rộng [actions.py](../vietdesk/actions.py):**
  - Thêm `send_clipboard_image(png_bytes)`: đẩy nguyên tử qua tệp `.part` vào `/sdcard/Pictures/VietDesk/Clip-<timestamp>.png` và gọi `scan()` để ảnh hiện đầu thư viện Android.
  - Thêm `pull_latest_photo(dest_dir)` và `pull_latest_download(dest_dir, max_bytes=200 * 1024 * 1024)`:
    - Chạy lệnh `adb shell` an toàn liệt kê tệp kèm mtime & kích thước (`stat -c '%Y %s %n'`) trong `/sdcard/DCIM/Camera`, `/sdcard/Pictures/Screenshots`, `/sdcard/Pictures` (cho ảnh `.jpg/.jpeg/.png/.webp`) hoặc `/sdcard/Download` (cho tệp tải về, bỏ qua `.part`/`.crdownload`).
    - Kiểm tra chống path traversal và giới hạn dung lượng trước khi gọi `adb pull <remote> <local_part>` rồi đổi tên nguyên tử sang `Downloads/VietDesk/<filename>`.
- **Mở rộng [drop_shelf.py](../vietdesk/drop_shelf.py), [win_input.py](../vietdesk/win_input.py), [tray.py](../vietdesk/tray.py) & [app.py](../vietdesk/app.py):**
  - Bổ sung khu vực **"Lấy nhanh về PC"** trên `DropShelf` với 2 nút: *Lấy ảnh mới nhất (`Ctrl+Alt+D`)* (tải về + nạp vào Clipboard ảnh Windows + báo HUD) và *Lấy tệp Download mới nhất* (tải về + mở chọn tệp qua `explorer.exe /select,`).
  - Bổ sung nút *Đẩy ảnh Clipboard PC (`Ctrl+Alt+P`)* trên `DropShelf`, cửa sổ chính và phím tắt toàn cục.

### 7.2 Tiêu chí kiểm thử (`tests/test_two_way_files.py`)
- Kiểm thử đọc/ghi vòng lặp `CF_DIB` ↔ `PNG` trên Windows (`read_clipboard_png` sau `copy_image`), nạp ảnh JPEG vào `CF_DIB`.
- Kiểm thử chọn đúng tệp mới nhất theo `mtime`, bỏ qua tệp tạm `.crdownload`/`.part`, từ chối tệp vượt ngưỡng `max_bytes` hoặc tên tệp chứa ký tự lạ/`..`.

---

## Giai đoạn 8 — Phụ kiện Web v2: Gửi ảnh Camera, Cuộn 2 ngón & Hồ sơ Macro (Tính năng #3 & #11)

Nâng cấp [web_companion.py](../vietdesk/web_companion.py) và [web_windows.py](../vietdesk/web_windows.py) thành bàn điều khiển đa năng không lỗi kết nối (Mục 6.5.3 & 6.8.2):

### 8.1 Tệp sửa đổi
- **Sửa lỗi nền & mở rộng [web_companion.py](../vietdesk/web_companion.py):**
  - **Khắc phục triệt để `WinError 10053` trên Windows:** Viết hàm `_drain_body(handler, max_drain=65536)` đọc xả phần thân gói tin trước khi trả phản hồi `401/403/413` kèm header `Connection: close` khi từ chối, đảm bảo `test_web_companion.py` xanh 100% trên Windows.
  - **Điểm cuối tải ảnh `POST /upload` (`BODY_LIMIT_UPLOAD = 25 * 1024 * 1024`):**
    - Nhận luồng byte ảnh thô (`application/octet-stream` kèm header `X-File-Name` đã làm sạch) từ thẻ `<input type="file" accept="image/*" capture="environment">` trên trình duyệt điện thoại.
    - Kiểm tra chữ ký đầu tệp (`PNG`, `JPEG FF D8 FF`, `WEBP RIFF....WEBP`), lưu vào `Pictures/VietDesk/PhoneCam-<timestamp>.<ext>` và gọi callback nạp thẳng vào **Clipboard ảnh Windows** để bấm `Ctrl+V` dán ngay.
  - **Cử chỉ bàn rê 2 ngón & 3 ngón trên giao diện HTML/JS nhúng:**
    - Theo dõi tập `Map` các `PointerEvent` đang chạm:
      - 1 ngón: di chuột (`move`), chạm nhanh nhấp trái (`click`).
      - 2 ngón chạm nhanh: nhấp chuột phải (`right_click`); 2 ngón kéo dọc: gửi lệnh cuộn mượt (`scroll`, giá trị `dy` có giảm tốc).
      - 3 ngón vuốt ngang: chuyển Desktop ảo (`desktop_left` / `desktop_right`).
  - **Bộ chọn Hồ sơ Macro (`App Macro Profiles`):**
    - Tab chuyển nhanh trên Web: *Chung* (`Copy`, `Paste`, `Undo`, `Alt+Tab`, `Win+Shift+S`), *Thuyết trình* (`Bắt đầu chiếu F5`, `Màn đen B`, `Lùi/Tiến`) và *VS Code* (`Ctrl+P`, `Ctrl+Shift+P`, `Ctrl+\`` mở Terminal, `Shift+Alt+F`).
- **Mở rộng [web_windows.py](../vietdesk/web_windows.py):**
  - Triển khai thực thi các hành động mới (`right_click`, `scroll` qua `MOUSEEVENTF_WHEEL`, và các tổ hợp phím tắt đã định sẵn trong danh sách trắng `SAFE_SHORTCUTS`, tuyệt đối không cho phép Web gửi mã phím `vk` tùy ý).

### 8.2 Tiêu chí kiểm thử (`tests/test_web_companion.py`)
- Xác nhận test hiện có chạy pass 100% không còn `ConnectionAbortedError`.
- Kiểm thử `/upload`: từ chối khi thiếu cookie/sai `Origin`, từ chối tệp giả mạo chữ ký ảnh hoặc quá dung lượng, chấp nhận PNG/JPEG hợp lệ.
- Kiểm thử `valid_command` với `scroll`, `right_click` và danh sách trắng phím tắt hồ sơ Macro.

---

## Giai đoạn 9 — Cầu nối Đa phương tiện `scrcpy 5.0.1`: Âm thanh, Quay màn hình & Webcam/Mic (Tính năng #4, #5 & #6)

Khai thác toàn diện các cờ âm thanh, ghi hình và camera đã xác minh trên gói `scrcpy 5.0.1` (Mục 6.6):

### 9.1 Tệp tạo mới / sửa đổi
- **Tạo mới `vietdesk/media_bridge.py` & mở rộng [preview.py](../vietdesk/preview.py):**
  - Chuẩn hóa bộ quản lý tiến trình phụ `MediaBridge` quản lý độc lập 3 luồng (ngăn xung đột cổng/phiên và tự dọn dẹp khi ngắt kết nối hoặc thoát app):
    1. **Cửa sổ màn hình ĐT có tùy chọn Âm thanh (`preview.py`):** Thêm tham số `audio=False, audio_dup=False`. Khi `audio=True`, bỏ `--no-audio`, truyền `--audio-codec=opus` và `--audio-source=playback --audio-dup` (nếu chọn phát song song) hoặc `--audio-source=output`.
    2. **Chế độ Chỉ nghe âm thanh ĐT (`start_audio_only` / `stop_audio_only`):** Chạy `scrcpy --serial=<s> --no-video --no-window --no-control --audio-source=output --audio-codec=opus`.
    3. **Quay màn hình ĐT ngầm (`start_recording` / `stop_recording` — `Ctrl+Alt+R`):**
       - Lưu vào `Videos/VietDesk/VietDesk-<YYYYMMDD-HHMMSS>.mkv` với `--no-window --no-control --record=<path> --record-format=mkv` (tùy chọn `--no-audio` hoặc thu kèm tiếng ĐT).
       - Khởi tạo với `CREATE_NEW_PROCESS_GROUP` trên Windows; khi dừng, gửi `signal.CTRL_BREAK_EVENT` (Windows) hoặc `SIGINT` (Linux) và chờ tối đa `3 giây` để `scrcpy` ghi trọn vẹn phần kết thúc tệp video trước khi mở chọn tệp.
    4. **Camera & Mic điện thoại làm Webcam/Máy soi (`start_camera`):**
       - Kiểm tra phiên bản SDK Android (`adb shell getprop ro.build.version.sdk` >= 31 / Android 12; nếu thấp hơn thì báo rõ yêu cầu Android 12+).
       - Chạy `scrcpy --serial=<s> --video-source=camera --camera-facing=<back|front> --camera-size=1920x1080 --camera-fps=30` kèm tùy chọn `--camera-torch` (đèn bàn soi tài liệu), `--audio-source=mic-camcorder` (thu mic) hoặc `--no-audio`, `--window-borderless` (khung sạch cho OBS Virtual Camera trên Windows) và `--v4l2-sink=/dev/videoN` (nếu chạy trên Ubuntu có loopback).
- **Cập nhật [app.py](../vietdesk/app.py), [tray.py](../vietdesk/tray.py) & [settings.py](../vietdesk/settings.py):**
  - Thêm khung **"Cầu nối Màn hình, Âm thanh & Camera"** trên cửa sổ chính và mục bật/tắt nhanh *Nghe âm thanh ĐT* / *Quay màn hình ĐT* trong menu Khay hệ thống.

### 9.2 Tiêu chí kiểm thử (`tests/test_media_bridge.py`)
- Kiểm thử hàm tạo tham số dòng lệnh cho đủ các tổ hợp: màn hình có/không tiếng, chỉ âm thanh, quay màn hình `.mkv`, camera trước/sau/flash/mic/v4l2, kiểm tra chặn dưới Android 12.
- Kiểm thử vòng đời dừng ghi hình gửi đúng tín hiệu đóng an toàn trước khi `terminate()`.

---

## Giai đoạn 10 — Cầu nối USB → Wi‑Fi 1 chạm & Giám sát Pin / Dung lượng (Tính năng #7 & #10)

Giải quyết bài toán mạng chặn mDNS/máy kén QR và hiển thị thông số sức khỏe thiết bị trực tiếp (Mục 6.7.1 & 6.8.1):

### 10.1 Tệp tạo mới / sửa đổi
- **Mở rộng [adb.py](../vietdesk/adb.py):**
  - Thêm `usb_devices(devices)`: lọc danh sách thiết bị đang kết nối qua cáp USB ở trạng thái `device` (serial không phải dạng `ip:port` và không phải `_adb-tls-`).
  - Thêm `bridge_usb_to_wifi(usb_serial, port=5555) -> str`:
    1. Đọc địa chỉ IPv4 Wi‑Fi của điện thoại qua `adb -s <usb_serial> shell ip -o -4 addr show wlan0` (rơi về `ip route get 1.1.1.1` nếu tên giao diện khác như `wlan1`), xác thực IP thuộc dải mạng nội bộ (`ipaddress.ip_address(ip).is_private`).
    2. Gọi `adb -s <usb_serial> tcpip <port>`.
    3. Thử kết nối `adb connect <ip>:<port>` tối đa 4 nhịp (mỗi nhịp cách `0.6s` vì daemon `adbd` trên điện thoại khởi động lại khi chuyển sang TCP).
    4. Xác minh serial `<ip>:<port>` xuất hiện trong `adb devices` và trả về endpoint để VietDesk lưu/chuyển phiên ngay.
- **Tạo mới `vietdesk/telemetry.py`:**
  - Hàm `parse_battery(text)` và `parse_storage(text)` tách biệt hoàn toàn khỏi I/O để dễ viết unit test:
    - Trích `level`, `scale` → `% pin` và trạng thái sạc (`AC powered`, `USB powered`, `Wireless powered`) từ `dumpsys battery`.
    - Trích số GB trống trên phân vùng `/data` (hoặc `/storage/emulated`) từ `df -k /data`.
  - Bộ lập lịch nhẹ trong `App` (chu kỳ `60s` trên luồng nền, bỏ qua nếu lệnh trước chưa xong hoặc phiên đang ngắt) cập nhật nhãn thông số trên thẻ thiết bị và `tray.update_tooltip(...)`; phát cảnh báo 1 lần qua Tray/HUD khi pin `< 15%` và không sạc (chỉ đặt lại cờ khi pin sạc lên `>= 20%`).
- **Cập nhật [app.py](../vietdesk/app.py) & [tray.py](../vietdesk/tray.py):**
  - Hiển thị nút **"⚡ Chuyển sang Wi‑Fi qua cáp USB"** ngay khi phát hiện cáp USB đang cắm, cùng huy hiệu `🔋 84% · Trống 112 GB` trên thẻ thiết bị.

### 10.2 Tiêu chí kiểm thử (`tests/test_usb_and_telemetry.py`)
- Kiểm thử `parse_battery` và `parse_storage` với mẫu đầu ra thực tế của Android 11–15 / HyperOS / OneUI.
- Kiểm thử `bridge_usb_to_wifi` với mock ADB: trích đúng IP LAN từ `wlan0`, từ chối IP công cộng/lỗi không bật Wi‑Fi, thử lại khi `adbd` đang khởi động lại và chống trùng lặp cảnh báo pin yếu.

---

## Giai đoạn 11 — Chế độ Thuyết trình Auto DND & Đồng bộ Thông báo Toast / Smart OTP (Tính năng #8 & #9)

Bổ sung các tiện ích thông minh chạy opt-in và tuyệt đối an toàn quyền riêng tư (Mục 6.7.2 & 6.7.3):

### 11.1 Tệp tạo mới / sửa đổi
- **Tạo mới `vietdesk/dnd.py` (Auto DND có khôi phục trạng thái):**
  - Lớp `DndGuard(actions)`:
    - `enter()`: đọc trạng thái gốc qua `settings get global zen_mode` (0 = tắt, 1 = ưu tiên, 2 = tắt hết, 3 = chỉ báo thức). Nếu đang `0`, gọi `cmd notification set_dnd priority` và ghi nhớ rằng chính VietDesk đã bật.
    - `exit()`: chỉ tắt trả về `cmd notification set_dnd off` nếu chính VietDesk đã bật trước đó (không tự ý tắt DND nếu người dùng vốn đã bật sẵn từ trước!). Đăng ký dọn dẹp cả khi đóng Web Companion, đóng cửa sổ trình chiếu và khi thoát ứng dụng.
- **Tạo mới `vietdesk/notifications.py` (Toast & Smart OTP thuần RAM):**
  - Hàm phân tích `parse_notifications(dumpsys_text)` trích `(key, package, post_time, title, text)` từ đầu ra `dumpsys notification --noredact`, tự động bỏ qua các thông báo hệ thống nền (`FLAG_ONGOING_EVENT`, thanh tiến trình nhạc/hệ thống, thông báo của chính `vietdesk-find`) và nhận diện mẫu `REDACTED`.
  - Hàm `extract_otp(title, text) -> str | None`: dùng biểu thức chính quy có kiểm tra ngữ cảnh từ khóa tiếng Việt/Anh (`otp`, `mã xác thực`, `mã xác nhận`, `verification`, `passcode`, `ma otp`) để bắt mã 4–8 chữ số, tránh bắt nhầm số tiền chuyển khoản hoặc số điện thoại/năm sinh.
  - Bộ theo dõi `NotificationWatcher` (mặc định **Tắt**, chỉ chạy khi người dùng bật công tắc *Báo thông báo & OTP*):
    - Lần quét đầu tiên chỉ ghi nhận mốc `seen_keys` hiện có (không bắn lại hàng loạt thông báo cũ).
    - Khi có thông báo mới từ các gói được phép, hiển thị bóng thông báo hệ thống qua `WindowsTray.notify(title, message)` (`Shell_NotifyIconW` với cờ `NIF_INFO = 0x00000010`, thuần `ctypes`).
    - Nếu phát hiện mã OTP mới, lưu mã trong biến RAM tạm thời, bật mục **"🔑 Chép mã OTP vừa nhận (<mã ẩn một phần>)"** trên cửa sổ/Tray; khi người dùng bấm chép (hoặc bật tự chép OTP), ghi vào Clipboard riêng tư kèm `GetClipboardSequenceNumber()` và hẹn giờ `45 giây` sau: nếu số thứ tự clipboard vẫn là của lần ghi OTP đó thì xóa trắng clipboard để bảo mật.
- **Cập nhật [tray.py](../vietdesk/tray.py), [settings.py](../vietdesk/settings.py) & [app.py](../vietdesk/app.py):**
  - Mở rộng `IconData` trong `tray.py` thêm các trường `szInfo[256]`, `uTimeoutOrVersion`, `szInfoTitle[64]`, `dwInfoFlags` chuẩn `NOTIFYICONDATAW` để phát thông báo góc màn hình Windows.
  - Thêm hai công tắc opt-in rõ ràng (*Tự bật DND khi thuyết trình* và *Hiện thông báo ĐT & gợi ý OTP*) lưu theo từng hồ sơ thiết bị trong `settings.py`.

### 11.2 Tiêu chí kiểm thử (`tests/test_dnd_and_notifications.py`)
- Kiểm thử `DndGuard`: giữ nguyên DND nếu người dùng đã bật sẵn trước phiên, khôi phục về `off` nếu do VietDesk bật.
- Kiểm thử `parse_notifications` (lọc ongoing, chống bắn lặp thông báo cũ, phát hiện bản Android ẩn `REDACTED`) và `extract_otp` (bắt chuẩn OTP ngân hàng/Zalo/Google, không bắt nhầm chuỗi `"Chuyển khoản 500000 VND"` hay năm `"2026"`).
- Kiểm thử bộ hẹn giờ tự xóa OTP sau 45 giây: xóa đúng khi người dùng chưa chép gì mới, và **giữ nguyên** nếu người dùng đã chép nội dung khác đè lên trong lúc chờ.

---

## Tổng hợp Ma trận Ánh xạ 11 Tính năng Mới

| # | Tính năng | Mục Thiết kế | Giai đoạn Code | Mô-đun chính |
| --- | --- | --- | --- | --- |
| 1 | Lấy ảnh & tệp mới nhất từ ĐT → PC (`Ctrl+Alt+D`) | Hệ thống 6.5.1 · UI 2.4 | **Giai đoạn 7** | `actions.py`, `win_images.py`, `drop_shelf.py` |
| 2 | Đồng bộ Clipboard ảnh PC → ĐT (`Ctrl+Alt+P`) | Hệ thống 6.5.2 · UI 2.4 | **Giai đoạn 7** | `win_images.py`, `actions.py`, `win_input.py` |
| 3 | Chụp & gửi ảnh từ Web Companion lên PC | Hệ thống 6.5.3 · UI 2.5 | **Giai đoạn 8** | `web_companion.py`, `win_images.py` |
| 4 | Truyền âm thanh Android sang loa/tai nghe PC | Hệ thống 6.6.1 · UI 2.1 | **Giai đoạn 9** | `media_bridge.py`, `preview.py`, `tray.py` |
| 5 | Quay màn hình điện thoại nhanh (`Ctrl+Alt+R`) | Hệ thống 6.6.2 · UI 2.1 | **Giai đoạn 9** | `media_bridge.py`, `app.py`, `tray.py` |
| 6 | Điện thoại làm Webcam & Micro không dây | Hệ thống 6.6.3 · UI 2.1 | **Giai đoạn 9** | `media_bridge.py`, `app.py` |
| 7 | Hiện `% pin`, trạng thái sạc & dung lượng trống | Hệ thống 6.7.1 · UI 2.1 | **Giai đoạn 10** | `telemetry.py`, `app.py`, `tray.py` |
| 8 | Tự bật/khôi phục Không làm phiền (`Auto DND`) | Hệ thống 6.7.2 · UI 2.1 | **Giai đoạn 11** | `dnd.py`, `web_companion.py`, `app.py` |
| 9 | Thông báo Android lên Windows Toast & Smart OTP | Hệ thống 6.7.3 · UI 2.1 | **Giai đoạn 11** | `notifications.py`, `tray.py`, `win_clipboard.py` |
| 10 | Cầu nối USB → Wi‑Fi 1 chạm (`tcpip 5555`) | Hệ thống 6.8.1 · UI 2.1 | **Giai đoạn 10** | `adb.py`, `app.py` |
| 11 | Web Companion v2: Cuộn 2 ngón & Hồ sơ Macro | Hệ thống 6.8.2 · UI 2.5 | **Giai đoạn 8** | `web_companion.py`, `web_windows.py` |

---

<a id="app-android-display-3-va-do-ben-ket-noi"></a>

## App Android, Display 3 và độ bền kết nối

Phạm vi nghiệm thu đợt này là VietDesk trên Windows x64 và app đồng hành trên Android 11 trở lên. App có hai chế độ. **Bảng theo dõi** hiện hiệu năng máy tính và quota agent. **Màn hình mở rộng** là màn hình Windows thật để kéo cửa sổ sang điện thoại, với thanh hiệu năng và quota tùy chọn. VietDesk trên Windows quản lý ghép nối, quyền chia sẻ và nút **Dừng chia sẻ**.

| Mốc | Công việc | Điều kiện hoàn thành |
| --- | --- | --- |
| 12 | Đo lỗi rớt và khôi phục kết nối | Đã chạy ma trận USB/Wi‑Fi trên điện thoại thật, ứng dụng phân biệt được lỗi ADB, scrcpy và luồng app, và tự nối lại đúng thiết bị khi bật tùy chọn. |
| 13 | App Android và bảng hiệu năng | Ghép QR qua USB và Wi‑Fi, xem số liệu thực, tùy chỉnh bố cục, ngắt và nối lại phiên. |
| 14 | Quota Claude Code, Codex và Antigravity | Ba nguồn có ca đối chiếu với tài khoản thật phù hợp, xử lý được trạng thái thiếu dữ liệu và kết nối lỗi. |
| 15 | Display 3 | Windows thấy màn hình mở rộng, cửa sổ và con trỏ đi sang được, ngắt kết nối có kiểm soát, có bản cài thử cài và gỡ được. |
| 16 | Cải tiến VietDesk desktop | Gửi nhiều tệp, ghim ứng dụng và xem trước ảnh dùng được từ các luồng hiện có. Có thể thực hiện độc lập với driver Display 3. |

Thứ tự thực hiện là kiểm chứng kết nối hiện tại, dựng phiên app và bảng hiệu năng, rồi tích hợp quota. Ngay khi có đường truyền app, làm bản thử Display 3 tối thiểu để kiểm tra driver và luồng hình trên thiết bị thật. Bản phát hành chế độ màn hình mở rộng phụ thuộc vào kết quả thử này và quy trình ký, cài, gỡ driver.

### Giai đoạn 12 — Giữ và khôi phục kết nối

**Đã có trong mã.** Phiên điều khiển kiểm tra ADB mỗi 3,5 giây. Khi một lần kiểm tra thất bại, bản sửa thử lại sau 0,5 giây. Kênh thực sự đóng vẫn trả quyền điều khiển về máy tính. Bộ kiểm thử đã mô phỏng lỗi thoáng qua cho USB và Wi‑Fi. Báo cáo cả hai cùng rớt trên thiết bị thật vẫn cần được tái kiểm tra. [Mã quản lý phiên](../vietdesk/session.py) · [Kiểm thử phiên](../tests/test_watchdog_and_actions.py)

1. **Khoanh vùng trên thiết bị thật.** Thử cùng một tác vụ qua USB và Wi‑Fi trong ba chế độ hiện có gồm để rảnh, điều khiển qua mép và mở cửa sổ scrcpy. Thử thêm khóa/mở điện thoại, laptop ngủ/thức, rút cáp và tắt/bật Wi‑Fi. Ghi thời gian tới lúc rớt và loại sự kiện phát hiện trước gồm ADB lỗi, scrcpy thoát, socket đóng hoặc phiên app hết quyền. Nhật ký chẩn đoán chỉ giữ loại sự kiện, thời điểm và phương thức kết nối.
2. **Khôi phục đúng điện thoại.** Tái sử dụng luồng tìm thiết bị đã lưu. Khi chọn **Tự kết nối lại**, thử ngay lúc mạng trở lại hoặc Windows thức dậy, sau đó giãn các lần thử nếu thiết bị chưa sẵn sàng. Thử lại sau đổi IP/cổng chỉ khi xác minh được đúng hồ sơ đã ghép. Nút **Ngắt** và **Dừng chia sẻ** hủy mọi lần thử thuộc phiên cũ. [Luồng kết nối thiết bị đã lưu](../vietdesk/app.py)
3. **Tách trạng thái của từng kênh.** Hiển thị **Đã kết nối**, **Chập chờn**, **Đang nối lại** hoặc **Cần thao tác**. App Android có tín hiệu kiểm tra phiên ngay cả khi luồng hình đang kẹt. Nếu kênh chuột/phím lỗi, trả quyền điều khiển ngay và bỏ thao tác còn chờ. Khi nối lại, chuột ở laptop cho tới lần chuyển mép tiếp theo.
4. **Hỗ trợ USB và Wi‑Fi.** Cho chọn **Ưu tiên USB** khi đã xác minh cáp nối cùng điện thoại. Khi kênh đang dùng mất, thử tuyến còn lại nếu người dùng đã bật tùy chọn và thiết bị được xác minh. Giữ phiên ở trạng thái chờ nếu Gỡ lỗi không dây bị tắt hoặc Android cần cấp lại quyền USB.

**Nghiệm thu.** Để rảnh và dùng liên tục tối thiểu 30 phút qua từng đường, ghi nhận mọi lần ngắt. Thử lỗi ADB đơn lẻ, scrcpy thoát, rút/cắm cáp, đổi IP/cổng và ngủ/thức. Sau khi đường truyền trở lại, xác nhận nối lại đúng máy, lựa chọn tạm dừng vẫn có hiệu lực và thao tác cũ đã được bỏ. Lặp lại với hai điện thoại đã ghép để kiểm tra việc chọn đúng máy.

### Giai đoạn 13 — App Android và bảng hiệu năng Windows

1. **Mở và thu hồi phiên.** Tách dịch vụ của app đồng hành khỏi giao diện Phụ kiện Web. Tận dụng mô hình lắng nghe loopback và đường hầm ADB của thiết bị đã ghép. VietDesk hiện QR mời dùng một lần, hết hạn ngắn. App quét khi người dùng bấm ghép, nhận phiên chỉ đọc cho bảng theo dõi, và nhận quyền luồng hình sau khi người dùng bật chế độ màn hình mở rộng. Nút dừng trên Windows thu hồi phiên ngay. [Mô hình đường hầm hiện tại](../vietdesk/web_companion.py) · [Quy tắc dữ liệu VietDesk](../AGENTS.md)
2. **Đo số liệu trên Windows.** Lấy mẫu mỗi giây khi bảng đang mở, trên luồng nền. Hỗ trợ tải CPU, RAM đã dùng/tổng, tốc độ đọc/ghi ổ đĩa và tốc độ mạng trước. Mỗi mẫu có thời điểm đo và cờ khả dụng. Thêm số liệu GPU, VRAM và nhiệt độ sau khi xác minh nguồn trên phần cứng mục tiêu. Hiện **Thiết bị chưa hỗ trợ** khi thiếu cảm biến hoặc bộ đếm tương ứng. [Bộ đếm hiệu năng Windows](https://learn.microsoft.com/en-us/windows/desktop/perfctrs/about-performance-counters)
3. **Giao diện Android.** Xây app đồng hành bằng Kotlin, với bố cục ngang/dọc và ô số liệu có thể bật, tắt, đổi thứ tự. Lưu bố cục trên Android. Cho bật giữ sáng khi bảng hoặc Display 3 đang mở. Khi mất kết nối, đánh dấu mẫu cuối là dữ liệu cũ và hiển thị thời gian cập nhật. [Giữ màn hình sáng khi app đang mở](https://developer.android.com/develop/background-work/background-tasks/awake/screen-on)

**Nghiệm thu.** Ghép QR thành công qua cả USB và Wi‑Fi, kiểm tra mã đã dùng, mã hết hạn và thu hồi phiên đang mở. Đối chiếu đơn vị và xu hướng CPU/RAM/ổ đĩa/mạng với Task Manager khi máy rảnh và khi chạy tác vụ kiểm thử. Kiểm tra xoay màn hình, giữ sáng, khôi phục bố cục và mức CPU, RAM của VietDesk khi bảng mở.

### Giai đoạn 14 — Quota của các agent coding

VietDesk đọc quota trên Windows sau khi người dùng bật từng nguồn. Mỗi ô trên Android nhận tên nguồn, khung giới hạn hoặc nhóm model, mức còn lại, đơn vị, giờ làm mới và thời điểm lấy dữ liệu. Chỉ hiện tỷ lệ khi nguồn cung cấp tỷ lệ hoặc đủ số liệu để tính. Khi nguồn báo số dư theo lượt hoặc credit, dùng đơn vị của nguồn.

| Nguồn | Công việc tích hợp | Ca cần kiểm chứng |
| --- | --- | --- |
| **Claude Code** | Đọc `rate_limits` từ status line theo lựa chọn của người dùng. Quy đổi tỷ lệ đã dùng sang tỷ lệ còn lại, dùng `resets_at` cho từng khung. Giữ cấu hình status line đang dùng khi thêm bộ thu. [Tài liệu Claude Code](https://code.claude.com/docs/en/statusline) | Thử trước và sau phản hồi đầu tiên, gói có hỗ trợ, nguồn chỉ có một khung và trường hợp Claude Code đã đóng. |
| **Codex trong VS Code** | Dùng Codex App Server cục bộ qua `account/rateLimits/read`. Đọc các nhóm quota, độ dài khung và thời điểm reset do nguồn trả về. Xác nhận bằng luồng đăng nhập được hỗ trợ rằng tài khoản và workspace trùng với VS Code. [Tài liệu Codex App Server](https://learn.chatgpt.com/docs/app-server) | Đối chiếu cùng workspace, kiểm tra nhiều nhóm quota, đổi workspace và chế độ đăng nhập bằng API key. |
| **Antigravity** | Gọi `agy usage --json` với Antigravity CLI từ 1.5.22, dùng đúng tài khoản đang dùng trong Antigravity. Hiện các giới hạn theo nhóm model và khung mà CLI trả về. [Tài liệu Antigravity CLI](https://antigravity.google/docs/cli/commands/usage/) | Đối chiếu CLI với mục Model Quota, thử nhiều nhóm model, CLI cũ, phiên chưa đăng nhập và chế độ Gemini API key. |

**Cập nhật và cảnh báo.** Claude Code cập nhật theo status line. Với các nguồn đọc chủ động, dùng bộ nhớ đệm, nút **Làm mới** và nhịp định kỳ riêng với bảng hiệu năng. Giãn nhịp khi nguồn báo lỗi. Đánh dấu số liệu cũ khi nguồn ngừng cập nhật. Khi đến giờ reset, hiển thị **Chờ cập nhật** cho tới khi có số mới. Cho chọn ngưỡng cảnh báo và báo một lần mỗi khung. Thông tin xác thực ở lại trong công cụ trên laptop. VietDesk chỉ chuyển các trường quota đã chọn sang Android.

**Nghiệm thu.** So kết quả của ba nguồn với giao diện hoặc lệnh chính thức dùng cùng tài khoản và workspace. Dùng dữ liệu giả cho kiểm thử định dạng, sai số làm tròn, thiếu khung, reset, hết phiên, trạng thái lỗi và cảnh báo trùng. Xác minh payload gửi Android chỉ có trường quota đã định.

### Giai đoạn 15 — Display 3 thật trên Windows

1. **Bản thử driver.** Dùng mẫu IddCx của Microsoft làm cơ sở cho driver thử nghiệm Windows x64. Khi người dùng bấm **Bật màn hình mở rộng**, Windows nhận thêm một màn hình trong Display Settings. Thử đặt vị trí cạnh các màn hình vật lý, di chuột và kéo cửa sổ sang, sau đó gỡ riêng màn hình ảo. Kiểm tra cài và gỡ driver trong môi trường thử trước khi chuẩn bị gói ký để phân phối. [Tài liệu IddCx và mẫu driver](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/indirect-display-driver-model-overview)
2. **Truyền và hiển thị.** Mã hóa khung hình của màn hình ảo trên Windows, giải mã trong app Android. Thử H.264 ở 720p/30 FPS qua USB và Wi‑Fi, rồi đo độ trễ và tài nguyên trước khi thêm tùy chọn độ phân giải cao hơn. Giới hạn hàng đợi và bỏ khung đã cũ khi mạng bận để số liệu, tín hiệu giữ phiên và thao tác dừng vẫn phản hồi. Thêm thanh hiệu năng/quota tùy chọn vẽ trên Android.
3. **Mất hình và khôi phục.** Giữ màn hình ảo trong cửa sổ thử nối lại tối đa **15 giây** khi mất luồng bất ngờ. App báo **Đang nối lại**. Nếu cùng thiết bị quay lại trong thời gian này, khôi phục luồng trên cùng màn hình ảo để giữ vị trí cửa sổ. Khi hết hạn hoặc người dùng bấm **Ngắt**, báo màn hình rời hệ thống để Windows đưa cửa sổ về màn hình còn lại. Lưu cấu hình bố trí để người dùng có thể bật lại cùng cấu hình sau khi kết nối mới.
4. **Đóng gói và khôi phục lỗi.** Thử cài sạch, nâng cấp, tắt và gỡ driver. Kiểm tra dọn màn hình ảo khi VietDesk hoặc app Android thoát bất ngờ. VietDesk hiển thị nguyên nhân phù hợp khi driver thiếu, điện thoại chưa ghép hoặc luồng hình mất kết nối.

**Nghiệm thu.** Thử với laptop có hai màn hình đang hoạt động. Windows nhận điện thoại là màn hình mở rộng và kéo được cửa sổ thật sang. Chạy 30 phút qua USB và Wi‑Fi, ghi FPS thực, độ trễ, CPU/GPU và số lần mất hình. Kiểm chứng rớt ngắn, rớt quá 15 giây, ngắt chủ động, laptop ngủ/thức và thoát bất ngờ. Sau khi ngắt, các cửa sổ phải truy cập được từ màn hình còn lại.

### Giai đoạn 16 — Cải tiến VietDesk desktop

| Hạng mục | Công việc và tiêu chí nghiệm thu |
| --- | --- |
| **Gửi nhiều tệp sang Android** | Hỗ trợ chọn nhiều tệp và kéo nhóm từ Explorer vào kệ. Hiện điện thoại đích, tiến độ `đã gửi/tổng`, nút dừng và nút **Gửi lại tệp lỗi**. Khi một tệp lỗi, xử lý các tệp còn lại. Khi mất kết nối, dừng hàng đợi và yêu cầu xác nhận trước khi gửi tiếp sang đúng điện thoại. Giữ tên tệp trùng an toàn và danh sách chỉ trong phiên. Thử kéo nhiều tệp, lỗi giữa lô, trùng tên và đổi thiết bị. [Kệ trao đổi](../vietdesk/drop_shelf.py) · [Thao tác tệp Android](../vietdesk/actions.py) |
| **Ghim ứng dụng Android** | Cho ghim hoặc bỏ ghim từ danh sách mở riêng ứng dụng. Hiện mục ghim trong **Dùng nhanh**, lưu theo hồ sơ điện thoại và dùng lại luồng mở ứng dụng hiện có. Kiểm thử chuyển hồ sơ, khởi động lại và ứng dụng bị gỡ khỏi Android. [Giao diện bàn làm việc](../vietdesk/desk_ui.py) |
| **Xem trước ảnh trong kệ trao đổi** | Thêm ảnh xem trước theo yêu cầu trong cửa sổ **Chọn từ điện thoại**. Chỉ đọc mục đang được chọn, dùng kích thước phù hợp với cửa sổ xem và hủy yêu cầu khi đổi mục, đóng cửa sổ hoặc đổi máy. Giữ dữ liệu xem trước trong phiên. Thử ảnh lớn, ảnh hỏng, ảnh bị xóa và thay đổi lựa chọn liên tục. [Cửa sổ chọn tệp](../vietdesk/drop_shelf.py) |
