# Bàn giao XAUT Data Foundation

Nhánh `xaut/phase-0-1` đã xuất bản lên GitHub, dựa trên `main` tại `a221579` và giữ commit `f56957b` trong lịch sử. Bốn tệp được tải ở thư mục gốc đã chuyển sang đường dẫn chuẩn `configs/` và `prompts/`, với nội dung giữ nguyên. `docs/BUILD_PLAN.md` và `docs/CLOUD_SETUP.md` chưa có trong commit đó. Thứ tự công việc theo [prompt gốc](prompts/MASTER_BUILD_PROMPT.md) và [hợp đồng nghiệm thu](EVAL_CONTRACT.md).

| Cổng | Trạng thái | Kết quả hoặc điều kiện tiếp tục |
|---|---|---|
| G0 · Hợp đồng | PASS | Python 3.12, 18 họ, 24 capability, 14 REST, 23 kiểm thử ngoại tuyến qua. Đây là kết quả cấu trúc của giai đoạn đầu. |
| G1 · Khám phá nguồn | BLOCKED | 13 lần kết nối thực tế bị proxy Cloud từ chối trước máy chủ nguồn. Cần phản hồi REST theo đúng mã và ACK kèm payload hợp lệ theo từng channel. |
| G2 · Lịch sử | BLOCKED | Phép thăm dò nguồn archive bị chặn. Xác minh một ngày UTC, đúng đơn vị, hash và số dòng trước mục tiêu 30 ngày. L2 lịch sử kiểm riêng. |
| G3 · Capture | NOT_RUN | Chưa chạy smoke 60–120 giây với dữ liệu thật hoặc soak 15 phút. Bộ thu một topic có giới hạn đã chạy với fixture. |
| G4 · Reconstruction | PARTIAL | Fixture kiểm snapshot/delta, bridge, duplicate, zero-size, tách luồng REST/WS, gap, hồi phục và hash. Chưa đối chiếu trade/bar từ cùng dữ liệu thật hoặc tự resync trong phiên. |
| G5 · Storage | PARTIAL | Đã ghi và truy vấn SQLite, gzip JSONL và Parquet ngoại tuyến. Đã kiểm khởi động lại, checksum, quota và tách synthetic/real. Giữ dữ liệu hiện là metadata, chưa có vận hành retention trên kho thật. |
| G6 · Độ phủ | PARTIAL | Có ma trận từng họ dựa trên hợp đồng và bằng chứng chặn. Chưa có capability dữ liệu thực nào VERIFIED. |
| G7 · Đánh giá độc lập | NOT_RUN | Dùng [prompt đánh giá độc lập](prompts/INDEPENDENT_REVIEW_PROMPT.md) sau khi đóng băng bản ứng viên. |
| G8 · Vận hành | NOT_RUN | Cần môi trường lưu trữ và vận hành lâu dài đã được cấp quyền cho phép thử 24 giờ. |

## Chạy lại

```sh
export UV_CACHE_DIR=/tmp/xaut-foundation-uv-cache
uv sync --locked --python 3.12
uv run --locked python scripts/check_contracts.py
uv run --locked python -m unittest discover -s tests -v
```

Bản nháp quyền mạng revision 3 có 13 hostname. Máy này vẫn dùng cấu hình đã xuất bản hiện hành, với quyền mạng tùy chỉnh trống. Rà soát và lưu bản nháp trong cài đặt Codex Cloud rồi xuất bản. Mở task mới từ cấu hình vừa xuất bản và chọn nhánh GitHub `xaut/phase-0-1`. Sau khi xác nhận allowlist đang thực thi có các tên miền cần dùng, chạy:

```sh
uv run --locked python scripts/probe_connectivity.py --seconds 60
```

Để kiểm các endpoint bổ sung sau baseline, dùng `--supplemental --rest-only` và lặp `--rest-id ID` từ [danh mục](configs/connectivity.json). Mỗi lần chạy gửi tối đa 14 yêu cầu REST, kể cả phân trang, cách nhau tối thiểu một giây. Công cụ dừng trên tên miền bị chặn, không theo chuyển hướng và ghi bản tóm tắt vào `evidence-local/`. Tùy chọn `--blocked-evidence` nhận các tệp ghi proxy từ E003–E005 để kiểm tra ngoại tuyến chức năng bỏ qua trong lúc chính sách chưa đổi. Chọn lại từng ID chưa chạy nếu phân trang dùng hết ngân sách. Với Derive, lấy danh mục bằng SDK mainnet công khai trước, rồi chọn mã XAUT từ dữ liệu trả về.

Khi từng nguồn có bằng chứng G1 và quyền lưu trữ, kiểm một ngày UTC trước khi tăng phạm vi. Phần mã sẵn sàng kiểm thử gồm backfill ZIP có checksum cho Binance M1/aggTrades, raw capture một topic, snapshot ban đầu cho Binance depth, replay và chuẩn hóa trade tape ra Parquet, audit bằng DuckDB. Xem [quy trình chạy trong môi trường mới](docs/RECOVERY.md). Kiểm tra live coverage, tự resync, chuẩn hóa options/futures state và đối chiếu dữ liệu theo các cổng ở trên. Nhật ký thử nghiệm ở [EVIDENCE.md](EVIDENCE.md), độ phủ ở [COVERAGE.md](COVERAGE.md).
