# Thiết kế Giao diện và Trải nghiệm Người dùng VietDesk

**Tài liệu đi kèm** · [Thiết kế giai đoạn Windows](thiet-ke-windows.md) · [Thiết kế hệ thống VietDesk](thiet-ke-he-thong.md) · [Bản mẫu giao diện tương tác (HTML)](giao-dien-mau.html)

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
    TRAY["Khay hệ thống (System Tray Icon & Menu nhanh)"] --> MAIN["1. Cửa sổ chính: Spatial Desk Studio"]
    MAIN --> EDGE["2. Lớp phủ nền: Vạch cổng mép 3px & Viên thuốc HUD nổi"]
    EDGE --> SPOT["3. Ô Spotlight: Soạn nhanh Tiếng Việt (F8)"]
    EDGE --> DROP["4. Kệ nổi ở mép: Edge Drop Shelf (Thả Tệp / Link / VietQR)"]
    MAIN --> WEB["5. Giao diện Điện thoại (Web nội bộ): TouchDeck · Slide Laser · Quét mã"]
```

### 2.1 Cửa sổ chính — "Spatial Desk Studio" (`560 × 640 px`)

Cửa sổ chính chia làm 4 khu vực dọc rõ ràng, không cuộn chồng chéo:

```text
+-------------------------------------------------------------------+
| ● VietDesk            [Sẵn sàng ở Laptop]     [🌙] [+ Ghép máy mới]|
+-------------------------------------------------------------------+
| 📱 Redmi K70 Pro của tôi                    🔋 84% · Wi-Fi LAN    |
|    mDNS TLS đã xác thực · Tự nhận cổng mới                        |
|    [🔔 Đổ chuông]  [🔒 Khóa PC khi rời bàn: Bật]  [Ngắt kết nối]   |
+-------------------------------------------------------------------+
| BẢN ĐỒ BÀN LÀM VIỆC & CỔNG MÉP             [Đặt Trái] [Đặt Phải*] |
|  +-------------------------------------+                          |
|  | 💻 Màn hình Laptop       [✕ An toàn]|   +---------+            |
|  |                                     |===| Redmi   | Cổng mép   |
|  |    (Kéo ĐT lên/xuống dọc theo mép)  |===| K70 Pro | 30% - 85%  |
|  |                         [Góc an toàn]|   +---------+            |
|  +-------------------------------------+                          |
|  Vị trí dọc cổng mép: [====●=====] 30%–85%   Lực cản: [==●===] 80px|
+-------------------------------------------------------------------+
| CÔNG CỤ TƯƠNG TÁC NHANH                                           |
|  [📋 Gửi Clipboard (Ctrl+Alt+V)]   [📥 Lấy Clipboard (Ctrl+Alt+C)] |
|  [📸 Chụp màn ĐT → PC (Ctrl+Alt+S)][🪟 Mở App Android riêng...]    |
|  [📄 Máy Scan bàn học (Camera)]    [💳 Khoanh vùng mã VietQR]      |
|  [🎛️ Mở Phụ kiện Web (TouchDeck / Bút Laser thuyết trình)]        |
+-------------------------------------------------------------------+
| Chuột hông: M4=Back · M5=Đa nhiệm · F8=Gõ nhanh VN · F12/Lắc=Về PC |
+-------------------------------------------------------------------+
```

- **Ngăn kéo "+ Ghép máy mới" (Collapsible Drawer / Modal):**
  - Tab **Quét mã QR** (mặc định): Hiển thị mã QR độ tương phản cao kèm đếm ngược 100 giây và hướng dẫn 2 bước ngắn gọn (*Tùy chọn nhà phát triển → Gỡ lỗi không dây → Ghép bằng QR*).
  - Tab **Nhập mã 6 số**: Dành cho mạng chặn mDNS, gồm ô `IP:cổng ghép`, `Mã 6 số` và `IP:cổng kết nối` tùy chọn.
- **Bản đồ Cổng mép (Active Edge Portal Canvas):**
  - Cho phép người dùng kéo khối hình chữ nhật đại diện điện thoại trượt dọc theo mép trái hoặc phải của màn hình máy tính.
  - Phần giao nhau được tô sáng thành **Vạch cổng mép**; hai đầu góc trên và góc dưới màn hình được đánh dấu **Vùng chặn an toàn** để thao tác bấm nút đóng cửa sổ `[✕]` hoặc mở menu góc màn hình không bao giờ làm trượt con trỏ sang điện thoại ngoài ý muốn.

---

### 2.2 Lớp phủ màn hình — Vạch sáng 3px & Viên thuốc HUD xuyên chuột

Khi người dùng thu nhỏ cửa sổ chính xuống khay hệ thống, VietDesk chỉ duy trì hai phần tử siêu nhẹ, không nhận sự kiện nhấp chuột (`WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_TOPMOST` trên Windows; `overrideredirect` + shape mask trên X11):

1. **Vạch cổng mép (Ambient Edge Strip — dày `3 px`):**
   - Nằm sát mép màn hình đúng tại đoạn cổng đã cấu hình (ví dụ từ 30% đến 85% chiều cao màn hình).
   - **Màu sắc trạng thái:**
     - *Xanh ngọc mờ (35% opacity):* Phiên sẵn sàng, chuột đang ở laptop.
     - *Xanh lam / Hổ phách sáng (90% opacity):* Chuột và bàn phím đang điều khiển Android.
     - *Tím nhấp nháy:* Điện thoại đang có cuộc gọi đến (kèm tự động hạ nhỏ nhạc trên laptop).
     - *Đỏ chớp 2 nhịp rồi tắt:* Mất kết nối Wi‑Fi, quyền điều khiển đã trả về laptop.

2. **Viên thuốc HUD nổi (`Floating Pill` — `380 × 46 px`, cách đáy màn hình `72 px`):**
   - Tự trượt nhẹ lên khi chuyển vùng điều khiển hoặc thực hiện lệnh tắt, hiển thị trong `1.5 giây` rồi mờ dần (hoặc thu thành chấm nhỏ góc màn hình nếu người dùng chọn giữ cố định):
     - Khi sang Android: `📱 Đang điều khiển Redmi K70 Pro · F12 hoặc Lắc chuột để về`
     - Khi về Laptop: `💻 Chuột và bàn phím đã về Laptop`
     - Khi chụp màn hình ĐT: `📸 Đã chép ảnh màn hình Redmi vào Clipboard — Ctrl+V để dán`
     - Khi có cuộc gọi: `📞 Điện thoại đang đổ chuông · Đã giảm nhỏ âm lượng Laptop`

---

### 2.3 Ô Spotlight "Soạn nhanh Tiếng Việt" (`F8` Quick Viet Compose)

Giải quyết dứt điểm xung đột bộ gõ tiếng Việt trên bàn phím cứng UHID của Android:

```text
       +------------------------------------------------------------+
       | [VN → K70]  Chiều nay 5h họp nhóm đồ án nhé!   [Gửi & Dán ↵]|
       +------------------------------------------------------------+
         Gõ bằng Unikey/EVKey trên Laptop · Enter để dán · Esc để hủy
