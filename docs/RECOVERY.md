# Chạy tiếp khi có quyền mạng

Mở task mới từ cấu hình Codex Cloud đã xuất bản có các hostname trong [danh mục nguồn](../SOURCE_REGISTRY.md), chọn repo và nhánh `xaut/real-data-integration`. Xác nhận allowlist đang thực thi, rồi chạy lệnh baseline trong [bàn giao](../HANDOFF.md). Hai tài liệu gốc `docs/BUILD_PLAN.md` và `docs/CLOUD_SETUP.md` chưa xuất hiện trên Git ở lần kiểm này.

```sh
export UV_CACHE_DIR=/tmp/xaut-foundation-uv-cache
uv sync --locked --python 3.12
uv run --locked python scripts/check_contracts.py
uv run --locked python -m unittest discover -s tests -v
uv run --locked python scripts/probe_connectivity.py --seconds 60
```

Khi proxy cho phép, đối chiếu metadata, schema, đơn vị và mã XAUT trước khi mở kênh. Có thể dùng `--supplemental --rest-only --rest-id ID` cho endpoint chưa quan sát. Dừng trên hostname bị proxy hay nguồn từ chối và ghi rõ từng tầng.

Sau khi được phép lưu dữ liệu ngoài Git, chọn khóa nhận dạng từ metadata đã xác minh. Dùng `python -m foundation discover --help`, `backfill --help` và `normalize-history --help` để kiểm trước một ngày UTC. Thực hiện smoke 60–120 giây với `collect-streams` hoặc `collect`. Truyền `--snapshot-connection-id` từ phiên Binance depth cho `replay`. Các tệp cấu hình `collect-streams --streams` là mảng JSON với `source`, `topic`, `instrument_key` và `discovery_run` khi là option Bybit.

`normalize-state` xuất bảng phái sinh, `normalize-trades` xuất trade, `audit` đếm trạng thái checkpoint, và `reconcile-bars` kiểm volume nếu đơn vị và thời gian có thể đối chiếu. Chi tiết ngân sách, đồng hồ, schema và giới hạn ở [INTEGRATION.md](INTEGRATION.md).

## Bàn giao riêng Tardis historical L2

Trạng thái `BLOCKED_PENDING_HOST_APPROVAL`. Quyền hiện hành cho phép `datasets.tardis.dev`. Endpoint HTTPS của mẫu miễn phí Bybit `incremental_book_L2` cho XAUTUSDT ngày 2026-12-01 UTC trả 302 sang `s3.us-east-1.wasabisys.com`. Đường dẫn đích khớp dataset được yêu cầu. Không lưu URL đích đầy đủ vì query có thể mang chữ ký. Đợt nghiệm thu này dừng ở redirect theo yêu cầu người vận hành.

1. Trong một phiên được phép lưu trữ, kiểm chính sách đang thực thi cho cả `datasets.tardis.dev` và `s3.us-east-1.wasabisys.com`. Xác minh điều kiện mẫu miễn phí ngày đầu tháng và quyền sử dụng của dataset. Điểm vào chính thức là `https://datasets.tardis.dev/v1/bybit/incremental_book_L2/2026/12/01/XAUTUSDT.csv.gz`. Chỉ theo redirect HTTPS khi hostname đã được duyệt và đường dẫn khớp venue, ngày, loại dữ liệu, mã.
2. Giới hạn một mẫu, kích thước tải và kích thước giải nén trong cùng hạn mức kho. Lưu gzip bất biến ngoài Git, ghi SHA-256, CRC gzip, header CSV, số dòng, nguồn và thời điểm tải. Phân biệt checksum tự tính với checksum do nguồn công bố.
3. Xác minh trường `exchange`, `symbol`, `timestamp`, `local_timestamp`, `is_snapshot`, `side`, `price` và `amount` theo tài liệu của dataset. Tách timestamp sự kiện, timestamp nhận của Tardis và timestamp tải của runtime. Giữ thứ tự dòng native, gắn snapshot mới trước khi áp dụng các cập nhật, thống kê đoạn thiếu, sổ giao nhau và đồng hồ bất thường. Tệp CSV không có thông điệp ngắt kết nối. Không suy diễn tính liên tục của sàn từ đoạn thiếu dấu ngắt.
4. Chỉ cập nhật `historical_l2` sau khi có bản ghi, lineage, phạm vi và bằng chứng kiểm tính toàn vẹn. Giữ kết quả lịch sử độc lập với nghiệm thu live L2.

## Mẫu Derive theo mã đã xác minh

```sh
uv run --locked python -m foundation sample-derive-option \
  --symbol XAUT-20261225-3700-C \
  --root /workspace/scratch/xaut-real-acceptance/store \
  --storage-authorized --quota-mib 1024 \
  --retention-policy 'current Cloud task only'
```

Lệnh lưu metadata và ticker công khai v3 rồi xuất schema chuẩn. Tape và snapshot WS bổ sung theo một mã được ghi trong manifest của phiên nghiệm thu. Giữ đơn vị quantity, multiplier hoặc quote age là null nếu chưa xác minh.
