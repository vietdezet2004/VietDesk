# Thiết kế VietDesk cho Windows và Android

Bản thiết kế này cập nhật hành vi chuyển chuột và clipboard cho giai đoạn Windows. Điện thoại vẫn hiển thị ứng dụng Android trên màn hình của nó. Laptop dùng chuột và bàn phím qua Wi-Fi trên phiên ADB đã ghép, với scrcpy ở chế độ chỉ điều khiển. Phạm vi này dùng Android hiện có, giữ dữ liệu trong mạng nội bộ và ưu tiên kiểm thử với Redmi K70 Pro. Các khả năng ghi ở đây cần được xác nhận trên thiết bị thật.

## 1. Những điểm cần sửa trước

| Điểm vướng | Hướng thiết kế |
| --- | --- |
| Kết nối Wi-Fi treo có thể giữ chuột và bàn phím ở Android. Socket hiện chờ vô hạn sau bắt tay, còn gửi điều khiển dùng `sendall`. | Tách việc trả chuột và bàn phím về Windows khỏi luồng mạng. Đặt thời hạn cho thao tác nhập ra mạng và kiểm tra sức khỏe phiên kể cả khi đang rảnh. Khi mất phiên, trả đầu vào cục bộ ngay khi phát hiện và bỏ các thao tác đang chờ. Khi kết nối lại, Windows giữ quyền điều khiển cho tới lần chuyển tiếp theo. |
| Rê chuột vào góc đóng cửa sổ hoặc kéo ứng dụng tới mép có thể chuyển nhầm. | Chỉ dùng đoạn giữa của mép đã chọn trên một màn hình Windows cụ thể. Đợi khoảng 160 ms làm giá trị thử ban đầu. Bỏ qua khi đang giữ nút chuột, kéo cửa sổ hoặc khi người dùng khóa cổng mép. Kiểm tra với nhiều màn hình và mức DPI khác nhau. |
| Chuột UHID hiện gửi chuyển động tương đối nên VietDesk chưa biết chính xác lúc con trỏ chạm mép thật bên Android. | Lắc ngang khi đang điều khiển Android và đã nhả nút chuột để quay về mà không cần bấm phím. F12 xử lý cục bộ để luôn có đường quay về. Cử chỉ đẩy qua mép Android chỉ đưa vào thiết kế triển khai khi có nguồn vị trí con trỏ đáng tin cậy. |
| Cổng ADB có thể đổi sau khi bật lại gỡ lỗi không dây. | Dùng GUID đã lưu và mDNS để tìm lại điện thoại đã ghép. Nếu chưa nhận ra thiết bị, hiện trạng thái và cách kết nối thủ công. Cần xác nhận trước khi chọn một điện thoại khác, kể cả cùng tên hoặc mẫu. |
| Thiết kế cũ yêu cầu bấm nút để gửi hoặc lấy clipboard. | Cho phép bật Clipboard chung một lần cho điện thoại được chọn. Sau đó lệnh Copy thông thường trên một bên cập nhật văn bản bên kia trong phiên. |

## 2. Clipboard chung hai chiều

### Trải nghiệm

- Sau khi nhận đúng điện thoại, người dùng bật **Clipboard chung** một lần. Có thể lưu lựa chọn theo điện thoại. Cửa sổ VietDesk và HUD hiển thị khi chia sẻ đang bật, tạm dừng hay mất kết nối.
- Sao chép văn bản bằng Ctrl+C trên Windows hoặc **Sao chép** trong ứng dụng Android. Bên còn lại nhận văn bản để người dùng tự dán. Chia sẻ vẫn hoạt động khi đã đưa chuột về laptop hoặc tạm khóa cổng mép.
- Khi bắt đầu hoặc nối lại phiên, giữ clipboard sẵn có của mỗi máy và đồng bộ từ thao tác sao chép tiếp theo. Không phát lại nội dung đã sao chép trong lúc mất kết nối. Phạm vi giai đoạn đầu là văn bản Unicode, có dấu tiếng Việt và xuống dòng.
- Có công tắc tạm dừng riêng để xử lý mật khẩu, mã OTP hoặc nội dung công việc nhạy cảm. VietDesk chỉ truyền qua phiên đã ghép, không ghi nội dung vào log, file, lịch sử riêng hoặc dịch vụ đám mây. Tôn trọng dấu loại trừ lịch sử và đám mây của Windows khi có, đồng thời gắn các dấu đó cho văn bản nhận từ điện thoại trên Windows. Các ứng dụng có thể cung cấp clipboard mà không kèm dấu riêng tư và giao thức scrcpy hiện chuyển văn bản, nên không thể cam kết tự nhận diện mọi mật khẩu, OTP hay ngăn tính năng lưu clipboard của hệ điều hành ngoài VietDesk.

### Xử lý đồng bộ

