<h1 align="center">VietDesk</h1>

<p align="center"><strong>Dùng chuột và bàn phím laptop trên điện thoại Android</strong></p>
<p align="center">Chuyển chuột qua mép màn hình, sao chép và dán giữa hai máy, gửi tệp qua mạng nội bộ.</p>

<p align="center">
  <img src="thiet-ke/anh/vietdesk-windows.png" alt="Bàn làm việc VietDesk trên Windows với bản đồ điện thoại, clipboard và các ô Dùng nhanh" width="960">
</p>
<p align="center"><sub>Giao diện Windows với dữ liệu minh họa.</sub></p>

## Cài đặt

VietDesk chạy trên **Windows x64** và **Ubuntu x64**, cần **Python 3.10 trở lên** với Tk. Ghép nối qua Wi‑Fi cần điện thoại **Android 11 trở lên** hỗ trợ Gỡ lỗi không dây. Điện thoại dùng tính năng có sẵn của Android, không cần cài APK VietDesk.

### Windows

1. Tải hoặc sao chép repo về máy, rồi chạy [Install-StartMenu.cmd](Install-StartMenu.cmd).
2. Mở **Start → VietDesk**.
3. Khi cập nhật, chọn **Thoát hẳn** từ biểu tượng VietDesk ở khay hệ thống, chạy lại trình cài và mở VietDesk từ Start.

Lệnh cài đặt chuẩn bị môi trường Python riêng và bộ chạy scrcpy. Nếu muốn chạy trực tiếp từ thư mục mã nguồn, chạy [Setup-VietDesk.cmd](Setup-VietDesk.cmd) một lần rồi mở [Start-VietDesk.cmd](Start-VietDesk.cmd).

### Ubuntu

Cài Python, Tk và venv nếu máy chưa có, rồi chạy trong thư mục VietDesk.

```sh
sh ./setup-ubuntu.sh
.venv/bin/python -m vietdesk
```

| Nền tảng | Cách điều khiển |
| --- | --- |
| Windows | Chuyển chuột qua mép màn hình đã chọn hoặc mở cửa sổ điện thoại. |
| Ubuntu Xorg | Chuyển chuột qua mép màn hình bằng phiên X11. |
| Ubuntu Wayland | Điều khiển trong cửa sổ scrcpy. |

## Kết nối lần đầu

1. Kết nối hai máy vào cùng mạng Wi‑Fi. Trên Android, mở **Tùy chọn nhà phát triển → Gỡ lỗi không dây**.
2. Trong VietDesk, chọn **Ghép máy mới → Quét QR → Hiện QR ghép nối**. Trên Android, chọn **Ghép nối thiết bị bằng mã QR** rồi quét. Bạn cũng có thể dùng tab **Nhập mã 6 số** hoặc chuyển từ cáp USB trong tab **Đã ghép / USB**.
3. Sau khi quét QR, VietDesk xác minh đúng điện thoại, tự kết nối và hiện **Đã kết nối** ngay trong khung ghép máy. Khi nhập mã sáu số hoặc địa chỉ thủ công, kiểm tra tên máy rồi chọn **Dùng thiết bị này**. Những lần sau, dùng **Kết nối lại** để tìm điện thoại đã lưu.
4. Trong **Bàn làm việc**, chọn **Bên trái** hoặc **Bên phải**. Kéo hình điện thoại để đặt vạch chuyển chuột. Giữ chuột một nhịp ở mép đã chọn để sang điện thoại. Nhấn **F12** hoặc lắc nhanh chuột trái–phải để về laptop.
5. Muốn chia sẻ văn bản, bật **Chia sẻ văn bản tự động** trong mục **Sao chép và dán**. Cài đặt được lưu riêng cho từng điện thoại.

### Dùng lại điện thoại đã ghép

Mở **Thiết bị → Kết nối lại**. Nếu đã lưu nhiều máy, chọn đúng máy trong danh sách **Máy đã lưu** trước khi kết nối. VietDesk khôi phục màn hình, mép chuyển chuột và các tùy chọn của máy đó. Khi IP hoặc cổng thay đổi, VietDesk thử tìm lại đúng thiết bị trong mạng nội bộ.

Nếu VietDesk chưa tìm được máy, bật lại **Gỡ lỗi không dây** và kiểm tra hai máy đang ở cùng Wi‑Fi. Bạn có thể nhập **IP:cổng kết nối** mới trong tab **Đã ghép / USB** để kết nối bằng quyền đã ghép. Ghép lại bằng QR hoặc mã sáu số khi điện thoại yêu cầu cấp quyền mới.

<details>
<summary>Điện thoại đã ghép nhưng chưa kết nối được</summary>

- Mở tab **Đã ghép / USB** và thử **Nhận máy đang kết nối**. Nếu VietDesk chưa tìm thấy máy, điền `IP:cổng kết nối` từ trang chính **Gỡ lỗi không dây**. Cổng này khác cổng xuất hiện khi nhập mã sáu số.
- Trên một số máy Redmi hoặc HyperOS, cần bật thêm **Gỡ lỗi USB (Cài đặt bảo mật)** để dùng chuột và bàn phím.
- Trên Windows, dùng **Tùy chỉnh chuyển chuột → Thử cổng mép tại chỗ** để kiểm tra vạch. Nếu vừa rút màn hình ngoài, vào **Cài đặt** để chọn màn hình đang kết nối.

</details>

## Làm được gì trên Windows

