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

## Kiểm độc lập ứng viên Data Foundation cuối

1. Checkout SHA của nhánh ứng viên. Chạy khóa Python 3.12, kiểm hợp đồng và toàn bộ kiểm thử.
2. Dùng `scripts/report_coverage.py --manifest evidence/final-data-foundation-2026-12-07.json` để tái tạo ma trận. Chỉ dùng `--verify-local` khi kho tạm của phiên này còn được cấp quyền. Tùy chọn đó đọc từng artifact và kiểm SHA-256; nếu kho hết phiên, ghi rõ thay vì suy ra artifact còn tồn tại từ manifest.
3. Dùng `scripts/audit_usdm_volume.py --executions /workspace/scratch/xaut-real-acceptance/store/real/audit/XAUTUSDT-trades-2026-12-01.zip` để kiểm lại hai nhóm aggregate băng biên phút. Giữ riêng timestamp execution và timestamp aggregate.
4. Khi còn raw, dùng CLI `replay` với source, run, connection và instrument key trong manifest. Với Binance truyền thêm `--snapshot-connection-id`. Khi so sánh kết quả mới, kiểm state sequence, quan hệ snapshot/delta, hai hash replay, rồi đọc Parquet theo schema. `input_ready_ts_ns` là mốc đủ đầu vào ở collector; `available_ts_ns` vẫn null. Giữ nguyên receive clock gốc.
5. Kiểm phạm vi của mỗi neo, giá trị publication lag và mask BBO. Dùng cùng instrument và clock, quote đã nhận và đã đủ đầu vào, recency tối đa 500 ms. Cắt publication quá 1,5 giây hoặc đi trước thời điểm nhận vượt sai số 700 ms. Các trường clock không dùng thay thế nhau.
6. Chỉ dùng các giới hạn kỹ thuật đã chứng minh. Hồ sơ còn thiếu xác nhận bên ngoài và G7 vẫn NOT_RUN. Chạy G8 chỉ khi có quyền vận hành persistent đủ 24 giờ.