1. Windows nghe `WM_CLIPBOARDUPDATE`, đọc Unicode ngoài luồng đầu vào và dùng số thứ tự clipboard để phân biệt lần sao chép mới với lần VietDesk vừa ghi. Khi clipboard đang bị ứng dụng khác giữ, thử lại trong thời hạn ngắn và bỏ yêu cầu nếu đã có dữ liệu mới hơn.
2. Android gửi thay đổi qua cơ chế tự đồng bộ của scrcpy. VietDesk tiếp nhận sự kiện clipboard từ thiết bị, theo dõi bản cập nhật của chính mình và loại phản hồi lặp trong phiên. Xử lý cả cập nhật tự động và thao tác theo yêu cầu theo cấu hình tương ứng, vì đường GET của scrcpy 5.0.1 hoạt động khác khi bật tự đồng bộ. ACK của lệnh ghi chỉ xác nhận lệnh được xử lý, nên giao diện không dùng ACK để tuyên bố đã dán thành công.
3. Điều phối cập nhật hai phía tại Windows. Nếu cả hai sao chép gần như đồng thời, hai máy hội tụ theo thứ tự VietDesk chấp nhận thay đổi. Sau khi mất kết nối, loại các yêu cầu thuộc phiên cũ. Đặt giới hạn kích thước theo giao thức và thử nội dung dài trong kiểm thử.
4. `clipboard_autosync` được đặt lúc khởi chạy scrcpy. Khi bật hoặc tạm dừng chia sẻ, cấu hình lại phiên điều khiển theo chế độ mới và giữ chuột ở Windows trong thời gian chuyển. Khi tạm dừng, phải ngừng nhận nội dung từ Android và ngừng gửi từ Windows. Đo độ gián đoạn trên Redmi để xác định cách hiển thị trạng thái. Tránh giữ dữ liệu xếp hàng trong RAM nếu đã ngừng chia sẻ.

## 3. Chức năng tiện dụng đề xuất

| Chức năng | Hành vi |
| --- | --- |
| **Khóa chuột ở laptop** | Tạm ngừng chuyển qua mép khi kéo cửa sổ, chơi game hoặc làm việc ở vùng sát cạnh. Clipboard chung có trạng thái riêng. |
| **Thử cổng mép** | Báo tại chỗ khi con trỏ đi vào đúng đoạn mép, giúp chọn màn hình và cạnh trước khi điều khiển thật. |
| **Nhớ bố trí theo điện thoại** | Lưu màn hình, mép chuyển và lựa chọn clipboard của thiết bị đã xác nhận. Nếu màn hình ngoài bị tháo, tạm ngừng cổng đó đến khi xác định lại bố trí. |
| **Trạng thái kết nối rõ ràng** | Phân biệt *Đã ghép*, *Đã kết nối* và *Đang điều khiển Android*. Nếu ghép thành công nhưng chưa mở được phiên, chỉ rõ bước còn thiếu ngay trong cửa sổ. |
| **Menu ở khay hệ thống** | Truy cập khóa cổng mép, tạm dừng clipboard và ngắt kết nối khi cửa sổ đã thu nhỏ. Có thể bổ sung sau khi kiểm chứng các luồng cốt lõi. |

## 4. Kiểm tra trước khi chốt triển khai

- Ngắt Wi-Fi lúc đang giữ phím, rê chuột hoặc kéo. Windows lấy lại điều khiển, trạng thái nút được giải phóng và kết nối lại chỉ đưa phiên về trạng thái sẵn sàng. Thử cả lúc không có thao tác mạng.
- Kiểm tra hai chiều clipboard với tiếng Việt, xuống dòng, sao chép liên tiếp, hai bên sao chép gần đồng thời, tạm dừng, đổi thiết bị và nối lại. Kiểm tra riêng những ứng dụng thường dùng trên HyperOS như Zalo và Messenger.
- Kiểm tra cổng mép và HUD khi VietDesk thu nhỏ, khi Windows có hai màn hình với DPI khác nhau, khi đổi màn hình chính và khi rê chuột tới nút đóng cửa sổ. HUD chỉ hiển thị trạng thái, không lấy tiêu điểm hay chặn click.
- Ưu tiên sửa đường trả điều khiển, nhận lại đúng điện thoại và clipboard chung. Đo độ trễ chuyển chuột, độ trễ clipboard và RAM lúc rảnh lẫn khi thao tác trên Windows trước khi đặt ngưỡng. Chụp màn hình, OCR và Web Companion là các đề xuất sau giai đoạn này. Luồng camera của Web Companion cần được kiểm tra theo yêu cầu secure context của trình duyệt trước khi đưa vào thiết kế triển khai.

## Tài liệu đối chiếu

- [Mã phiên điều khiển VietDesk](../vietdesk/session.py) · [Điều khiển đầu vào Windows](../vietdesk/win_input.py) · [Kết nối ADB](../vietdesk/adb.py)
- [Thông báo thay đổi clipboard trên Windows](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-addclipboardformatlistener) · [Dấu bảo vệ clipboard trên Windows](https://learn.microsoft.com/windows/win32/dataxchg/clipboard-formats#cloud-clipboard-and-clipboard-history-formats)
- [Clipboard trong scrcpy 5.0.1](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/control.md#copy-paste) · [Mã xử lý lệnh scrcpy 5.0.1](https://github.com/Genymobile/scrcpy/blob/v5.0.1/server/src/main/java/com/genymobile/scrcpy/control/Controller.java)
- [Yêu cầu secure context khi truy cập camera](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia#privacy_and_security)
