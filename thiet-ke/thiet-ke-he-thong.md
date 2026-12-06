# Thiết kế VietDesk

**Phạm vi** · Windows hoặc Ubuntu điều khiển một điện thoại Android qua mạng nội bộ.

**Phạm vi tài liệu** · Kiến trúc Python/Tk và `scrcpy 5.0.1`, phần nền điều khiển và đặc tả các tính năng mở rộng. Xem README để biết thao tác hiện có và lộ trình để tra tiêu chí nghiệm thu. Xem kèm [Thiết kế giao diện VietDesk](thiet-ke-giao-dien.md), [Kế hoạch triển khai](ke-hoach-trien-khai.md) và [Bản mẫu giao diện tương tác](vietdesk-prototype.html).

## 1. Trải nghiệm cần đạt

Bạn đặt Redmi K70 Pro cạnh laptop, chọn vị trí điện thoại ở bên trái hoặc bên phải trong VietDesk, rồi ghép nối qua Wi‑Fi. Đẩy con trỏ qua mép ngoài đã chọn để điều khiển điện thoại bằng chuột và bàn phím laptop. Bạn vẫn có thể chạm màn hình điện thoại và sử dụng các app Android bình thường. Phím quay về chuyển quyền điều khiển về laptop ngay cả khi app Android đang chiếm toàn màn hình.

Ví dụ, bạn mở Zalo trên điện thoại, dùng chuột laptop chọn cuộc trò chuyện và gõ bằng bàn phím laptop. Bạn có thể sao chép một đoạn tiếng Việt trên laptop, bấm **Gửi clipboard sang Android** rồi dán vào Zalo. Chiều ngược lại, bạn sao chép trên điện thoại và bấm **Lấy clipboard từ Android** trên VietDesk.

Trong bản đầu, cụm “màn hình thứ ba” chỉ vị trí vật lý của điện thoại cạnh các màn hình máy tính. Chế độ kéo cửa sổ Windows hoặc Ubuntu sang điện thoại là tính năng mở rộng desktop, nằm ngoài phạm vi bản này.

| Hạng mục | Phạm vi bản đầu |
| --- | --- |
| Thiết bị | Một laptop đang chạy Windows hoặc Ubuntu, ghép với một điện thoại Android 11 trở lên. Redmi K70 Pro là thiết bị nghiệm thu đầu tiên. |
| Kết nối | Wi‑Fi nội bộ và Gỡ lỗi không dây của Android. Người dùng quét QR do VietDesk hiện trên laptop hoặc nhập mã sáu số từ điện thoại. |
| Bố trí | Chọn màn hình máy tính và mép trái hoặc phải nơi đặt điện thoại. Có nút chuyển thủ công để thử kết nối và phím quay về laptop. |
| Thao tác | Di chuyển con trỏ, nhấp, cuộn, kéo, gõ và dùng tổ hợp phím trên Android trong phiên điều khiển. |
| Clipboard | Văn bản UTF‑8 hai chiều theo yêu cầu, giữ nguyên dấu tiếng Việt và xuống dòng. Mặc định không có đồng bộ tự động. |
| Ngoài phạm vi bản 1 | Truyền hình, âm thanh, tệp, thông báo, đọc tin nhắn, điều khiển qua Internet và mở rộng desktop (các mô-đun tương tác nội bộ mở rộng được đặc tả riêng tại Mục 6 cho lộ trình v1.1 – v2.0). |

## 2. Đối chiếu TwinDesk