```

- **Hành vi:** Khi đang điều khiển Android và con trỏ văn bản đang đặt trong Zalo, Messenger hoặc trình duyệt trên điện thoại, bấm `F8` sẽ tạm trả quyền bàn phím cho ô nhập nổi giữa màn hình laptop. Người dùng gõ tiếng Việt có dấu bình thường bằng bộ gõ máy tính, bấm `Enter` → VietDesk đẩy chuỗi UTF‑8 sang clipboard phiên `scrcpy`, phát tổ hợp dán vào ô nhập trên Android, đóng thanh Spotlight và trả lại quyền điều khiển cho Android trong một luồng liền mạch.

---

### 2.4 Kệ thả mép màn hình — "Edge Drop Shelf"

Khi người dùng giữ chuột kéo một tệp hoặc đường link web trên laptop tiến sát vào vùng cổng mép (hoặc lắc nhẹ con trỏ khi đang kéo tệp), một kệ nổi `220 × 180 px` trượt ra từ mép màn hình với hai ô đích trực quan:

1. **🚀 Mở ngay trên Điện thoại:**
   - Nhận link `https://...` → mở thẳng ứng dụng gốc trên Android (Shopee, Bản đồ, YouTube).
   - Nhận ảnh chụp mã **VietQR** → chuyển sang bộ nhớ tạm và gọi mở ứng dụng Ngân hàng.
   - Nhận tệp `.apk` → hỏi xác nhận và cài đặt lên máy.
