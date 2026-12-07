# Bàn giao XAUT Data Foundation

Lần nghiệm thu 07-12-2026 chạy tại /workspace/xaut-sna-data-foundation trên nhánh xaut/end-to-end-real-data-acceptance, từ baseline 553bb09ae7b78aeef108feaaf3b11be920da62ec. Cloud đang thực thi mạng restricted. Bản ứng viên gồm mã, kiểm thử và bằng chứng tổng hợp.

**21/24 năng lực có mẫu thật, 20/24 qua pipeline và 13/18 họ có đủ đầu vào nghiệm thu trùng cửa sổ.**

| Cổng | Trạng thái | Bằng chứng và phần còn lại |
|---|---|---|
| G0 · Hợp đồng | PASS | Các ID đóng băng giữ nguyên. Đồng bộ khóa, kiểm hợp đồng và 35 kiểm thử ngoại tuyến đạt. |
| G1 · Khám phá nguồn | PARTIAL | REST và WS XAUT thực, phân trang option hoàn tất. Kiểm riêng trạng thái thanh lý. |
| G2 · Lịch sử | PARTIAL | Bốn ZIP Binance và tệp giao dịch Bybit đã kiểm. USD-M lệch ở bốn phút và L2 lịch sử còn mở. |
| G3 · Thu thập | PARTIAL | Smoke 92.74 giây. Soak giới hạn ở Binance USD-M, elapsed 902.48 giây. |
| G4 · Tái dựng | PARTIAL | 9/9 kết nối có đầu ra replay lặp lại. Bốn chênh lệch volume USD-M còn mở. |
| G5 · Lưu trữ | PASS | SQLite integrity check, đọc Parquet và kiểm lineage đều đạt. Dùng 33256230 / 1073741824 byte. |
| G6 · Độ phủ | PARTIAL | 21/24 năng lực có mẫu thật, 20/24 qua pipeline và 13/18 họ có đủ đầu vào nghiệm thu trùng cửa sổ. |
| G7 · Đánh giá độc lập | NOT_RUN | Chờ đánh giá commit ứng viên. |
| G8 · Vận hành | NOT_RUN | Chờ runtime persistent được phép và bằng chứng 24 giờ. |

## Phần còn mở

- Binance giữ phạm vi một ngày UTC. Cần xác minh nguyên nhân bốn phút USD-M lệch volume. Tardis L2 giữ `BLOCKED_PENDING_HOST_APPROVAL`. Xem [quy trình tích hợp riêng](docs/RECOVERY.md#bàn-giao-riêng-tardis-historical-l2).
- Kết quả thanh lý là SUBSCRIBED_NO_EVENT_OBSERVED. Cửa sổ và payload ghi riêng cho mỗi nguồn.
- Bybit thiếu timestamp tuổi của từng quote và tape đã thấy thuộc strike khác hai sổ được chọn. Derive bổ sung phạm vi một mã. Metadata công cụ định ngày có quote, expiry và settle nhưng chưa xác minh multiplier hoặc thanh khoản của một đường cong.
- Kho /workspace/scratch/xaut-real-acceptance/store chỉ dành cho phiên Cloud hiện hành, ngoài Git. Trình thu thập không quay vòng liên tục. G7/G8 giữ NOT_RUN.

Có thể tái tạo báo cáo JSON bằng uv run --locked python scripts/report_coverage.py. Các CLI backfill, normalize-history, capture, replay và audit nằm trong [hướng dẫn chạy](docs/RECOVERY.md).
[Bằng chứng](EVIDENCE.md) · [Manifest](evidence/real-data-acceptance-2026-12-07.json) · [Độ phủ](evidence/accepted-coverage-2026-12-07.json)
