# Bàn giao XAUT Data Foundation

Lần chạy 07-12-2026 dùng checkout Git tại `/workspace/xaut-sna-data-foundation`, nhánh `xaut/real-data-integration`, commit nền `553bb09ae7b78aeef108feaaf3b11be920da62ec` khớp đầu nhánh remote. Cloud đang thực thi `restricted`, với 13 hostname thị trường trong cấu hình cùng preset quản lý gói. Mọi thời điểm trong chứng từ theo UTC. Các hợp đồng v1 giữ nguyên.

| Cổng | Trạng thái | Bằng chứng và việc còn lại |
|---|---|---|
| G0 · Hợp đồng | PASS | Đồng bộ khóa với Python 3.12.14. 18 họ, 24 năng lực, 14 REST theo hợp đồng. 30/30 kiểm thử ở baseline, 31/31 ở bản sửa. E016. |
| G1 · Khám phá nguồn | PARTIAL | 14 REST chính kết nối đến nguồn. Sáu tuyến WebSocket chính có payload. Xác nhận XAUT Spot/perp, quyền chọn và hợp đồng định ngày được quan sát. Hai kênh thanh lý có ACK và 0 payload. E017–E019, E021. |
| G2 · Lịch sử | PARTIAL | 4 manifest checksum Binance của ngày 2026-12-01 UTC, 100 dòng mẫu giao dịch Bybit. Cần tải và kiểm bốn ZIP, đối chiếu volume và tách kiểm L2 lịch sử. Tardis redirect ra ngoài allowlist. E020. |
| G3 · Thu thập | PARTIAL | Probe có cửa sổ 60 giây và khung thật. Chờ smoke lưu raw 60–120 giây rồi soak 15 phút theo giới hạn được duyệt. E017, E021. |
| G4 · Tái dựng | PARTIAL | Fixture kiểm nối sequence, gap, resync và replay xác định. Đã nhận snapshot/delta thật. Chưa chạy phát lại thật để đo gap, sổ chéo, trạng thái hợp lệ hoặc đối chiếu giao dịch/nến. E013–E014, E017–E018. |
| G5 · Lưu trữ | PARTIAL | SQLite, gzip, Parquet và truy vấn DuckDB đạt trên fixture. Chưa chạy trên raw hoặc Parquet thị trường thật. E010–E011, E013, E016. |
| G6 · Độ phủ | PARTIAL | 20/24 năng lực có mẫu nguồn, 8/18 họ có đầu vào trùng cửa sổ trong phạm vi probe. Nghiệm thu qua pipeline thực tế 0/24, 0/18. E017–E021. |
| G7 · Đánh giá độc lập | NOT_RUN | Chưa có commit ứng viên đóng băng và báo cáo kiểm tra độc lập. [Prompt đánh giá](prompts/INDEPENDENT_REVIEW_PROMPT.md). |
| G8 · Vận hành | NOT_RUN | Chưa có runtime persistent được phép và bằng chứng 24 giờ về uptime, gap, dung lượng và sổ hợp lệ. |

## Tiếp tục nghiệm thu

Đang chờ phê duyệt kho tạm `/workspace/scratch/xaut-real-acceptance/store` ngoài Git, giới hạn 1 GiB trong phiên Cloud và chỉ dùng dữ liệu được nhà cung cấp cho phép. Sau khi có quyền, dùng lại [lệnh có sẵn](docs/RECOVERY.md) để khám phá metadata, lấy bốn archive Binance ngày 2026-12-01 UTC, xuất Parquet, đối chiếu volume qua DuckDB rồi thu và phát lại WS thật theo scope nhỏ. Xác minh tài liệu đơn vị và timestamp riêng cho Spot, USD-M và Bybit. Derive đã có dữ liệu thật qua API v3, hiện chưa có adapter chuẩn hóa trong repo.

Để kiểm mẫu Tardis cần hostname đích được quản trị viên duyệt. Bản ghi chỉ lưu hostname redirect và không giữ URL có chữ ký. Phạm vi dữ liệu các kênh thanh lý, chất lượng replay L2, lịch sử đầy đủ, và Parquet/DuckDB thực tế còn mở.

[Bằng chứng](EVIDENCE.md) · [Độ phủ](COVERAGE.md) · [Hướng dẫn chạy](docs/RECOVERY.md)
