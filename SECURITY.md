# An toàn và quyền riêng tư

VietDesk điều khiển điện thoại qua ADB và scrcpy trên mạng nội bộ. Phụ kiện Web chỉ mở khi người dùng bật, lắng nghe ở loopback và truy cập qua đường hầm của điện thoại đang ghép. Mã mời dùng một lần. Đóng cửa sổ Phụ kiện Web hoặc ngắt phiên điều khiển sẽ thu hồi quyền truy cập.

| Dữ liệu | Cách xử lý |
| --- | --- |
| Hồ sơ thiết bị | Cấu hình cục bộ lưu tên máy, định danh ghép ADB, địa chỉ kết nối gần nhất, vị trí điện thoại và lựa chọn tính năng. Windows lưu tại `%LOCALAPPDATA%\VietDesk\settings.json`. Ubuntu dùng `$XDG_CONFIG_HOME/vietdesk/settings.json` hoặc `~/.config/vietdesk/settings.json`. |
| Clipboard | Chia sẻ tự động chỉ bật sau khi người dùng chọn cho thiết bị đó. Có thể tạm dừng ngay cả ở chế độ thủ công. Khi gửi từ Windows, VietDesk bỏ qua mục có dấu riêng tư của hệ điều hành. Khi ghi clipboard Windows, VietDesk đặt dấu loại trừ lịch sử và đồng bộ đám mây trước khi công bố nội dung. |
| Thông báo và OTP | Sau khi bật, VietDesk đọc thông báo qua ADB để phát hiện thông báo mới và mã OTP trong bộ nhớ. Windows chỉ hiện thông báo chung. Mã OTP có thể chép trong 45 giây. VietDesk dọn mục OTP đã chép sau 45 giây hoặc khi tắt tính năng, ngắt phiên hay thoát ứng dụng, nếu clipboard vẫn là mục đó và có thể mở được. |
| Tệp, ảnh và bản ghi | Tác vụ do người dùng thực hiện có thể lưu tại `Downloads/VietDesk`, `Pictures/VietDesk`, `Videos/VietDesk`, thư mục người dùng chọn trên Windows hoặc thư mục đích trên Android. Việc đồng bộ các thư mục này do cài đặt hệ điều hành và dịch vụ lưu trữ của người dùng quyết định. |
| Bảng hiệu năng và Display 3 | Sau khi người dùng bật, số liệu và quota đã chọn đi qua đường hầm loopback của điện thoại đã ghép. Chia sẻ hình cần thao tác **Bật Display 3** và chỉ ghi nhận khung hình của màn hình ảo trong phiên. Mã mời dùng một lần. Nút **Dừng chia sẻ** thu hồi quyền xem. |

## Chia sẻ lỗi

Gửi báo cáo riêng cho người quản lý dự án khi phát hiện lỗi có thể làm lộ dữ liệu. Dùng tình huống tái hiện bằng dữ liệu giả và đính kèm phiên bản, nền tảng, bước thao tác. Che tên tài khoản, địa chỉ thiết bị, đường dẫn cá nhân và mọi mã hoặc nội dung riêng tư trước khi gửi.
