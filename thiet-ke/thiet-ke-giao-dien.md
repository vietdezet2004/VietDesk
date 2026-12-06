# Thiết kế Giao diện và Trải nghiệm Người dùng VietDesk

**Tài liệu đi kèm** · [Thiết kế giai đoạn Windows](thiet-ke-windows.md) · [Thiết kế hệ thống VietDesk](thiet-ke-he-thong.md) · [Kế hoạch triển khai](ke-hoach-trien-khai.md) · [Bản mẫu tương tác](vietdesk-prototype.html) · [Ảnh chụp Windows](anh/vietdesk-windows.png)

**Mục tiêu** · Định hình hệ thống giao diện riêng cho VietDesk trên Windows, Ubuntu và trình duyệt di động nội bộ: gọn nhẹ, hiện rõ 3 nấc trạng thái (**Đã ghép · Đã kết nối · Đang điều khiển**) kèm chỉ dẫn bước còn thiếu, đặt **Clipboard chung hai chiều** (có công tắc tạm dừng OTP/mật khẩu) làm tính năng trung tâm, nhớ màn hình/mép đặt máy cho từng điện thoại, hỗ trợ **Khóa chuột ở laptop** và **Thử cổng mép tại chỗ**.

---

## 1. Nguyên tắc thiết kế cốt lõi

1. **Ẩn phức tạp sau lần ghép đầu (Progressive Disclosure):** Các ô nhập `IP:cổng ghép`, `Mã sáu số`, `IP:cổng kết nối` và mã QR chỉ xuất hiện trong ngăn kéo **"+ Ghép máy mới"**. Khi đã ghép nối xong, giao diện chính ưu tiên hiển thị thẻ thiết bị 1 chạm và bản đồ bàn làm việc.
2. **Tàng hình khi làm việc, rõ ràng khi chuyển trạng thái:** Trong lúc làm việc, cửa sổ chính có thể thu gọn xuống khay hệ thống (System Tray). Đổi lại, mọi thời điểm bàn phím và chuột được chuyển sang Android đều phải có tín hiệu thị giác tức thì (vạch sáng mép màn hình và viên thuốc HUD xuyên chuột) để người dùng không bao giờ lầm tưởng máy tính bị đơ.
3. **Không cần thoát Android để dùng tiện ích:** Mọi thao tác thường xuyên (đẩy/lấy clipboard, gõ nhanh tiếng Việt có dấu, chụp màn hình điện thoại, quay lại trang trước trên Android) đều thực hiện được ngay bằng phím tắt hoặc nút phụ chuột trong lúc đang điều khiển điện thoại.
4. **Bật tới đâu chạy tới đó (Opt-in UI):** Các công cụ mở rộng như *Mở App riêng*, *Máy Scan bàn học*, *Khóa khi rời bàn* hay *Phụ kiện Web* nằm gọn trong bảng công cụ nhanh và chỉ khởi chạy dịch vụ khi người dùng kích hoạt.

---

## 2. Kiến trúc 5 bề mặt giao diện (UI Surfaces)

```mermaid
flowchart TD
    TRAY["Khay hệ thống (Menu nhanh · Pin/Dung lượng · Toast & Chép OTP)"] --> MAIN["1. Cửa sổ chính: Spatial Desk Studio + Media Bridge"]
    MAIN --> EDGE["2. Lớp phủ nền: Vạch cổng mép 3px & Viên thuốc HUD nổi"]
    EDGE --> SPOT["3. Ô Spotlight: Soạn nhanh Tiếng Việt (F8)"]
    EDGE --> DROP["4. Kệ nổi 2 chiều: Edge Drop Shelf (PC ↔ Điện thoại)"]
    MAIN --> WEB["5. Giao diện Điện thoại (Web Companion v2): Hồ sơ Macro · Cuộn 2 ngón · Gửi ảnh"]
```

### 2.1 Cửa sổ chính

Cửa sổ Windows có thanh điều hướng bên trái và vùng nội dung co giãn theo kích thước cửa sổ. Ở chiều rộng đủ lớn, bản đồ và các ô Dùng nhanh nằm một bên, thẻ điện thoại và clipboard nằm bên còn lại. Khi thu hẹp cửa sổ, các thẻ xếp dọc.

