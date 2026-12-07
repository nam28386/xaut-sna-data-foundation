# Bài học

- Tách lỗi proxy `CONNECT 403` khỏi mã HTTP của máy chủ nguồn. Ghi đúng URL, thời gian và tầng trả lỗi, rồi dừng trên tên miền bị chặn.
- Tách nháp quyền mạng đã lưu khỏi chính sách đang áp dụng trên máy. Xác nhận sau khi cài đặt được áp dụng trước khi gửi lại yêu cầu.
- Tài liệu, phản hồi mẫu, HTTP 200 và ACK WebSocket chỉ có giá trị cho phần chúng chứng minh. Một REST snapshot chỉ mô tả thời điểm lấy mẫu. Xác minh từng channel và từng mã sau khi nhận payload.
- Kết quả fixture tổng hợp chỉ xác nhận hành vi mã. Độ phủ, thanh khoản và lịch sử cần bằng chứng nguồn trong khoảng thời gian cụ thể.
- Dùng đúng mã XAUT và giữ đơn vị rủi ro, đồng hồ, lịch sử metadata của từng sản phẩm. L2 công khai chỉ hiển thị mức giá tổng hợp. OI và Greeks không xác định vị thế riêng của dealer.
- Kiểm commit và vị trí tệp thực tế sau khi đồng bộ. Đổi đường dẫn mà không sửa nội dung hợp đồng giúp giữ nguyên khả năng đối chiếu.
- Phiên Cloud và CI có giới hạn thời gian. Việc thu thập dài hạn cần quyền sử dụng dữ liệu, dung lượng và vòng đời vận hành riêng.
- Xác nhận commit đầu nhánh trên GitHub sau khi push. Giữ nhánh đó làm điểm phục hồi cho phiên Cloud mới.
- Ghi checksum riêng cho archive tải về, gzip chunk và kết quả phát lại. Mã băm cùng fixture chứng minh khả năng tái lập của mã trong điều kiện kiểm thử.
- Nối REST snapshot và WebSocket bằng quy tắc sequence của venue. Giữ hai kết nối và đồng hồ riêng. Phát lại trật tự native không xác nhận lúc thị trường có thể quan sát được.
- Giá và lượng dạng Decimal cần giữ nguyên độ chính xác. Native ID chỉ duy nhất trong phạm vi được tài liệu hóa. Không gộp aggregate tape với individual tape.
