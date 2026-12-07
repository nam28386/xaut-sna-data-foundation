# Bàn giao XAUT Data Foundation

Nhánh `xaut/phase-0-1` đã đồng bộ từ `main` tại `a221579`. Bốn tệp được tải ở thư mục gốc đã chuyển sang đường dẫn chuẩn `configs/` và `prompts/`, với nội dung giữ nguyên. `docs/BUILD_PLAN.md` và `docs/CLOUD_SETUP.md` chưa có trong commit đó. Thứ tự công việc theo [prompt gốc](prompts/MASTER_BUILD_PROMPT.md) và [hợp đồng nghiệm thu](EVAL_CONTRACT.md).

| Cổng | Trạng thái | Kết quả hoặc điều kiện tiếp tục |
|---|---|---|
| G0 · Hợp đồng | PASS | Python 3.12, 18 họ, 24 capability, 14 REST, kiểm thử ngoại tuyến qua. Đây là kết quả cấu trúc của giai đoạn đầu. |
| G1 · Khám phá nguồn | BLOCKED | 13 lần kết nối thực tế bị proxy Cloud từ chối trước máy chủ nguồn. Cần phản hồi REST theo đúng mã và ACK kèm payload hợp lệ theo từng channel. |
| G2 · Lịch sử | BLOCKED | Phép thăm dò nguồn archive bị chặn. Xác minh một ngày UTC, đúng đơn vị, hash và số dòng trước mục tiêu 30 ngày. L2 lịch sử kiểm riêng. |
| G3 · Capture | NOT_RUN | Chưa có smoke 60–120 giây nhận payload, đồng bộ snapshot hay soak 15 phút. |
| G4 · Reconstruction | NOT_RUN | Chưa triển khai chuẩn hóa và kiểm replay snapshot/delta, gap/resync/duplicate, hash quyết định. |
| G5 · Storage | NOT_RUN | Chưa triển khai kho raw, manifest SQLite, Parquet hoặc truy vấn DuckDB. |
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

Bản nháp quyền mạng đã lưu theo danh sách tên miền có phạm vi giới hạn. Rà soát và lưu trong cài đặt môi trường rồi xuất bản để lưu cấu hình cho các phiên sau. Tại lần kiểm gần nhất, máy đang chạy vẫn áp dụng danh sách tùy chỉnh trống. Sau khi thay đổi được áp dụng, kiểm lại chính sách máy rồi chạy:

```sh
uv run --locked python scripts/probe_connectivity.py --seconds 60
```

Để kiểm các endpoint bổ sung sau baseline, dùng `--supplemental --rest-only` và lặp `--rest-id ID` từ [danh mục](configs/connectivity.json). Mỗi lần chạy gửi tối đa 14 yêu cầu REST, kể cả phân trang, cách nhau tối thiểu một giây. Công cụ dừng trên tên miền bị chặn, không theo chuyển hướng và ghi bản tóm tắt vào `evidence-local/`. Tùy chọn `--blocked-evidence` nhận các tệp ghi proxy từ E003–E005 để kiểm tra ngoại tuyến chức năng bỏ qua trong lúc chính sách chưa đổi. Chọn lại từng ID chưa chạy nếu phân trang dùng hết ngân sách. Với Derive, lấy danh mục bằng SDK mainnet công khai trước, rồi chọn mã XAUT từ dữ liệu trả về.

Khi G1 đủ bằng chứng, chạy lịch sử có checksum cho spot/perp OHLCV và trades, rồi triển khai capture có giới hạn, toàn vẹn, lưu trữ và replay theo cổng tương ứng. Chỉ lưu raw ở nơi được phép ngoài Git. Bộ dò hiện tại không lưu dữ liệu raw và không phải bộ thu thập. Nhật ký thử nghiệm ở [EVIDENCE.md](EVIDENCE.md), độ phủ ở [COVERAGE.md](COVERAGE.md).