| Mục | Nội dung |
| --- | --- |
| **Bàn làm việc** | Bản đồ kéo thả điện thoại, lựa chọn bên trái hoặc bên phải, trạng thái chuột, nhóm Dùng nhanh và thẻ Sao chép và dán. Mục **Tùy chỉnh chuyển chuột** chứa vị trí vạch, giữ chuột ở laptop và thử cổng mép tại chỗ trên Windows. |
| **Thiết bị** | Tên điện thoại, trạng thái đã ghép / đã kết nối / đang điều khiển, bước tiếp theo, pin, dung lượng và nút chép OTP khi có mã. |
| **Công cụ** | Xem màn hình, gõ tiếng Việt, kệ trao đổi, Phụ kiện Web, chụp màn hình, tìm điện thoại, âm thanh, quay màn hình, camera và các tác vụ tệp hoặc ảnh. |
| **Cài đặt** | Màn hình cho cổng mép, thời gian giữ chuột, tùy chọn xem màn hình, thông báo và trình chiếu. |

**Ghép máy mới** mở ngăn kéo có ba tab.

- **Quét QR** có hướng dẫn mở trình quét trong trang Gỡ lỗi không dây của Android. Sau khi xác minh đúng định danh của máy đã quét, VietDesk tự mở phiên điều khiển và báo kết quả trong cùng khung. Phiên tìm QR có thời hạn 100 giây.
- **Nhập mã 6 số** dùng địa chỉ ghép và mã do Android hiển thị.
- **Đã ghép / USB** dùng địa chỉ kết nối, tìm điện thoại đã kết nối hoặc chuyển thiết bị đang cắm USB sang Wi‑Fi sau khi bấm nút.

Bảng màu ở mục 4 và ảnh chụp thể hiện giao diện desktop đang chạy. Đồng hồ đếm ngược trực quan cho QR, phát hiện cáp trước khi bấm và vạch đánh dấu góc an toàn vẫn là chi tiết thiết kế cần xác minh hoặc bổ sung. [Mã cửa sổ desktop](../vietdesk/desk_ui.py) · [Ảnh chụp Windows](anh/vietdesk-windows.png)

---

### 2.2 Lớp phủ màn hình — Vạch sáng 3px & Viên thuốc HUD xuyên chuột

HUD hiện có trên Windows dùng vạch mép và cửa sổ thông báo xuyên chuột. Các hiệu ứng chuyển động, nhấp nháy theo cuộc gọi và phương án lớp phủ X11 dưới đây thuộc đặc tả thiết kế. [Mã HUD Windows](../vietdesk/hud.py)

1. **Vạch cổng mép (Ambient Edge Strip — dày `3 px`):**
   - Nằm sát mép màn hình đúng tại đoạn cổng đã cấu hình (ví dụ từ 30% đến 85% chiều cao màn hình).
   - **Màu sắc trạng thái:**
     - *Xanh lá:* Phiên sẵn sàng, chuột đang ở laptop.
     - *Xanh lá sáng:* Chuột và bàn phím đang điều khiển Android.
     - *Đỏ nhấp nháy (đề xuất):* Điện thoại có cuộc gọi đến, có thể kèm giảm âm lượng trên laptop.
     - *Đỏ chớp 2 nhịp rồi tắt:* Mất kết nối Wi‑Fi, quyền điều khiển đã trả về laptop.

2. **Viên thuốc HUD nổi (`Floating Pill` — `380 × 46 px`, cách đáy màn hình `72 px`):**
   - Tự trượt nhẹ lên khi chuyển vùng điều khiển hoặc thực hiện lệnh tắt, hiển thị trong `1.5 giây` rồi mờ dần (hoặc thu thành chấm nhỏ góc màn hình nếu người dùng chọn giữ cố định):
     - Khi sang Android: `📱 Đang điều khiển Redmi K70 Pro · F12 hoặc Lắc chuột để về`
     - Khi về Laptop: `💻 Chuột và bàn phím đã về Laptop`
     - Khi chụp màn hình ĐT: `📸 Đã chép ảnh màn hình Redmi vào Clipboard — Ctrl+V để dán`
     - Khi có cuộc gọi: `📞 Điện thoại đang đổ chuông · Đã giảm nhỏ âm lượng Laptop`

---

### 2.3 Ô Spotlight "Soạn nhanh Tiếng Việt" (`F8` Quick Viet Compose)

F8 mở hộp thoại soạn tiếng Việt trên laptop. Hình dưới minh họa phương án Spotlight dạng thanh gọn trong đặc tả. [Mã hộp thoại F8](../vietdesk/app.py)

