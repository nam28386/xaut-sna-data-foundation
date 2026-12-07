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
