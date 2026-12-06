# Quy tắc bảo vệ dữ liệu VietDesk

- Giữ thông tin nhận dạng thiết bị, clipboard, OTP, nội dung thông báo, tệp, ảnh, video và chìa khóa ghép nối ngoài Git. Dùng dữ liệu giả lập cho fixture, ảnh chụp và ví dụ.
- Chỉ bắt đầu truy cập dữ liệu sau thao tác hoặc lựa chọn rõ ràng của người dùng. Clipboard tự động, đọc thông báo và Phụ kiện Web mặc định tắt. Mọi thay đổi phải giữ được tác dụng của nút tạm dừng và thu hồi phiên.
- Giữ luồng liên thiết bị trong kết nối nội bộ. Phụ kiện Web chỉ lắng nghe loopback, dùng đường hầm của điện thoại đang ghép và xác thực lời mời ngắn hạn.
- Chỉ lưu trường cấu hình cần thiết theo danh sách cho phép. Log và thông báo chỉ chứa trạng thái đã rút gọn. Giữ mã ghép, mã mời, nội dung clipboard và thông báo ngoài log, stdout và dữ liệu chẩn đoán.
- Trước khi commit, rà diff và các tệp mới để phát hiện dữ liệu thật. Khi sửa luồng clipboard, thông báo hoặc phiên Web, kiểm tra cả hành vi mặc định, quyền truy cập và trường hợp tắt tính năng giữa chừng.

Xem [quyền riêng tư và cách báo cáo](SECURITY.md) để biết phạm vi dữ liệu được xử lý và lưu giữ.
