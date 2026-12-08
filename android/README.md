# VietDesk trên Android

App đồng hành chạy trên Android 11 trở lên và nhận dữ liệu từ VietDesk trên Windows qua đường hầm ADB của điện thoại đã ghép.

## Build và ghép nối

1. Cài JDK 17 trở lên và Android SDK Platform 35 trên máy build. Từ thư mục `android`, chạy `.\gradlew.bat assembleDebug` trên Windows. APK nằm ở `app/build/outputs/apk/debug/app-debug.apk`.
2. Cài APK lên Android. Với cáp USB, bật **Gỡ lỗi USB**, cấp quyền khi Android hỏi, rồi dùng **Đã ghép / USB → Nhận máy đang kết nối** trong VietDesk. Với Wi‑Fi, bật **Gỡ lỗi không dây** trên Android. Bảng hiệu năng dùng lại kết nối Wi‑Fi đã cấp quyền và mở phần ghép máy nếu chưa thấy kết nối.
3. Trên Windows, mở **Dùng nhanh → Bảng hiệu năng**. Trên Android, bấm **Quét QR**, cấp quyền camera khi được hỏi rồi đưa mã trên laptop vào khung quét. Mã mời dùng một lần.
4. Trong thẻ **Thiết bị** của VietDesk, chọn **Tự kết nối lại** theo từng điện thoại. Có thể bật thêm **Ưu tiên USB**. Sau khi laptop thức dậy hoặc ADB rớt, VietDesk thử nối lại hồ sơ vừa mất kết nối. **Ngắt kết nối** hủy các lần thử còn chờ.

Trong app Android, **Bố cục** đổi thứ tự và chọn các ô. Bảng lấy mẫu CPU, RAM, ổ đĩa và mạng khoảng mỗi giây. GPU NVIDIA, VRAM và nhiệt độ GPU dùng `nvidia-smi` nếu có. Nhiệt độ ổ đĩa đọc từ các bộ đếm lưu trữ Windows hoặc LibreHardwareMonitor nếu nhà sản xuất cung cấp. Nhiệt độ CPU dùng cảm biến package/die từ LibreHardwareMonitor khi ứng dụng đó đang chạy và namespace WMI `root\LibreHardwareMonitor` khả dụng. Nếu có nhiều cảm biến cùng loại, bảng hiện nhiệt độ cao nhất đọc được. Các ô báo **Chưa có dữ liệu** khi nguồn không trả số đo.

Biểu đồ nhiệt độ giữ một phút số đo gần nhất trong phiên. Mỗi vòng quota hiện tỷ lệ còn lại thấp nhất trong các khung hiện có của agent. Chạm vào thẻ để xem tất cả các khung và giờ làm mới. Bấm **Xem giao diện mẫu** khi chưa ghép để thử bố cục với dữ liệu minh họa.

## Quota coding agent

Trong cửa sổ **Bảng hiệu năng** trên Windows, chọn từng dịch vụ muốn chia sẻ. Sau khi ghép, bấm **Xong · Ẩn cửa sổ** hoặc nút **×** để thu gọn và tiếp tục gửi số liệu. Mở lại từ **Dùng nhanh → Bảng hiệu năng** hoặc menu biểu tượng VietDesk ở khay hệ thống. Bấm **Dừng chia sẻ** để thu hồi phiên. Có thể bấm **Làm mới quota** trong cửa sổ này. Trên Android, mục **Cảnh báo quota** đặt ngưỡng cảnh báo khi app đang mở.

| Dịch vụ | Chuẩn bị nguồn quota trên Windows |
| --- | --- |
| Claude Code | Chuyển JSON của status line đến `python -m vietdesk.agent_quota claude` từ môi trường VietDesk. Lấy số liệu sau khi phiên Claude Code nhận phản hồi đầu tiên. [Hướng dẫn status line](https://code.claude.com/docs/en/statusline) |
| Codex trong VS Code | Đặt Codex CLI trong `PATH` và đăng nhập cùng tài khoản, workspace đang dùng ở VS Code. VietDesk dùng `account/rateLimits/read` từ Codex App Server cục bộ. [Tài liệu App Server](https://learn.chatgpt.com/docs/app-server) |
| Antigravity | Chuyển JSON của status line đến `python -m vietdesk.agent_quota antigravity` từ môi trường VietDesk. Dùng Antigravity CLI đăng nhập cùng tài khoản đang dùng trong IDE. [Hướng dẫn status line](https://antigravity.google/docs/cli/statusline/) |

Hai lệnh status line nhận JSON qua stdin. Nếu đang dùng script status line riêng, thêm các lệnh này như một nhánh nhận cùng JSON để giữ phần hiển thị hiện tại. Dùng đường dẫn tuyệt đối tới Python của VietDesk và chạy từ thư mục repo hoặc thư mục cài đặt. Mẫu thời gian, tỷ lệ và nhóm quota được giữ cục bộ ngoài Git. Tài khoản và khóa xác thực do từng công cụ quản lý trên Windows.

## Display 3 thử nghiệm

Chế độ này dùng driver Windows được cài riêng, với giao thức **virtual-display-rs v0.3.1**, và bản FFmpeg có `gdigrab` cùng `libx264` trong `PATH`. Xem gói và hướng dẫn cài/gỡ của dự án driver. [Gói virtual-display-rs v0.3.1](https://github.com/MolotovCherry/virtual-display-rs/releases/tag/v0.3.1)

1. Sau khi ghép app, bấm **Bật Display 3** trong Bảng hiệu năng trên Windows. Windows tạo thêm màn hình 1280×720. Trong **System → Display**, chọn **Extend** và kéo màn hình ảo tới vị trí mong muốn.
2. Bấm **Màn hình mở rộng** trên Android để xem. Có thể bật thanh số liệu trong bảng theo dõi trước khi chuyển chế độ.
3. Bấm **Ngắt Display 3** trên Windows khi dùng xong. VietDesk gỡ màn hình ảo và Windows sắp xếp lại cửa sổ.

Luồng gửi H.264 720p/30 FPS. Sau khi đang xem, VietDesk cho tối đa 15 giây thử nối lại trước khi gỡ màn hình ảo. Bản APK debug đã build được. Driver, độ trễ truyền hình và vị trí cửa sổ cần được nghiệm thu trên cấu hình Windows có driver và hai màn hình đang hoạt động.