2. **📂 Lưu vào Thư viện / Download:**
   - Đẩy tệp ảnh, video, PDF vào `/sdcard/Download/VietDesk/` và cập nhật ngay trong Bộ sưu tập của điện thoại.

---

### 2.5 Giao diện Web Nội Bộ trên Điện thoại — "VietDesk Web Companion"

Khi bấm **Mở Phụ kiện Web** trên cửa sổ chính, VietDesk hiện mã QR chứa địa chỉ LAN kèm khóa phiên một lần (`http://<ip-lan>:<port>/#<one-time-token>`). Mở bằng trình duyệt sẵn có trên điện thoại sẽ hiển thị giao diện Web tối ưu màn hình dọc/ngang với 3 chế độ:

| Tab trên điện thoại | Bố cục giao diện cảm ứng | Tác dụng tương tác lên Laptop |
| --- | --- | --- |
| **🎛️ Touch Deck** | Lưới 2×4 hoặc 3×4 nút vuông bo góc lớn, có biểu tượng trực quan và phản hồi rung nhẹ (`navigator.vibrate`). | Tắt/Bật Mic họp, Khóa màn hình PC, Chuyển bài/Tạm dừng nhạc, Chụp vùng màn hình, Đổi Desktop ảo, Mở Terminal. |
| **📽️ Slide & Laser** | Hai nút **Slide Tiếp (60% diện tích)** và **Slide Trước**, đồng hồ đếm thời gian thuyết trình trên đỉnh, nút tròn **Giữ chiếu Laser** ở giữa. | Chuyển slide PowerPoint/PDF khi bảo vệ đồ án; khi giữ nút Laser và nghiêng điện thoại, vẽ chấm đỏ Laser di chuyển mượt trên màn hình máy chiếu của laptop. |
| **🔍 Quét mã & Bàn rê** | Khung ngắm camera quét mã vạch/QR ở nửa trên + vùng bàn rê đa điểm (Touchpad) và thanh trượt âm lượng ở nửa dưới. | Quét mã vận đơn / mã vạch / QR đưa thẳng chuỗi ký tự vào ô Excel hoặc biểu mẫu đang mở trên laptop; điều khiển laptop từ xa trên giường. |

---

## 3. Bảng quy ước phím tắt và nút chuột mặc định

| Thao tác | Tổ hợp mặc định | Ghi chú thiết kế |
| --- | --- | --- |
| Quay quyền điều khiển về Laptop | `F12` hoặc **Lắc chuột trái-phải** | Luôn ưu tiên xử lý ở tầng thấp nhất để không bao giờ kẹt đầu vào. |
| Đẩy Clipboard Laptop → Android | `Ctrl + Alt + V` | Hoạt động cả khi đang ở Laptop lẫn khi đang điều khiển Android. |
| Lấy Clipboard Android → Laptop | `Ctrl + Alt + C` | Có thời hạn chờ 4 giây, báo kết quả qua viên thuốc HUD. |
| Mở ô Soạn nhanh Tiếng Việt | `F8` | Nhấn `Enter` gửi & dán, `Shift+Enter` xuống dòng, `Esc` đóng. |
| Chụp màn hình Điện thoại → Clipboard PC | `Ctrl + Alt + S` | Truyền thẳng PNG qua RAM, dán được ngay bằng `Ctrl + V` trên PC. |
| Khoanh vùng mã VietQR gửi sang ĐT | `Ctrl + Alt + Q` | Cắt vùng màn hình máy tính chứa QR và mở nhanh trên điện thoại. |
| Nút hông chuột dưới (`Mouse 4`) | Android `Back` | Chỉ kích hoạt khi con trỏ đang ở chế độ điều khiển Android. |
| Nút hông chuột trên (`Mouse 5`) | Android `Recents` (Đa nhiệm) | Chỉ kích hoạt khi con trỏ đang ở chế độ điều khiển Android. |
| Nhấp nút cuộn giữa (`Middle Click`) | Android `Home` (Tùy chọn bật/tắt) | Có thể đổi về nhấp giữa tiêu chuẩn nếu người dùng dùng trình duyệt PC trên ĐT. |

