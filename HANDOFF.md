# Bàn giao XAUT Data Foundation

Nhánh tiếp nối `xaut/real-data-integration` xuất phát từ `69f4325` trên `xaut/phase-0-1`. Remote `main` ở `68a0011`, merge PR #1 có cây giống commit nền. Chưa có bản gốc `docs/BUILD_PLAN.md` hoặc `docs/CLOUD_SETUP.md` trong Git ở lần đối chiếu. Các hợp đồng và ID đóng băng giữ nguyên.

| Cổng | Trạng thái | Bằng chứng và việc còn lại |
|---|---|---|
| G0 · Hợp đồng | PASS | Python 3.12, 18 họ, 24 capability, 14 REST, 30 kiểm thử ngoại tuyến. |
| G1 · Khám phá nguồn | BLOCKED | Lần thử mới 3 REST và 3 WS bị proxy từ chối. Cần đúng mã, REST hợp lệ và ACK kèm payload mỗi channel. |
| G2 · Lịch sử | BLOCKED | Chưa lấy được archive thật. Phần checksum, lưu lại và Parquet đã kiểm fixture. Xác minh đủ bốn tệp của một ngày UTC trước mốc 30 ngày. L2 lịch sử kiểm riêng. |
| G3 · Capture | NOT_RUN | Thu nhiều luồng và nối lại đã kiểm fixture. Cần smoke thực 60–120 giây và soak 15 phút khi được phép. |
| G4 · Reconstruction | PARTIAL | Có bảng dữ liệu đầy đủ trong phạm vi độ sâu quan sát, quy tắc snapshot/delta, gap, resubscribe và định dạng thời gian. Fixture pass; chưa đối chiếu tại nguồn live, chưa so trade/bar thật. |
| G5 · Storage | PARTIAL | Đã ghi và truy vấn SQLite, gzip JSONL và Parquet trên kho tổng hợp. Có ngân sách cho toàn namespace. Retention chỉ ghi metadata, chưa chạy trên kho thật. |
| G6 · Độ phủ | PARTIAL | Đã tạo ma trận 18 họ và bộ JSON 24 capability. Chưa xác minh capability nào bằng dữ liệu thị trường. |
| G7 · Đánh giá độc lập | NOT_RUN | Dùng [prompt đánh giá độc lập](prompts/INDEPENDENT_REVIEW_PROMPT.md) để kiểm commit đã đóng băng. |
| G8 · Vận hành | NOT_RUN | Chưa có runtime, quyền lưu trữ và bằng chứng vận hành 24 giờ. |

## Tiếp tục trong task mới

Tại lần đọc gần nhất, máy vẫn thực thi cấu hình đã xuất bản với `allowed_hosts=[]`. Rà soát và lưu nháp 13 hostname đã chuẩn bị trong cài đặt Codex Cloud, xuất bản, rồi mở task mới chọn nhánh GitHub `xaut/real-data-integration` và xác nhận chính sách đang áp dụng.

```sh
export UV_CACHE_DIR=/tmp/xaut-foundation-uv-cache
uv sync --locked --python 3.12
uv run --locked python scripts/check_contracts.py
uv run --locked python -m unittest discover -s tests -v
uv run --locked python scripts/probe_connectivity.py --seconds 60
```

Khi có phản hồi nguồn hợp lệ, dùng [hướng dẫn chạy](docs/RECOVERY.md) để lấy một ngày Spot/USD-M M1 và aggTrade, và chạy smoke có giới hạn. Chỉ lưu raw vào kho bên ngoài Git đã được phép. Kiểm Derive SDK mainnet, Bybit/Tardis lịch sử L2, độ mới của option, đơn vị hợp đồng và vùng phủ thật ở từng nguồn. Không dùng thiếu dữ liệu làm số 0 và không gộp trade tape aggregate với individual.

[Báo cáo tích hợp và schema](docs/INTEGRATION.md) · [Bằng chứng](EVIDENCE.md) · [Ma trận nguồn](SOURCE_REGISTRY.md) · [Độ phủ](COVERAGE.md)
