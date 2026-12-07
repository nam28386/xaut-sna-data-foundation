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
- Bản ghi chính sách đang thực thi và bản ghi thử proxy phải theo phiên. Một lần thử lại theo yêu cầu đủ chứng minh chặn vẫn tồn tại; đừng tiếp tục mở các tuyến cùng host.
- Giữ đủ các mức giá đã quan sát và các delta có lineage. Kiểm tra độ sâu, snapshot race và reconnect với fixture, rồi xác nhận lại phạm vi quan sát bằng nguồn thật.
- Chỉ đối chiếu nến và tape trên cùng phiên bản instrument, cùng đơn vị và cùng UTC minute. Một aggTrade có thể đại diện cho nhiều giao dịch lẻ.
- Khám phá quyền chọn theo trang và chỉ mở ticker/L25 khi symbol đang giao dịch và metadata còn mới. Ghi trade tape theo underlying dưới dạng thô, sau đó lọc theo mã giao dịch thật.
- Bybit Option gửi ACK `COMMAND_RESP` với danh sách `successTopics`. So đối chiếu từng topic yêu cầu và gửi heartbeat ứng dụng như trình thu thập hiện có.
- Đích redirect của tệp mẫu có thể nằm ngoài allowlist dù metadata và endpoint ban đầu truy cập được. Chỉ ghi hostname đích, không lưu URL có chữ ký.
- Khi Bybit Option trả pong ứng dụng mà client vẫn tự ngắt, đối chiếu mã đóng và ping giao thức. Thử đối chứng với heartbeat ứng dụng trên riêng tuyến này trước khi đổi cài đặt capture.
- Hạn chế một tiến trình ghi vào namespace SQLite khi capture sống đang chạy. Trong tiến trình, dùng `collect-streams` để thu các topic đồng thời và giữ cửa sổ chung.
- Giữ chênh lệch volume ở phút native. Hai chênh lệch bằng nhau và ngược dấu ở hai phút liền kề chỉ mô tả hình thái sai khác.
- Chỉ ghép thời gian của dữ liệu qua các cửa sổ có cùng cơ sở đồng hồ và phạm vi instrument đã xác minh. Dùng as-of theo đồng hồ nhận cho BBO hai sàn và giữ giới hạn của phép ghép.
- Bybit Option dùng trường giá/lượng/IV khác nhau giữa ticker WebSocket và REST. Giữ tuổi riêng của quote là null nếu chỉ có thời gian xuất bản.

- Đối chiếu aggTrade và execution theo ID gốc trước khi kết luận mất volume. Nhóm gộp băng qua biên M1 có thể tạo hai sai khác trái dấu đúng bằng lượng execution ở phút kế tiếp.
- Thứ tự dựng lại theo update ID có thể khác thứ tự nhận các nguồn đầu vào. Giữ timestamp nhận gốc và dùng mốc đủ đầu vào riêng khi kiểm causal/as-of.
- Quote ticker, timestamp matching engine và trạng thái book quan sát gần nhau là ba loại bằng chứng khác nhau. Tuổi quote native vắng mặt phải giữ null.
- Độ phủ họ theo điểm neo dùng khả năng tương thích công cụ, clock, bar đã đóng trước neo và ngưỡng độ mới book. Một tập điểm neo đạt là mẫu kỹ thuật, chưa đủ lịch sử cho nghiên cứu hành vi.

## Remediation V2

- Kiểm SHA trước khi đọc artifact, sau đó đối chiếu schema, identity, raw ref, vai trò và cửa sổ theo loại dữ liệu. Phân biệt tái lập claim với kiểm artifact. Một tỷ lệ coverage giữ nguyên vẫn có thể chứa ít quan sát được chấp nhận hơn.
- Giữ trạng thái sequence, tính đủ điều kiện BBO và quality interval theo epoch. Snapshot REST ghép vào epoch WS tương ứng và không làm input-ready lùi. Mốc input-ready của level không xác định tuổi resting quote.
- File publish và SQLite commit có biên crash riêng. Quarantine giữ dấu vết cho file chưa commit, staging dở và catalog sai. Khóa và ngân sách chung cần áp trước khi staging, kể cả dự phòng journal.
- Tách kết quả test của tác nhân triển khai khỏi G7 độc lập. Giữ capture 24 giờ và dữ liệu tùy chọn theo đúng quyền và trạng thái bằng chứng.

## Observatory V1

- Bảo toàn semantics clock khi chuyển từ Foundation sang state. Archive mô phỏng trên event/close time. Quote live chọn lùi theo epoch và freshness, không lấy dữ liệu tương lai để khẳng định trạng thái hiện tại.
- Lưu NOW riêng với đường giá sau neo và trạng thái kết thúc. Truy vấn tương tự chuẩn hóa bằng tập mốc trước neo và tách cùng scope/scale. Số ứng viên của quy tắc thử nghiệm không đo hiệu quả thực nghiệm.
- Báo thiếu dữ liệu ngay tại từng nhóm và từng họ. Historical L2, dữ liệu quyền chọn thực sự đồng thời và external reference có thể giới hạn một tính năng mà các lớp offline khác vẫn chạy.

## Đóng gói Observatory

- Chọn dataset theo catalog bất biến và remap root bằng đường dẫn con đã xác minh. Giữ checksum các manifest lịch sử để kiểm được bản sao.
- So replay theo `anchor_ns`. Timestamp sự kiện gốc và thời điểm một quan sát xuất hiện trên đồng hồ replay có vai trò khác nhau.
- Lưu censoring cuối run trong phần kết quả hồi cứu. Kiểm prefix bằng cách append dữ liệu và đối chiếu NOW cùng các chuyển tiếp ở cùng cursor.

## Bàn giao IDE

- Dùng index trạng thái ngắn trỏ vào manifest đã có. Đối chiếu SHA giao hàng bằng Git tag, remote và PR để giữ manifest độc lập với commit chứa nó.
- Phục hồi archive qua hash nguồn và metadata; capture mới có clocks và lineage riêng. Kiểm quyền chuyển kho trước khi coi dữ liệu live gốc là khả dụng tại IDE.