---

## 4. Bảng màu (Design Tokens) và Định hướng Công nghệ UI

### 4.1 Bảng màu ngữ nghĩa (Hỗ trợ Chế độ Sáng & Tối)

| Vai trò | Chế độ Tối (Mặc định) | Chế độ Sáng | Ý nghĩa sử dụng |
| --- | --- | --- | --- |
| Nền cửa sổ (`--bg-app`) | `#0F172A` | `#F8FAFC` | Nền tổng thể dịu mắt khi mở ban đêm. |
| Bề mặt thẻ (`--bg-card`) | `#1E293B` | `#FFFFFF` | Khối thiết bị, bản đồ bàn làm việc, ô công cụ. |
| Điểm nhấn chính (`--accent`) | `#38BDF8` / `#0284C7` | `#0284C7` | Vạch cổng mép đang hoạt động, nút hành động chính. |
| Trạng thái Sẵn sàng (`--ok`) | `#22C55E` | `#16A34A` | Chấm kết nối mDNS TLS hợp lệ, thông báo thành công. |
| Trạng thái Cảnh báo (`--warn`) | `#F59E0B` | `#D97706` | Đang chờ quét QR, cuộc gọi đến tự giảm âm lượng. |
| Trạng thái Lỗi (`--danger`) | `#EF4444` | `#DC2626` | Đứt kết nối Wi‑Fi, từ chối quyền cổng đầu vào. |

### 4.2 Lộ trình công nghệ giao diện cho codebase Python của VietDesk

Để giữ ưu thế **nhẹ, khởi động tức thì, dễ đóng gói cho cả Windows và Ubuntu** so với các ứng dụng Electron nặng hàng trăm MB:

1. **Giai đoạn v1.1 (Nâng cấp trực tiếp trên nền Tk hiện có):**
   - Áp dụng bộ giao diện hiện đại `sv-ttk` (Sun Valley Fluent Dark/Light) kết hợp `tkinter.Canvas` tự vẽ cho **Bản đồ Cổng mép**, cửa sổ `tk.Toplevel(overrideredirect=True)` cho **Viên thuốc HUD / Vạch sáng mép / Ô Spotlight F8**, và `pystray` cho biểu tượng khay hệ thống. Dung lượng tăng thêm dưới `2 MB`, giữ nguyên 100% các mô-đun `adb.py`, `session.py`, `protocol.py`, `win_input.py`, `x11_input.py`.
2. **Giai đoạn v1.5 – v2.0 (Khi tích hợp Máy Scan Camera & Phụ kiện Web):**
   - Tách hoàn toàn tầng điều phối (`VietDeskController`) khỏi tầng hiển thị để có thể dùng **`pywebview`** (tận dụng WebView2 có sẵn trên Windows 10/11 và WebKitGTK trên Ubuntu, gói cài đặt vẫn dưới `10 MB`) hiển thị trực tiếp giao diện chuẩn như tệp mẫu [giao-dien-mau.html](giao-dien-mau.html), đồng thời tái sử dụng chung thành phần UI với máy chủ **VietDesk Web Companion**.