| Tác vụ | Trong VietDesk |
| --- | --- |
| Chia sẻ chuột, phím và văn bản | Bản đồ vị trí điện thoại, vạch chuyển chuột, HUD, khóa chuột ở laptop và clipboard hai chiều. |
| Nhập tiếng Việt | Mở **Gõ tiếng Việt** bằng **F8**, soạn bằng bộ gõ laptop rồi nhấn Enter để dán. Có thể bật **Dán xong, nhấn Enter trên điện thoại để gửi** cho từng lần soạn. |
| Gửi tệp và ảnh | **Chuyển tệp** mở kệ trao đổi hai chiều. Có thể gửi liên kết hoặc tệp, đẩy ảnh clipboard, lấy nhanh ảnh hoặc tệp mới nhất và chọn nhiều mục để lưu về máy tính. |
| Xem màn hình và phương tiện | Mở **Xem và điều khiển** để bấm, kéo, cuộn và gõ trực tiếp trong cửa sổ Android. Có thể chụp hoặc quay màn hình, mở riêng ứng dụng, nghe âm thanh và dùng camera trên thiết bị hỗ trợ. |
| Điều khiển laptop từ Android | **Điều khiển laptop** mở Phụ kiện Web với bàn rê đa điểm, phím trình chiếu, bút laser và gửi ảnh. |
| Theo dõi điện thoại | Xem pin và dung lượng trống. Trong **Cài đặt**, có thể bật Không làm phiền khi trình chiếu hoặc nhận thông báo Android và gợi ý OTP. |

Với clipboard chung, dùng **Tạm dừng chia sẻ** trước khi sao chép OTP hoặc mật khẩu. Thông báo Windows chỉ báo có thông báo mới dù đã bật theo dõi nội dung để nhận diện OTP. Phụ kiện Web đi qua đường hầm ADB và dùng mã mời một lần. [Quyền riêng tư và dữ liệu lưu cục bộ](SECURITY.md)

Để lấy nhiều mục, mở **Chuyển tệp → Chọn từ điện thoại**. Giữ **Ctrl** hoặc **Shift** để chọn ảnh và tệp tải xuống gần đây, rồi bấm **Lưu vào máy tính** và chọn thư mục đích. Nếu tên đã có, VietDesk lưu bản mới với hậu tố như ` (2)`.

Trong cửa sổ điện thoại, bấm chuột phải để **Quay lại** và bấm nút giữa để về **Màn hình chính**. Cổng mép tạm dừng trong lúc cửa sổ mở và trở về trạng thái trước đó khi đóng. Nếu Redmi hoặc HyperOS hiển thị hình nhưng không nhận chuột hay bàn phím, kiểm tra **Gỡ lỗi USB (Cài đặt bảo mật)** trong Tùy chọn nhà phát triển rồi mở lại cửa sổ. [Hướng dẫn scrcpy](https://github.com/Genymobile/scrcpy/blob/master/FAQ.md#mouse-and-keyboard-do-not-work)

### Phím tắt trên Windows

| Phím | Thao tác |
| --- | --- |
| `F12` | Đưa chuột về laptop |
| `F8` | Gõ và dán tiếng Việt |
| `Ctrl + Alt + C` / `V` | Lấy / gửi văn bản |
| `Ctrl + Alt + S` | Chụp màn hình điện thoại vào clipboard |
| `Ctrl + Alt + P` / `D` | Gửi ảnh clipboard / lấy ảnh mới nhất |
| `Ctrl + Alt + Q` | Khoanh vùng VietQR |
| `Ctrl + Alt + R` | Bắt đầu hoặc dừng quay màn hình điện thoại |

## Tài liệu và kiểm thử

- [Hướng dẫn app Android](android/README.md) giải thích cách build APK, ghép QR, xem hiệu năng và quota, và chuẩn bị driver cho Display 3.
- [Mục lục thiết kế](thiet-ke/) dẫn đến kiến trúc, luồng giao diện và kế hoạch nghiệm thu.
- [Bản mẫu HTML](thiet-ke/vietdesk-prototype.html) dùng dữ liệu mô phỏng để xem và thử các luồng giao diện. Mở tệp trong trình duyệt sau khi tải repo.
- [scrcpy 5.0.1](https://github.com/Genymobile/scrcpy/releases/tag/v5.0.1) cung cấp bộ chạy đã ghim phiên bản. Trình cài kiểm tra SHA-256 khi tải và giải nén gói.

Chạy bộ kiểm thử từ thư mục repo sau khi cài môi trường. Trên Ubuntu, thay đường dẫn Python bằng `.venv/bin/python`.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### Đo hiệu năng trên Windows

Chạy bài đo từ thư mục mã nguồn. Bài đo mở VietDesk với hồ sơ mô phỏng, không kết nối điện thoại và chỉ in số liệu ra màn hình.

```powershell
.\.venv\Scripts\python.exe -m tests.benchmark_ui --idle-seconds 4 --iterations 150
```

Kết quả gồm thời gian dựng cửa sổ Tk, mức CPU khi rảnh, thời gian cập nhật giao diện và thời gian vẽ bản đồ khi thay đổi vị trí điện thoại. Mức CPU tính theo một lõi. Để so sánh giữa hai phiên bản, giữ cùng chiều rộng cửa sổ, chạy ba lần rồi lấy giá trị ở giữa.

Khi cần đo trên điện thoại thật, dùng **Task Manager** để xem CPU và RAM của tiến trình VietDesk và `scrcpy.exe` khi rảnh, khi điều khiển qua mép và khi mở cửa sổ điện thoại. Để đo độ trễ, quay cả thao tác chuột và phản hồi trên màn hình bằng camera có tốc độ khung hình cố định, rồi lấy số khung hình chênh lệch chia cho FPS của camera.
