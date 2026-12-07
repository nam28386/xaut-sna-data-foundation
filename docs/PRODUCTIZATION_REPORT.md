# Nghiệm thu ứng viên đóng gói Observatory

Đây là hồ sơ ứng viên trên nhánh `xaut/sna-observatory-release-candidate`. Revision mã thực chạy là `85547624a99b3052eb4fc748a9bd06a2f207226e`. Phần bằng chứng và ảnh fixture được bổ sung ở commit bàn giao. Manifest giữ checksum hợp đồng, kết quả kiểm và tham chiếu SHA giao hàng.

| Hạng mục | Trạng thái | Kết quả thực chạy |
| --- | --- | --- |
| Linux x86_64 | PASS | Checkout mới trong đường dẫn chứa khoảng trắng. Python 3.12.14, uv 0.13.9, cài khóa exit 0. |
| Windows qua WSL2 | Chưa chạy | Launcher PowerShell và quy trình trên filesystem Linux. Tầng lưu trữ native Windows trả lỗi unsupported. |
| Hợp đồng và hồi quy | PASS | 18 đặc tả họ, 24 năng lực, 14 kiểm tra REST theo hợp đồng. 85/85 test offline, exit 0. |
| Root, catalog và quota | PASS | Remap manifest nguồn giữ nguyên SHA, kiểm đường dẫn và lineage, kho dùng chung quota hợp tác 1 GiB. |
| Bootstrap và capture | Sẵn quy trình | Kế hoạch 30 ngày không vừa dung lượng với giả định 32 MiB/ngày. Acquisition V2 nhận lệnh hữu hạn và dùng lại nguồn đã giữ. |
| Replay lịch sử | PASS trong mẫu | Dùng lại archive Binance và Bybit đã có, tape aggregate, individual và as-reported riêng, đối chiếu cửa sổ Binance với run cả ngày. |
| Dữ liệu Bybit và Derive | PARTIAL | Bybit trade archive đi qua replay riêng. Context Bybit và Derive được chọn theo venue, sản phẩm và session. Derive native live tape còn thiếu parser đã xác minh. |
| Tardis L2 | BLOCKED_PENDING_HOST_APPROVAL | CSV tổng hợp tái dựng hai frame hai phía và một khoảng chất lượng. Mẫu thật chờ cấp host Wasabi, liên tục sequence native chưa được chứng minh. |
| Nhóm đo và case | PARTIAL | 12 nhóm có dòng trong run thật, M12 còn thiếu. 16/18 họ có case ứng viên. F08/F09 abstain vì thiếu các bằng chứng đầu vào bắt buộc. |
| Terminal | PASS trong mẫu | Chromium qua loopback, 12 workspace ở cả hai chế độ, diagnostics 18 họ, cursor, tải JSON/Markdown, đổi dataset với hai fixture và viewport 390 px. |
| CI offline | TEMPLATE_NOT_RUN | Template thủ công nằm ngoài thư mục workflow đang hoạt động. |
| Nghiệm thu độc lập, thực nghiệm, 24 giờ | NOT_RUN | Cần các lượt kiểm riêng với quyền tương ứng. |

## Replay và chẩn đoán

Dataset thật từ kho được cấp quyền tạo 47.898 dòng đo, 10.720 trạng thái, 183.096 đánh giá, 4.455 case ứng viên và 20.713 dòng chuyển tiếp episode. Tổng gồm 450 scope, kể cả context từng option. Số case thay đổi theo tập scope mới và cấu hình luật được giữ nguyên. Ở F04, F06, F11 và F16, tỷ lệ kích hoạt trên anchor đủ điều kiện lần lượt là 2.071/2.603, 3.739/3.996, 726/872 và 2.713/3.994. Diagnostics cung cấp số episode, duration, trùng nhãn, phụ thuộc cha–con, chất lượng, censoring và kết quả sau cursor ở phần hồi cứu. Các case dùng để quan sát, có thể phụ thuộc cùng episode.

Archive Binance USD-M ngày 1/12/2026 có 114.770 individual executions với CHECKSUM provider. Tape này tạo 10.677 dòng đo, 3.696 trạng thái và 1.746 case ứng viên khi chạy cùng scope nến Spot. Bybit perpetual as-reported cho 1.433 dòng đo và 1.439 trạng thái, chưa có case đủ điều kiện trong phạm vi tape. Cửa sổ 02:00–03:00 UTC trên Binance USD-M cho cùng 302 dòng đo, 81 trạng thái và 1.218 đánh giá như run ngày đầy đủ khi lọc theo `anchor_ns` và bỏ timestamp xử lý.

Dung lượng logic kho tăng từ 150.998.428 lên 190.841.483 byte trong các lượt kiểm, còn 882.900.341 byte theo quota hợp tác. Ước tính backfill 30 ngày là 1.006.632.960 byte bổ sung. Availability phải xác minh theo ngày với provider khi có quyền. Hai manifest SQLite nguồn vẫn giữ checksum đã công bố.

## Cổng đánh giá

| Cổng | Trạng thái |
| --- | --- |
| Foundation G0 | PASS |
| Foundation G1, G2, G3, G4, G5, G6 | PARTIAL |
| Foundation G7, G8 | NOT_RUN |
| Observatory O0, O2, O3, O4 | PASS trong phạm vi nghiệm thu |
| Observatory O1 | PARTIAL |
| Observatory O5, O6 | NOT_RUN |

Foundation V2 giữ số đã đóng băng gồm 21/24 mẫu xác minh, 20/24 qua pipeline và 16/18 họ có dữ liệu chồng lấp. Các số đó có tiêu chí riêng với số họ sinh case trong Observatory. G7 và O6 đợi reviewer riêng, G8 đợi quyền và bằng chứng vận hành 24 giờ, O5 đợi đánh giá thực nghiệm hợp lệ.

## Bằng chứng và vận hành

- Cài đặt, nhập dữ liệu thật và kiểm sức khỏe lưu trữ. [Cài đặt](INSTALLATION.md) · [Bootstrap](DATA_BOOTSTRAP.md) · [Runbook](OPERATIONS.md)
- Kết quả theo máy, checksum và số hàng. [Manifest](../evidence/productization-v1.json)
- Ảnh Chromium chỉ từ fixture. [Tổng quan](images/observatory-release-fixture.png) · [Chẩn đoán](images/observatory-release-diagnostics-fixture.png)
- Xác minh release và kiểm độc lập. [Checklist](RELEASE_CHECKLIST.md) · [Prompt bàn giao](../prompts/INDEPENDENT_RELEASE_REVIEW.md)