```text
       +------------------------------------------------------------+
       | [VN → K70]  Chiều nay 5h họp nhóm đồ án nhé!   [Gửi & Dán ↵]|
       +------------------------------------------------------------+
         Gõ bằng Unikey/EVKey trên Laptop · Enter để dán · Esc để hủy
```

- **Hành vi:** Khi đang điều khiển Android và con trỏ văn bản đang đặt trong Zalo, Messenger hoặc trình duyệt trên điện thoại, bấm `F8` sẽ tạm trả quyền bàn phím cho ô nhập nổi giữa màn hình laptop. Người dùng gõ tiếng Việt có dấu bình thường bằng bộ gõ máy tính, bấm `Enter` → VietDesk đẩy chuỗi UTF‑8 sang clipboard phiên `scrcpy`, phát tổ hợp dán vào ô nhập trên Android, đóng thanh Spotlight và trả lại quyền điều khiển cho Android trong một luồng liền mạch.

---

### 2.4 Kệ thả mép màn hình hai chiều — "Edge Drop Shelf 2.0"

Cửa sổ kệ nổi sát vùng cổng mép hỗ trợ **cả hai chiều trao đổi PC ↔ Điện thoại**:

1. **Chiều PC → Điện thoại (`Gửi sang điện thoại`):**
   - **Ô dán Link & vùng kéo thả tệp:** Nhận URL `https://...` mở thẳng ứng dụng gốc trên Android; nhận tệp tài liệu/video đẩy vào `/sdcard/Download/VietDesk/`; nhận `.apk` hỏi xác nhận trước khi cài.
   - **🖼️ Đẩy ảnh Clipboard PC (`Ctrl+Alt+P`):** Gửi ngay ảnh vừa chụp/sao chép trên máy tính vào `/sdcard/Pictures/VietDesk/` để mở Zalo/Messenger trên điện thoại chọn gửi tức thì.
   - **💳 Khoanh vùng VietQR (`Ctrl+Alt+Q`):** Kéo khung chọn mã QR trên màn hình máy tính để gửi sang thư viện ảnh điện thoại.
2. **Chiều Điện thoại → PC (`Lấy nhanh về máy tính`):**
   - **📥 Lấy ảnh mới nhất (`Ctrl+Alt+D`):** Kéo bức ảnh vừa chụp hoặc ảnh chụp màn hình mới nhất trên điện thoại về `Downloads/VietDesk/` và đặt đồng thời vào **Clipboard ảnh Windows** (`Ctrl+V` dán ngay).
   - **📄 Lấy tệp Download mới nhất:** Kéo tệp vừa tải về trên điện thoại sang máy tính và mở sẵn vị trí tệp trong Explorer/Files.

---

### 2.5 Giao diện Web Nội Bộ trên Điện thoại — "VietDesk Web Companion v2"

Khi bấm **Mở Phụ kiện Web**, VietDesk mở máy chủ loopback (`127.0.0.1`) nối qua đường hầm `adb reverse` của đúng điện thoại đang ghép kèm mã khóa một lần (`#<one-time-token>`). Giao diện cảm ứng trên trình duyệt điện thoại gồm 4 khu vực tối ưu:

| Khu vực trên điện thoại | Bố cục giao diện cảm ứng | Tác dụng tương tác lên Laptop |
| --- | --- | --- |
| **🎛️ Touch Deck theo Hồ sơ** | Bộ chọn hồ sơ (*Chung*, *PowerPoint/PDF*, *VS Code*) + lưới nút bấm lớn có phản hồi xúc giác. | Chỉnh Loa/Mic/Nhạc, `Copy/Paste/Undo`, `Alt+Tab`, chụp vùng màn hình PC, chạy nhanh phím tắt theo từng ứng dụng hoặc khóa máy tính. |
| **📽️ Slide, Laser & Auto DND** | Nút **Tiến / Lùi Slide** kích thước lớn, đồng hồ đếm giờ bảo vệ đồ án và chế độ **Bút Laser**. | Điều khiển bài thuyết trình, vẽ chấm đỏ Laser nổi xuyên chuột trên màn hình chiếu của laptop; tùy chọn tự bật *Không làm phiền* trên điện thoại trong suốt phiên chiếu. |
| **🖱️ Bàn rê Đa điểm (2-Finger)** | Vùng bàn rê cảm ứng rộng hỗ trợ 1 ngón, 2 ngón và 3 ngón. | 1 ngón di chuột & nhấp trái; chạm 2 ngón nhấp phải; kéo 2 ngón cuộn trang mượt (`wheel`); vuốt 3 ngón chuyển Desktop ảo trái/phải. |
| **📷 Chụp ảnh & Gửi Văn bản** | Nút **Chụp / Chọn ảnh gửi lên PC** (`<input capture="environment">`) và ô nhập văn bản/mã quét. | Chụp tài liệu giấy/bảng trắng bằng camera gốc của điện thoại và đẩy thẳng ảnh vào `Pictures/VietDesk/` + **Clipboard ảnh Windows** mà không cần HTTPS phức tạp. |