Tài liệu tham chiếu bản clone TwinDesk tại commit `366c5ae12c1f9bdb97a5222501fb120a95c4c86d`. VietDesk nằm trong repo riêng. Mã TwinDesk được dùng để đọc và đối chiếu hành vi. Nếu sau này cần đưa mã TwinDesk vào VietDesk, quyết định đó phải tính đến giấy phép GPL-3.0 và thông báo bản quyền đi kèm. [Giấy phép TwinDesk](https://github.com/InukaAsith/TwinDesk/blob/366c5ae12c1f9bdb97a5222501fb120a95c4c86d/LICENSE)

| Phần trong TwinDesk | Điều áp dụng vào thiết kế VietDesk |
| --- | --- |
| `windows/phone-bridge.js` và `linux/phone-bridge.js` dùng phiên scrcpy chỉ điều khiển. Khi chuột rời điện thoại, chúng nhả nút chuột đang giữ và gửi sự kiện rời vùng trỏ. | Tách trạng thái điều khiển khỏi việc kết nối. Khi thoát phiên, thu hồi quyền nhận chuột và bàn phím ở laptop, giải phóng thao tác còn giữ ở Android khi kết nối còn dùng được. [Windows](https://github.com/InukaAsith/TwinDesk/blob/366c5ae12c1f9bdb97a5222501fb120a95c4c86d/windows/phone-bridge.js#L530) · [Ubuntu/Linux](https://github.com/InukaAsith/TwinDesk/blob/366c5ae12c1f9bdb97a5222501fb120a95c4c86d/linux/phone-bridge.js#L795) |
| `windows/scrcpy.js` và `linux/scrcpy.js` tách thao tác đọc và đặt clipboard. TwinDesk có cài đặt đồng bộ theo từng chiều. | VietDesk cung cấp hai thao tác thủ công, dùng một lần cho mỗi lần bấm. Clipboard có vòng đời riêng với việc chuyển con trỏ. [Thao tác clipboard](https://github.com/InukaAsith/TwinDesk/blob/366c5ae12c1f9bdb97a5222501fb120a95c4c86d/windows/scrcpy.js#L441) · [Cài đặt chia sẻ](https://github.com/InukaAsith/TwinDesk/blob/366c5ae12c1f9bdb97a5222501fb120a95c4c86d/docs/guide/privacy-and-security.md) |
| TwinDesk có đường điều khiển ADB và chế độ giới hạn qua Accessibility. Trên Linux, mã xử lý X11 và Wayland đi theo các đường khác nhau. | Bản đầu dùng Android Gỡ lỗi không dây để giảm số phần phải cài trên điện thoại. Mô-đun nhận thao tác của máy tính có phần triển khai riêng cho Windows, X11 và Wayland. [Chế độ Android](https://github.com/InukaAsith/TwinDesk/blob/366c5ae12c1f9bdb97a5222501fb120a95c4c86d/README.md#wireless-debugging) · [Cách TwinDesk hỗ trợ Linux](https://github.com/InukaAsith/TwinDesk/blob/366c5ae12c1f9bdb97a5222501fb120a95c4c86d/README.md#-linux) |

## 3. Kiến trúc đề xuất

```mermaid
flowchart LR
    I["Chuột và bàn phím laptop"] --> H["Nhận thao tác theo hệ điều hành"]
    U["Bố trí mép, Ghép nối, Ngắt kết nối"] --> S["Điều phối phiên VietDesk"]
    H --> S
    C["Clipboard laptop · gửi hoặc lấy theo yêu cầu"] <--> S
    S --> A["Bộ kết nối ADB và scrcpy"]
    A <-->|"Điều khiển qua Wi-Fi nội bộ"| P["Android · app, con trỏ và clipboard của điện thoại"]
```

| Thành phần | Trách nhiệm |
| --- | --- |
| Giao diện laptop | Chọn thiết bị và mép màn hình, hiển thị trạng thái, ghép nối, bật hoặc ngắt điều khiển, gửi hoặc lấy clipboard. |
| Điều phối phiên | Quản lý thiết bị đã chọn, quyết định khi nào chuyển quyền điều khiển, xử lý phím quay về và dọn dẹp khi ngắt. |
| Nhận thao tác trên máy tính | Phát hiện mép và lấy sự kiện chuột, bàn phím theo hệ điều hành. Chuẩn hóa thành thao tác tương đối, nhấp, cuộn và nhấn hoặc nhả phím. |
| Kết nối Android | Gọi ADB để ghép và kết nối với thiết bị đã chọn. Chạy scrcpy ở chế độ chỉ điều khiển. Xử lý gửi thao tác và đọc hoặc đặt clipboard, cùng với thời hạn và báo lỗi của phiên. |
| Clipboard laptop | Đọc hoặc ghi clipboard hệ điều hành khi người dùng bấm nút hoặc phím tắt. Trả trạng thái thành công hoặc lỗi mà không đưa nội dung vào nhật ký. |

### 3.1 Windows, Ubuntu và bố trí mép

| Môi trường | Hướng triển khai |
| --- | --- |
| Windows | Dùng API Win32 để xác định hình học màn hình và đọc chuyển động, nút chuột và phím. Sự kiện cần chuyển sang Android được chuyển cho hàng đợi xử lý riêng. Callback của Windows không chờ mạng. Khi xác định mép phải tính đến DPI khác nhau giữa các màn hình. [Raw Input](https://learn.microsoft.com/windows/win32/inputdev/about-raw-input) · [Tọa độ con trỏ](https://learn.microsoft.com/windows/win32/menurc/about-cursors) |
| Ubuntu X11 | Dùng hình học màn hình từ XRandR, nhận sự kiện qua X11 và giữ chuột, bàn phím trong lúc điều khiển Android. Nếu chỉ nhận được một trong hai quyền giữ, giải phóng phần đã nhận được và giữ thao tác ở laptop. [Xlib](https://www.x.org/docs/X11/xlib.pdf) |
| Ubuntu Wayland | Kiểm tra InputCapture portal và khả năng nhận chuột, phím của compositor. Khi được cấp phép, đặt đường kích hoạt ở mép ngoài và nhận sự kiện qua libei. Nếu môi trường không cấp khả năng này, báo rõ giới hạn và dùng cửa sổ điều khiển thủ công của scrcpy. Chỉ nghiệm thu chuyển qua mép trên Wayland sau khi kiểm thử đúng phiên Ubuntu của người dùng. [InputCapture portal](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.InputCapture.html) |

Điện thoại được gắn với một mép thực ngoài cụm màn hình. Nếu một phần mép giáp màn hình PC khác, chỉ đoạn mép còn trống được dùng để chuyển sang Android. Đổi bố trí màn hình hoặc rút màn hình đang chọn sẽ đưa thao tác về laptop trước khi tính lại vị trí. Dùng di chuyển tương đối cho chuột Android. Bản hiện tại có vùng kích hoạt dọc chỉnh được và thời gian giữ ở mép, chừa góc màn hình cho thao tác thông thường. Bản này có thao tác lắc ngang hoặc phím riêng để quay về laptop. Đẩy qua mép điện thoại để quay về vẫn cần cách xác định vị trí con trỏ Android đáng tin cậy.

### 3.2 Ghép bằng QR và xác định điện thoại đích

1. Kết nối laptop và điện thoại vào cùng mạng Wi‑Fi. Trên laptop, bấm **Thêm điện thoại → Hiện mã QR**. VietDesk hiển thị QR ghép nối ADB trong phiên đang chờ quét.
2. Cầm đúng chiếc điện thoại muốn điều khiển, mở **Tùy chọn nhà phát triển → Gỡ lỗi không dây → Ghép nối thiết bị bằng mã QR**, rồi dùng trình quét trong mục này quét QR trên laptop. Tên mục có thể khác nhẹ theo bản Android hoặc HyperOS. [Hướng dẫn QR của Android](https://developer.android.com/studio/run/device#wireless)
3. Khi kết nối được xác thực, VietDesk hiện tên mẫu máy và thông tin kết nối để bạn kiểm tra. Bạn có thể đặt tên gợi nhớ, ví dụ **Redmi K70 Pro của tôi**, rồi chọn **Dùng thiết bị này** để đưa phiên về trạng thái **Sẵn sàng**. Việc quét xác định điện thoại tham gia phiên ghép. Bước xác nhận chọn thiết bị mà VietDesk sẽ điều khiển.
4. Nếu điện thoại thiếu mục quét QR hoặc Wi‑Fi chặn phát hiện thiết bị qua mDNS, chọn **Ghép bằng mã sáu số**. Nhập địa chỉ/cổng và mã hiện trong mục ghép bằng mã trên điện thoại. Nếu ghép xong mà chưa kết nối, nhập địa chỉ/cổng kết nối đang hiện ở trang **Gỡ lỗi không dây**. Hai cổng có thể khác nhau. [Ghép nối và xử lý lỗi ADB qua Wi‑Fi](https://developer.android.com/tools/adb#connect-to-a-device-over-wi-fi-android-11+)

QR dùng định dạng ghép nối của Android Wireless Debugging, với tên phiên ngẫu nhiên và bí mật tạm thời. Khi quét, điện thoại công bố dịch vụ ghép nối mang tên phiên đó. VietDesk chỉ xử lý dịch vụ khớp với QR đang hiển thị và đóng phiên QR khi ghép thành công, hủy hoặc hết thời hạn. Để chọn kênh điều khiển, bộ kết nối đối chiếu định danh thiết bị ADB đã xác thực từ phiên ghép nếu backend cung cấp. Nếu thiếu định danh hoặc có nhiều ứng viên, yêu cầu người dùng đối chiếu địa chỉ/cổng đang hiện trên chiếc điện thoại họ cầm. Tên mẫu máy chỉ dùng để hiển thị vì hai điện thoại cùng mẫu có thể trùng tên. VietDesk chỉ gửi thao tác tới kết nối ADB đã được xác nhận. [Kiến trúc ADB Wi‑Fi và các dịch vụ mDNS](https://android.googlesource.com/platform/packages/modules/adb/+/HEAD/docs/dev/adb_wifi.md)

### 3.3 Luồng điều khiển

1. Sau khi xác nhận thiết bị, trạng thái là **Sẵn sàng** và chuột vẫn ở laptop. Trong bản thử đầu tiên, dùng lệnh scrcpy chính thức để xác nhận chuột và bàn phím UHID hoạt động trên Redmi khi tắt video và âm thanh. Khi tích hợp chuyển mép, bộ điều khiển nhận sự kiện chuẩn hóa và gửi vào kênh điều khiển của scrcpy. Nếu cần dùng giao thức điều khiển nội bộ của scrcpy, ghim phiên bản client/server theo cặp và kiểm thử tương thích trước mỗi lần nâng cấp. [Chế độ chỉ điều khiển của scrcpy](https://github.com/Genymobile/scrcpy/blob/master/doc/control.md#control-only)
2. Khi con trỏ vượt mép đã chọn hoặc người dùng bấm nút chuyển, VietDesk chỉ chuyển sang Android nếu kênh điều khiển sẵn sàng. Tránh chuyển khi đang giữ nút chuột hoặc phím bổ trợ để một lần kéo không bị chia sang hai thiết bị. Trạng thái hiển thị **Đang điều khiển Android** trong lúc thao tác được gửi đến điện thoại.
3. Phím quay về, nút ngắt, máy tính ngủ, thay đổi thiết bị hoặc mất kết nối đều dừng việc thu nhận thao tác ở máy tính. Khi kênh còn hoạt động, gửi trạng thái nhả các phím và nút đang giữ. Khi kênh đã mất, đóng phiên cũ, bỏ các thao tác đang xếp hàng và hiển thị lỗi. Phiên mới sẽ trở về **Sẵn sàng** trên laptop.

Bàn phím UHID đưa phím vật lý sang Android. Bố cục và bộ gõ của điện thoại quyết định ký tự hiện ra. Kiểm tra riêng việc gõ tiếng Việt trên Redmi với bộ gõ người dùng đang sử dụng. Dán văn bản tiếng Việt qua clipboard là luồng kiểm thử độc lập.

Trong bản hiện tại, Windows và Xorg dùng một kênh điều khiển ADB chuyển tiếp trên loopback. Hàng đợi có giới hạn, gộp các lần di chuyển kề nhau và giữ thứ tự so với nhấp chuột hoặc phím. Wayland hiện dùng cửa sổ scrcpy ở chế độ chỉ điều khiển. Tích hợp chuyển mép bằng InputCapture portal vẫn là công việc tiếp theo.

Sau khi người dùng xác nhận điện thoại, VietDesk có thể lưu tên và GUID ADB cục bộ để tìm lại thiết bị khi cổng đổi. Thao tác kết nối lại cần một nút bấm. Trên Windows, HUD và vạch cổng mép không nhận nhấp chuột. Tính năng soạn nhanh mở ô nhập trên laptop, dùng bộ gõ hiện có và chỉ đặt clipboard Android rồi gửi thao tác dán khi người dùng bấm **Gửi và dán**.

### 3.4 Clipboard thủ công

| Thao tác | Kết quả |
| --- | --- |
| **Gửi clipboard sang Android** | Đọc văn bản hiện có trên laptop khi bấm nút và đặt vào clipboard Android để người dùng dán trong app đang mở. |
| **Lấy clipboard từ Android** | Yêu cầu văn bản hiện có từ Android và đặt vào clipboard laptop nếu nhận được phản hồi hợp lệ từ phiên đang kết nối. |
| Mất kết nối, kênh bận hoặc clipboard không có văn bản | Hiển thị lý do và giữ nội dung clipboard bên nhận. Yêu cầu lấy clipboard cũ bị hủy khi phiên đổi thiết bị hoặc kết thúc. |

Cấu hình scrcpy tắt đồng bộ clipboard tự động. Chỉ nhận kết quả đọc clipboard Android khi vừa có yêu cầu **Lấy clipboard từ Android** trên phiên tương ứng. Với chế độ điều khiển tự thử bằng giao diện scrcpy, kiểm tra các lệnh clipboard tường minh và phân biệt chúng với Ctrl+V mặc định của Android. [Hành vi clipboard scrcpy](https://github.com/Genymobile/scrcpy/blob/master/doc/control.md#copy-paste)

## 4. Quyền riêng tư và dữ liệu

- VietDesk chỉ truyền sự kiện chuột, bàn phím và văn bản clipboard người dùng yêu cầu giữa các thiết bị đã ghép nối. Chỉ nhận thao tác để gửi ra khi người dùng đang điều khiển Android. Hành động phát hiện mép ở trạng thái sẵn sàng chỉ cần thông tin vị trí chuột.
- VietDesk lưu cấu hình vị trí màn hình và tùy chọn phiên trên máy. Nhật ký chẩn đoán chỉ ghi trạng thái, lỗi kết nối và tên thành phần gặp lỗi. Mã ghép đôi, bí mật trong QR, chuỗi phím và nội dung clipboard chỉ được xử lý trong bộ nhớ khi cần dùng. Đóng phiên QR xóa bí mật tạm thời khỏi VietDesk. Quyền ADB đã ghép vẫn được quản lý trong Android.
- Gỡ lỗi không dây trao quyền ADB cho laptop đã ghép nối. Giao diện giải thích quyền này trước khi ghép. Lệnh **Ngắt kết nối** dừng phiên VietDesk. Để thu hồi quyền ghép của laptop, người dùng chọn **Quên** máy tính trong cài đặt **Gỡ lỗi không dây** trên Android. [Quản lý thiết bị đã ghép ADB](https://developer.android.com/tools/adb#connect-to-a-device-over-wi-fi-android-11+)
- Kết nối chạy trong LAN, không mở cổng điều khiển của VietDesk ra Internet. Kênh chuyển tiếp trên laptop, nếu cần, chỉ lắng nghe loopback. Thiết kế không cần máy chủ trung gian, tài khoản VietDesk hay telemetry.
- Bản đầu giữ quyền truy cập đầu vào trên Wayland trong phạm vi portal của compositor. Điều khiển qua ADB và clipboard thủ công không cần quyền đọc SMS, danh bạ, thông báo, camera hay micrô trên điện thoại.
- Mọi tính năng mở rộng ở Mục 6 đều tuân theo cơ chế **bật theo từng mô-đun (opt-in)**: chưa bật thì không khởi tạo tiến trình phụ, không mở cổng cục bộ và không yêu cầu quyền tương ứng. Ảnh chụp màn hình xuyên thiết bị, ảnh từ Clipboard PC, vùng mã VietQR và chuỗi văn bản soạn nhanh chỉ xử lý trong bộ nhớ (RAM) hoặc tệp tạm xóa ngay sau phiên; máy chủ Web nội bộ chỉ lắng nghe loopback (`127.0.0.1`) qua đường hầm `adb reverse` của đúng thiết bị đã xác thực khi người dùng chủ động mở, kèm mã khóa một lần (one-time token).
- Với mô-đun đọc thông báo & gợi ý OTP qua ADB (Mục 6.7), dữ liệu `dumpsys notification` chỉ phân tích cục bộ trong RAM để trích tiêu đề/OTP mới, không bao giờ ghi ra đĩa hay log; khi chép OTP vào Clipboard Windows phải gắn cờ loại trừ lịch sử/đám mây (`ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory=0`, `CanUploadToCloudClipboard=0`) và tự xóa sau thời hạn ngắn nếu nội dung clipboard chưa đổi.

## 5. Thiết kế giao diện người dùng

Đặc tả chi tiết bố cục cửa sổ, bản đồ cổng mép, lớp phủ trạng thái (HUD nổi, vạch sáng mép màn hình), thanh soạn nhanh tiếng Việt, kệ thả tệp và giao diện Web nội bộ trên điện thoại được lưu riêng tại:

- Tài liệu đặc tả: [thiet-ke-giao-dien.md](thiet-ke-giao-dien.md)
- Bản mẫu HTML tương tác trực tiếp (chạy độc lập không cần mạng): [giao-dien-mau.html](vietdesk-prototype.html)

## 6. Thiết kế tính năng tương tác mở rộng (Lộ trình v1.1 – v2.5)

Toàn bộ các tính năng dưới đây được tự thiết kế độc lập trên kiến trúc Python thuần (`stdlib` + `ctypes`) của VietDesk, tận dụng tối đa kết nối Gỡ lỗi không dây + `scrcpy 5.0.1` có sẵn hoặc trình duyệt sẵn có trên điện thoại để người dùng **không phải cài đặt APK ngoài luồng**.

```mermaid
flowchart TB
    subgraph PC["Laptop Windows / Ubuntu (VietDesk Core)"]
        UI["Spatial Desk Studio · HUD Nổi · Khay hệ thống · Pin/Dung lượng"]
        INP["Cổng mép thông minh · Lắc chuột · Nút hông · Cầu nối USB→Wi-Fi"]
        VN["Ô Soạn nhanh Tiếng Việt (F8) · Clipboard Văn bản & Ảnh 2 chiều"]
        DROP["Kệ thả 2 chiều: Tệp / Link / VietQR / Lấy ảnh & tệp mới nhất"]
        MEDIA["Cầu nối Media scrcpy: Âm thanh · Quay màn hình · Webcam/Mic"]
        SMART["Tiện ích ADB: Auto DND thuyết trình · Thông báo Toast & OTP"]
        WEB["Máy chủ Web Companion v2 (adb reverse loopback + Token 1 lần)"]
    end

    subgraph PHONE["Điện thoại Android (Không cần cài APK)"]
        ADB["Kênh ADB & scrcpy 5.0.1 (UHID, Audio, Camera, Screencap, Dumpsys)"]
        PWA["Trình duyệt điện thoại (Macro theo App, Cuộn 2 ngón, Gửi ảnh Camera)"]
    end

    UI --> INP
    INP --> ADB
    VN <--> ADB
    DROP <--> ADB
    MEDIA <--> ADB
    SMART <--> ADB
    WEB <-->|"adb reverse 127.0.0.1"| PWA
```

### 6.1 Nâng cấp điều khiển mép, gõ tiếng Việt và chuột nhiều nút (v1.1)

| Tính năng | Vấn đề thực tế cần giải quyết | Cơ chế hoạt động trong VietDesk |
| --- | --- | --- |
| **Cổng mép hoạt động (Active Edge Portal) & Lực cản mép** | Bắt toàn bộ chiều cao màn hình dễ làm văng chuột sang điện thoại khi người dùng bấm nút đóng cửa sổ `[✕]` ở góc trên hoặc thanh tác vụ ở góc dưới. | Cho phép kéo hình đại diện điện thoại dọc theo mép màn hình để chỉ mở một đoạn cổng hoạt động (mặc định 30%–85% chiều cao), kết hợp ngưỡng lực cản (ví dụ 80 px đẩy thêm) hoặc tùy chọn giữ phím `Ctrl` khi vượt mép. |
| **Nhớ thiết bị qua mDNS TLS GUID** | Android đổi cổng kết nối ngẫu nhiên sau mỗi lần bật lại Gỡ lỗi không dây. | Lưu định danh GUID đã ghép nối vào cấu hình máy để tự động dò dịch vụ `_adb-tls-connect._tcp` và hiển thị thẻ kết nối lại 1 chạm. |
| **Viền sáng 3px & HUD viên thuốc xuyên chuột** | Khi cửa sổ chính thu xuống khay hệ thống và bộ bắt sự kiện chặn bàn phím/chuột laptop, người dùng dễ tưởng máy tính bị treo. | Hiện vạch mảnh 3px tại đúng đoạn cổng mép và một viên thuốc HUD không chiếm tiêu điểm (`WS_EX_TRANSPARENT` / `overrideredirect`) báo rõ trạng thái **Đang điều khiển Android** cùng phím thoát. |
| **Lắc chuột quay về (Shake-to-Return)** | Khi tay không đặt trên bàn phím để bấm `F12`, việc kéo con trỏ về lại laptop bị bất tiện. | Phát hiện chuỗi đảo chiều trục X liên tiếp biên độ lớn trong khoảng ngắn (~400 ms) khi đang điều khiển Android để trả con trỏ về laptop ngay lập tức. |
| **Phím tắt Clipboard chủ động toàn cục** | Khi đang điều khiển Android, chuột bị khóa nên không thể bấm nút gửi/lấy clipboard trên cửa sổ VietDesk nếu không thoát ra trước. | Bắt trực tiếp tổ hợp `Ctrl+Alt+V` (đẩy clipboard laptop sang Android) và `Ctrl+Alt+C` (lấy clipboard từ Android về laptop) ngay bên trong luồng hook đầu vào, giữ nguyên nguyên tắc chỉ truyền khi người dùng bấm lệnh. |
| **Ô Soạn nhanh Tiếng Việt (`F8` Quick Viet Compose)** | Bàn phím cứng UHID phụ thuộc bố cục *Physical Keyboard* trên điện thoại (HyperOS/Gboard thường mặc định tiếng Anh gây lỗi dấu Telex/VNI). | Bấm `F8` mở thanh nhập nổi kiểu Spotlight ngay trên laptop để gõ bằng Unikey/EVKey/IBus quen thuộc; nhấn `Enter` sẽ đặt chuỗi UTF‑8 vào clipboard Android, gửi lệnh dán vào ô chat đang mở rồi trả ngay tiêu điểm điều khiển về điện thoại. |
| **Điều hướng Android bằng nút phụ chuột** | Thao tác quay lại hoặc chuyển đa nhiệm trên điện thoại bằng chuột 2 nút tốn nhiều cú vuốt. | Gán nút hông dưới (`Mouse 4`) = Android `Back`, nút hông trên (`Mouse 5`) = `App Switcher (Recents)`, nhấp chuột giữa = `Home`. |

### 6.2 Tương tác Laptop → Điện thoại không cần cài APK (v1.2 – v1.5)

1. **Kệ thả mép màn hình & Bắn Link mở đúng App gốc (Edge Drop Shelf & Intent Handoff):**
   - Khi người dùng kéo một đường dẫn URL, văn bản hoặc tệp tới gần cổng mép (hoặc lắc nhẹ tệp đang kéo), một kệ thả nhỏ bung ra sát mép màn hình.
   - **Với đường dẫn (`http`/`https`):** Gọi `adb shell am start -a android.intent.action.VIEW -d "<url>"` để điện thoại tự mở thẳng ứng dụng gốc tương ứng (Shopee, Google Maps, YouTube, trình duyệt) mà không cần gửi link vòng qua ứng dụng nhắn tin.
   - **Với tệp ảnh/tài liệu:** Đẩy vào `/sdcard/Download/VietDesk/` và phát tín hiệu quét MediaStore (`MEDIA_SCANNER_SCAN_FILE`) để ảnh xuất hiện ngay đầu thư viện trên điện thoại.
   - **Với gói `.apk`:** Hiện hộp thoại xác nhận tên gói trước khi chạy `adb install` ngầm.
2. **Chụp màn hình điện thoại dán thẳng vào Laptop (`Ctrl+Alt+S`):**
   - Đọc luồng ảnh PNG trực tiếp từ bộ nhớ qua `adb exec-out screencap -p` (không ghi tệp rác lên bộ nhớ điện thoại) và nạp thẳng vào clipboard hình ảnh của Windows/Ubuntu trong dưới 1 giây để người dùng dán (`Ctrl+V`) ngay vào Word, PowerPoint, Figma hoặc khung chat. Hỗ trợ chế độ cắt vùng chọn và nhận diện chữ tiếng Việt (OCR cục bộ) khi cần lấy nhanh mã số hoặc nội dung hóa đơn.
3. **Mở riêng từng App Android thành cửa sổ độc lập trên Laptop (Per-App Virtual Display):**
   - Tận dụng tính năng màn hình ảo của `scrcpy` (`--new-display` kết hợp `--start-app=<package>`) để chạy riêng một ứng dụng Android (ví dụ Zalo, ứng dụng ngân hàng/chấm công, ghi chú) trong cửa sổ riêng trên màn hình máy tính, trong khi màn hình vật lý của điện thoại vẫn tắt hoặc hiển thị tác vụ khác.
4. **Camera điện thoại làm Máy Scan bàn học (Desk Scanner) & Webcam nét cao:**
   - Khởi chạy luồng `--video-source=camera` từ cụm camera sau của điện thoại khi người dùng mở công cụ **Máy Scan bàn làm việc**: hỗ trợ chụp tài liệu giấy/CCCD đặt trên bàn, tự động căn phẳng phối cảnh 4 góc (perspective transform) và sao chép ảnh sạch vào laptop.
5. **Tự khóa Laptop khi cầm điện thoại rời bàn (Proximity Lock) & Tìm điện thoại:**
   - Tùy chọn khóa màn hình máy tính (`LockWorkStation` trên Windows / `loginctl lock-session` trên Ubuntu) khi kết nối với điện thoại đã ghép nối bị mất liên lạc quá ngưỡng thời gian cấu hình (ví dụ 30 giây khi người dùng mang điện thoại rời chỗ ngồi). Chiều ngược lại cung cấp nút **Đổ chuông tìm máy** phát âm báo trên điện thoại khi để thất lạc trong phòng.

### 6.3 Tương tác Điện thoại → Laptop qua Web nội bộ không cài App (v2.0)

Khi người dùng bật chế độ **Phụ kiện Web (VietDesk Web Companion)**, ứng dụng mở một máy chủ HTTP/WebSocket nội bộ chỉ lắng nghe trong mạng LAN với đường dẫn chứa khóa ngẫu nhiên một lần trong mã QR:

1. **Bàn phím phụ cảm ứng (Touch Macro Deck):** Đặt điện thoại nằm ngang dưới màn hình laptop để hiển thị lưới nút bấm cảm ứng tùy biến (Tắt/Bật mic khi họp trực tuyến, Dừng/Chuyển bài nhạc, Đổi màn hình ảo, Chụp vùng màn hình, Chạy nhanh kịch bản kiểm thử).
2. **Điều khiển Trình chiếu Slide & Bút Laser cảm biến:** Phục vụ thuyết trình và bảo vệ đồ án — màn hình điện thoại hiển thị nút tiến/lùi slide (`PageDown`/`PageUp`), bộ đếm thời gian thuyết trình có rung báo sắp hết giờ, và nút giữ **Bút Laser** đọc góc nghiêng thiết bị để vẽ con trỏ laser đỏ nổi trên màn hình máy chiếu của laptop.
3. **Bàn rê từ xa (Couch Trackpad & Media Remote):** Biến màn hình điện thoại thành bàn rê cảm ứng đa điểm (di chuột, cuộn hai ngón), thanh chỉnh âm lượng hệ thống và hẹn giờ tắt/ngủ máy tính khi xem phim từ xa.

### 6.4 Tiện ích chuyên biệt theo thói quen sử dụng tại Việt Nam (v1.5 – v2.0)

1. **Cầu nối Thanh toán VietQR & Quét mã vạch hai chiều:**
   - **Laptop → Điện thoại (Thanh toán nhanh):** Phím tắt khoanh vùng mã VietQR đang hiển thị trên trình duyệt máy tính, đẩy ảnh mã sang vùng nhớ ảnh tạm của điện thoại và mở nhanh ứng dụng Ngân hàng đã chọn để quét từ thư viện ảnh chỉ với một chạm.
   - **Điện thoại → Laptop (Đầu đọc mã không dây):** Mở trình quét camera trên giao diện Web nội bộ của điện thoại để quét liên tiếp mã vạch hàng hóa, mã vận đơn hoặc mã QR và điền thẳng chuỗi kết quả vào vị trí con trỏ đang nhập liệu (Excel, biểu mẫu web) trên laptop.
2. **Tự giảm âm lượng nhạc Laptop khi điện thoại đổ chuông (Call Audio Ducking):**
   - Khi phiên kết nối phát hiện trạng thái cuộc gọi đến (`RINGING` qua trạng thái hệ thống được cấp phép), VietDesk tự động hạ nhỏ âm lượng phát nhạc trên laptop và nháy thông báo trên thanh HUD để người dùng đeo tai nghe máy tính không bỏ lỡ cuộc gọi, sau đó khôi phục âm lượng cũ khi cuộc gọi kết thúc.

### 6.5 Trao đổi Tệp & Ảnh hai chiều tức thì (v2.1)

1. **Lấy ảnh và tệp mới nhất từ Điện thoại → PC (`Pull Latest Media/File`):**
   - Bổ sung chiều ngược lại cho `DropShelf` và menu Khay hệ thống mà không cần mở trình quản lý tệp rườm rà:
     - **Lấy ảnh mới nhất (`Ctrl+Alt+D`):** Dò tệp ảnh hợp lệ mới nhất (`.jpg`, `.jpeg`, `.png`, `.webp`) trong `/sdcard/DCIM/Camera`, `/sdcard/Pictures/Screenshots` và `/sdcard/Pictures` bằng truy vấn `adb shell` an toàn; kéo luồng dữ liệu về `Downloads/VietDesk/` và đồng thời giải mã qua GDI+ (`GdipCreateBitmapFromStream` hỗ trợ cả JPEG lẫn PNG) để nạp thẳng vào **Clipboard ảnh của Windows**, sẵn sàng bấm `Ctrl+V` dán ngay vào Word, Zalo PC hoặc trình duyệt.
     - **Lấy tệp mới nhất:** Dò tệp mới nhất trong `/sdcard/Download` (kiểm tra kích thước tối đa an toàn trước khi kéo, tránh treo khi gặp tệp video hàng GB) và kéo về `Downloads/VietDesk/` kèm mở chọn tệp trong Explorer/Files.
2. **Đồng bộ Clipboard ảnh chiều PC → Điện thoại (`Ctrl+Alt+P`):**
   - Đọc dữ liệu ảnh hiện có trong Clipboard máy tính (ưu tiên định dạng `PNG` gốc, rơi về `CF_DIB` / `CF_DIBV5` chuyển sang PNG nén `zlib` trong bộ nhớ), đẩy nguyên tử qua tệp tạm `.part` vào `/sdcard/Pictures/VietDesk/Clip-<timestamp>.png` và phát `MEDIA_SCANNER_SCAN_FILE` để ảnh hiện ngay đầu khung chọn ảnh của Zalo/Messenger/Telegram trên điện thoại.
3. **Chụp & Gửi ảnh trực tiếp từ Web Companion lên PC:**
   - Vượt qua giới hạn trình duyệt di động chặn `getUserMedia` trên giao thức HTTP không có chứng chỉ TLS bằng cách sử dụng thẻ chuẩn `<input type="file" accept="image/*" capture="environment">` ngay trên trang **Phụ kiện Web** chạy qua đường hầm `adb reverse` (`127.0.0.1`).
   - Khi người dùng chụp ảnh tài liệu/bảng trắng hoặc chọn ảnh trên điện thoại, trình duyệt tải thẳng luồng byte ảnh (`POST /upload`, giới hạn kích thước `<= 25 MB`, xác thực chữ ký tệp PNG/JPEG/WebP) lên VietDesk để lưu vào `Pictures/VietDesk/` và tự chép vào **Clipboard ảnh Windows**.

### 6.6 Cầu nối Đa phương tiện `scrcpy 5.0.1`: Âm thanh, Quay màn hình & Webcam/Mic (v2.2)

1. **Chuyển âm thanh Android sang loa/tai nghe Laptop (`Audio Bridge`):**
   - **Tích hợp trong cửa sổ màn hình ĐT:** Cho phép bật công tắc *Truyền âm thanh ĐT* khi mở cửa sổ `scrcpy` (bỏ cờ `--no-audio`, dùng `--audio-codec=opus`, tùy chọn `--audio-source=output` tắt loa ĐT hoặc `--audio-source=playback --audio-dup` phát song song).
   - **Chế độ Chỉ nghe âm thanh (`Audio-Only Mode`):** Chạy tiến trình phụ `scrcpy --serial=<s > --no-video --no-window --no-control --audio-source=output --audio-codec=opus` để nghe voice note, nhạc hoặc video điện thoại ngay trên tai nghe đang cắm vào laptop mà không tốn tài nguyên giải mã hình ảnh.
2. **Quay màn hình điện thoại nhanh (`Quick Screen Recorder` — `Ctrl+Alt+R`):**
   - Bấm nút hoặc phím tắt để bắt đầu/dừng ghi hình màn hình điện thoại bằng `scrcpy --no-window --record=<path>` (mặc định định dạng `.mkv` qua `--record-format=mkv` để an toàn dữ liệu ngay cả khi rớt mạng đột ngột, hoặc `.mp4` kết hợp tín hiệu dừng chuẩn `CTRL_BREAK_EVENT` trên Windows / `SIGINT` trên Linux để đóng header tệp hợp lệ).
   - Lưu tại `Videos/VietDesk/Record-<timestamp>.mkv`, tùy chọn ghi kèm âm thanh hệ thống của điện thoại, hiển thị chấm đỏ trạng thái đang quay trên giao diện/Tray và mở nhanh thư mục chứa video sau khi dừng.
3. **Biến điện thoại thành Webcam & Micro không dây (`Camera & Mic Bridge`):**
   - Tận dụng khả năng truy cập camera trực tiếp của `scrcpy 5.0.1` trên Android 12+ (`--video-source=camera --camera-facing=back|front`, tùy chọn `--camera-size=1920x1080`, `--camera-fps=30`, `--camera-torch` bật đèn flash và `--audio-source=mic-camcorder`).
   - Trên **Ubuntu**, hỗ trợ xuất thẳng vào thiết bị webcam ảo qua `--v4l2-sink=/dev/videoN` khi có `v4l2loopback`. Trên **Windows**, mở cửa sổ khung hình sạch không viền (`--window-borderless`) tối ưu để bắt nguồn trực tiếp vào OBS Virtual Camera hoặc dùng làm kính lúp/máy soi tài liệu bàn làm việc độ nét cao.

### 6.7 Giám sát Thiết bị, Chế độ Thuyết trình & Thông báo Thông minh (v2.3)

1. **Hiển thị Pin, Trạng thái sạc & Dung lượng trống (`Device Telemetry`):**
   - Thăm dò nhẹ không chặn giao diện (mỗi `60 giây` khi phiên đang kết nối hoặc ngay khi mở cửa sổ chính, tự ngắt khi mất kết nối) qua `adb shell dumpsys battery` và `adb shell df -k /data`.
   - Hiển thị `% pin`, biểu tượng đang sạc (`⚡`) và số GB trống ngay trên thẻ thiết bị và chú giải (tooltip) của biểu tượng Khay hệ thống; phát một thông báo nhắc nhẹ duy nhất khi pin điện thoại tụt xuống dưới `15%` và chưa cắm sạc.
2. **Chế độ Thuyết trình / Tập trung tự động (`Auto DND`):**
   - Khi người dùng bật tùy chọn *Tự bật Không làm phiền khi trình chiếu*, VietDesk đọc trạng thái `zen_mode` hiện tại của Android trước khi mở chế độ Slide/Laser trên Web Companion (hoặc khi mở cửa sổ trình chiếu màn hình ĐT), chuyển sang chế độ ưu tiên (`cmd notification set_dnd priority` / `on`), và đảm bảo **khôi phục đúng trạng thái DND ban đầu** ngay khi đóng phiên trình chiếu hoặc thoát ứng dụng.
3. **Đồng bộ Thông báo Android lên Windows Toast & Trích xuất OTP nhanh (Opt-in):**
   - Khi người dùng chủ động bật công tắc *Hiện thông báo ĐT trên máy tính*, một luồng thăm dò chu kỳ thưa (`3–5 giây`) đọc `adb shell dumpsys notification --noredact`, đối chiếu khóa định danh thông báo (`key` + `postTime`) để chỉ bắt thông báo mới phát sinh sau thời điểm bật và lọc theo danh sách ứng dụng quan tâm (Tin nhắn SMS, Điện thoại, Zalo, Ngân hàng...).
   - Đẩy thông báo lên vùng thông báo góc màn hình Windows thông qua `Shell_NotifyIconW` (`NIF_INFO` balloon/toast thuần Win32, không cần thư viện ngoài).
   - **Bắt mã OTP thông minh (`Smart OTP`):** Nếu nội dung thông báo khớp mẫu mã xác thực 4–8 chữ số đi kèm từ khóa ngữ cảnh (`OTP`, `mã xác thực`, `verification code`, `ma xac nhan`), cung cấp nút/lệnh *"Chép mã OTP mới nhất"* vào Clipboard riêng tư của Windows kèm bộ hẹn giờ tự dọn sạch sau `45 giây` nếu clipboard chưa bị ghi đè. Giao diện nêu rõ giới hạn: một số bản Android 15+ hoặc HyperOS có thể ẩn nội dung nhạy cảm (`REDACTED`) trên kênh ADB nếu chưa bật quyền tương ứng trên máy.

### 6.8 Cầu nối USB → Wi‑Fi 1 chạm & Phụ kiện Web v2 (v2.4)

1. **Chuyển nhanh từ Cáp USB sang Không dây 1 chạm (`USB-to-WiFi Bridge`):**
   - Dành cho các dòng máy Android thiếu mục quét QR, lỗi ghép mã 6 số hoặc mạng Wi‑Fi công ty/trường học chặn gói quảng bá mDNS (`_adb-tls-connect._tcp`).
   - Khi phát hiện điện thoại đang cắm cáp USB ở trạng thái `device`, VietDesk hiển thị nút **"⚡ Chuyển sang Wi‑Fi qua cáp USB"**: tự động truy vấn địa chỉ IPv4 giao diện `wlan0` của điện thoại (`ip -o -4 addr show wlan0`), kích hoạt cổng TCP/IP (`adb -s <usb_serial> tcpip 5555`), đợi thiết bị mở cổng rồi gọi `adb connect <ip>:5555` và chuyển phiên điều khiển sang không dây để người dùng rút cáp dùng ngay.
2. **Phụ kiện Web thế hệ 2 (`Web Companion v2`):**
   - **Sửa triệt để vòng đời HTTP trên Windows:** Đảm bảo máy chủ đọc xả hết phần thân gói tin theo `Content-Length` (trong ngưỡng an toàn) trước khi trả mã lỗi `401/403/413`, loại bỏ hoàn toàn lỗi ngắt kết nối sớm `ConnectionAbortedError (WinError 10053)` trên ngăn xếp TCP Windows.
   - **Cử chỉ cảm ứng đa điểm trên Bàn rê Web:** Bổ sung nhận diện chạm 2 ngón kéo dọc để cuộn trang mượt (`wheel`), chạm 2 ngón nhấp chuột phải (`right_click`), và vuốt ngang 3 ngón để chuyển Màn hình ảo Windows (`desktop_left` / `desktop_right`).
   - **Bộ phím tắt tùy biến theo Hồ sơ Ứng dụng (`App Macro Profiles`):** Cho phép chuyển nhanh bảng nút trên điện thoại giữa các hồ sơ: *Chung* (`Copy`, `Paste`, `Undo`, `Alt+Tab`, `Chụp vùng PC`), *Trình chiếu (PowerPoint/PDF)* và *Lập trình (VS Code / Terminal: Run, Toggle Terminal, Format, Search)*.

## 7. Tiến độ triển khai và nghiệm thu

| Mốc | Kết quả cần xác nhận |
| --- | --- |
| 1 · Redmi và Windows qua Wi‑Fi | Quét QR từ Redmi và kiểm tra VietDesk chỉ chọn đúng chiếc đã quét khi có thiết bị Android thứ hai trên LAN. Thử lại bằng mã sáu số khi phát hiện qua mDNS bị chặn. Trên giao diện Android thật, kiểm tra di chuyển, cuộn, nhấp, kéo, gõ và dán tiếng Việt. Xác nhận không có luồng video hoặc âm thanh. |
| 2 · Điều phối và clipboard | Chuyển vào Android từ mép trái hoặc phải, phím quay về giải phóng đầu vào, và clipboard văn bản chạy từng chiều bằng thao tác chủ động. Copy một đoạn thử mà chưa bấm gửi và xác nhận clipboard ở thiết bị kia giữ nguyên. |
| 3 · Ubuntu | Kiểm tra trên X11 và trên phiên Wayland thực tế. Kiểm tra đường chuyển mép khi InputCapture khả dụng và đường điều khiển thủ công khi portal không có hoặc bị từ chối. |
| 4 · Lỗi và đóng gói | Thử mất Wi‑Fi khi đang giữ phím, khóa điện thoại, máy tính ngủ, ứng dụng bị tắt và thay đổi bố trí màn hình. Sau mỗi lỗi, chuột và bàn phím laptop dùng bình thường. Chỉ đóng gói Windows và Ubuntu sau khi những luồng tương ứng hoạt động trên máy thật. |
| 5 · Cổng mép thông minh, HUD & Tiếng Việt (v1.1) | Kiểm tra vùng an toàn hai góc màn hình, lực cản mép, lắc chuột quay về, gán nút hông chuột (`Back`/`Recents`), phím tắt clipboard `Ctrl+Alt+V/C` và ô Soạn nhanh Tiếng Việt `F8` dán chuẩn dấu vào Zalo trên Redmi K70 Pro. |
| 6 · Công cụ Zero-APK đợt 1 (v1.2 – v1.5) | Kiểm tra kệ thả link mở đúng app gốc trên Android, `Ctrl+Alt+S` chụp màn hình điện thoại vào clipboard máy tính < 1 giây, mở cửa sổ app riêng qua màn hình ảo scrcpy, luồng VietQR và tự khóa máy khi rời bàn. |
| 7 · Phụ kiện Web hai chiều v1 & v2 (v2.0 – v2.4) | Mở Touch Macro Deck theo hồ sơ app, bút Laser trình chiếu slide, cuộn 2 ngón trên bàn rê và tải ảnh chụp từ trình duyệt điện thoại thẳng vào Clipboard Windows qua `adb reverse`; kiểm tra hủy quyền truy cập ngay khi đóng phiên Web và không phát sinh lỗi `WinError 10053`. |
| 8 · Tệp/Ảnh hai chiều & Cầu nối USB→Wi‑Fi (v2.1 & v2.4) | Kiểm tra `Ctrl+Alt+D` lấy ảnh mới nhất từ ĐT vào Clipboard PC, `Ctrl+Alt+P` đẩy ảnh từ Clipboard PC sang thư viện ĐT, lấy tệp mới nhất từ `Download` và chuyển kết nối từ cáp USB sang Wi‑Fi 1 chạm khi tắt mDNS. |
| 9 · Cầu nối Media & Tiện ích thông minh (v2.2 – v2.3) | Kiểm tra truyền âm thanh Opus không trễ tiếng, quay màn hình `.mkv` đóng tệp an toàn trên Windows, mở Camera điện thoại làm Webcam/Máy soi, hiển thị đúng `% pin` + dung lượng trống, tự bật/khôi phục DND khi thuyết trình và thông báo Toast/OTP tự xóa sau 45 giây. |

Các phần chuyển trạng thái, chọn đoạn mép và xử lý clipboard có thể kiểm thử trước bằng thiết bị mô phỏng. Kiểm thử thật bắt đầu bằng Redmi K70 Pro và Windows, sau đó lặp lại trên Ubuntu. Không có kết quả thiết bị thật ở giai đoạn tài liệu này.