---

## 3. Bảng quy ước phím tắt và nút chuột mặc định

| Thao tác | Tổ hợp mặc định | Ghi chú thiết kế |
| --- | --- | --- |
| Quay quyền điều khiển về Laptop | `F12` hoặc **Lắc chuột trái-phải** | Luôn ưu tiên xử lý ở tầng thấp nhất để không bao giờ kẹt đầu vào. |
| Đẩy Clipboard Laptop → Android | `Ctrl + Alt + V` | Hoạt động cả khi đang ở Laptop lẫn khi đang điều khiển Android. |
| Lấy Clipboard Android → Laptop | `Ctrl + Alt + C` | Có thời hạn chờ 4 giây, báo kết quả qua viên thuốc HUD. |
| Mở ô Soạn nhanh Tiếng Việt | `F8` | Nhấn `Enter` gửi & dán, `Shift+Enter` xuống dòng, `Esc` đóng. |
| Chụp màn hình Điện thoại → Clipboard PC | `Ctrl + Alt + S` | Truyền thẳng PNG qua RAM, dán được ngay bằng `Ctrl + V` trên PC. |
| Đẩy ảnh trong Clipboard PC → Điện thoại | `Ctrl + Alt + P` | Đọc ảnh từ Clipboard máy tính, lưu vào `Pictures/VietDesk` trên ĐT và quét MediaStore. |
| Lấy ảnh mới nhất từ Điện thoại → Clipboard PC | `Ctrl + Alt + D` | Kéo ảnh vừa chụp/chụp màn hình trên ĐT về PC và nạp sẵn vào Clipboard ảnh. |
| Bắt đầu / Dừng quay màn hình Điện thoại | `Ctrl + Alt + R` | Ghi hình ngầm qua `scrcpy --no-window --record`, lưu an toàn vào `Videos/VietDesk`. |
| Khoanh vùng mã VietQR gửi sang ĐT | `Ctrl + Alt + Q` | Cắt vùng màn hình máy tính chứa QR và mở nhanh trên điện thoại. |
| Nút hông chuột dưới (`Mouse 4`) | Android `Back` | Chỉ kích hoạt khi con trỏ đang ở chế độ điều khiển Android. |
| Nút hông chuột trên (`Mouse 5`) | Android `Recents` (Đa nhiệm) | Chỉ kích hoạt khi con trỏ đang ở chế độ điều khiển Android. |
| Nhấp nút cuộn giữa (`Middle Click`) | Android `Home` (Tùy chọn bật/tắt) | Có thể đổi về nhấp giữa tiêu chuẩn nếu người dùng dùng trình duyệt PC trên ĐT. |

---

## 4. Bảng màu và triển khai giao diện

| Vai trò | Màu đang dùng | Vị trí |
| --- | --- | --- |
| Nền tối | `#101211` | Cửa sổ và bản đồ bàn làm việc. |
| Bề mặt thẻ | `#181B19` | Thẻ điện thoại, clipboard và khu công cụ. |
| Xanh lá | `#6DE69B` | Nút chính, vạch mép và trạng thái hoạt động. |
| Trắng | `#F5F7F5` | Chữ chính. |
| Đỏ | `#FF858C` | Cảnh báo, lỗi và nút ngắt kết nối. |

Ứng dụng desktop dùng Python/Tk. Các thẻ và nút chính có góc bo, bản đồ được vẽ trên Canvas và khay Windows dùng triển khai riêng của VietDesk. Phụ kiện Web chạy trong trình duyệt điện thoại. [Bảng màu Tk](../vietdesk/theme.py) · [Cửa sổ desktop](../vietdesk/desk_ui.py) · [Phụ kiện Web](../vietdesk/web_companion.py)
