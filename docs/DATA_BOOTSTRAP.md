# Bootstrap và nhập dữ liệu có quyền

Tạo root ngoài Git. Lấy [mẫu profile](../configs/observatory-profile.example.json), đặt đường dẫn root Linux của mình, output là thư mục con trong cùng root khóa/quota, và chính sách lưu giữ được cấp. Chỉ đặt `storage_authorized: true` khi thực sự được phép. Giới hạn tối đa 1 GiB; các writer trong root áp cùng policy. Windows qua WSL2 dùng đường dẫn Linux, cho phép khoảng trắng và UTF-8.

```bash
uv run --locked python -m observatory doctor --profile ./profile.local.json
uv run --locked python -m foundation discover --venue binance --category perpetual \
  --root "$DATA_ROOT" --storage-authorized --quota-mib 1024 --retention-policy "$RETENTION"
uv run --locked python -m observatory bootstrap --profile ./profile.local.json \
  --day 2026-11-01 --days 30 --market perpetual --daily-estimate-mib 32
```

Đặt `DATA_ROOT`, `RETENTION` theo profile. Chọn `INSTRUMENT` từ discovery có metadata cùng nguồn. Lệnh trên chỉ lập kế hoạch, chưa xác minh ngày có file. Khi đã được quyền provider và storage, chạy thử đúng một ngày đóng đã chọn:

```bash
uv run --locked python -m observatory bootstrap --profile ./profile.local.json \
  --day 2026-12-01 --days 1 --market perpetual --instrument-key "$INSTRUMENT" \
  --stop-after-days 1 --provider-authorized --execute
uv run --locked python -m observatory dataset-index --profile ./profile.local.json \
  --name binance-perp-2026-12-01 --include real --tape aggregate
uv run --locked python -m observatory inventory --profile ./profile.local.json --dataset binance-perp-2026-12-01
uv run --locked python -m observatory build --profile ./profile.local.json \
  --dataset binance-perp-2026-12-01 --venue binance --from-utc 2026-12-01 --through-utc 2026-12-01
uv run --locked python -m observatory serve /path/from/build/manifest.json
```

Dùng `--market spot` cho spot với key tương ứng. Range 30 ngày cần xem file đã có, nguồn trả mã lỗi gì, quota preflight và quyết định `--stop-after-days` riêng. HTTP 404 được ghi riêng theo loại archive; lỗi khác dừng run. Dữ liệu đến được kiểm qua thủ tục checksum của Foundation. Estimate chưa chứng minh kích thước thực.

## Archive cục bộ và tape riêng

Đặt tệp dưới root được cấp quyền. `archive-import` hỗ trợ `klines`, `aggTrades`, `binance-executions` và `bybit-trades`. Binance ZIP yêu cầu tên và CHECKSUM provider. Bybit GZIP dùng SHA do operator kiểm và giữ provenance operator digest.

```bash
uv run --locked python -m observatory archive-import --profile ./profile.local.json \
  --type binance-executions --day 2026-12-01 --instrument-key "$INSTRUMENT" \
  --file "incoming/XAUTUSDT-trades-2026-12-01.zip" \
  --checksum-file "incoming/XAUTUSDT-trades-2026-12-01.zip.CHECKSUM" --provider-authorized
uv run --locked python -m observatory dataset-index --profile ./profile.local.json \
  --name usd-m-execution-v1 --include real --tape individual
```

Dùng `--type bybit-trades --file incoming/XAUTUSDT2026-12-01.csv.gz --sha256 "$SHA256"` với key Bybit linear và `--tape as_reported`. Nguồn Bybit archive chỉ có trade thì build được flow riêng; nến và L2 vẫn thiếu. Index chọn đúng một kiểu tape lịch sử và không cộng aggregate với execution.

## Capture giữ lại và context

Dùng `python -m observatory capture` với profile, instrument key, source, topic và giới hạn giây/frame. `--execute --provider-authorized` mở đúng một kết nối collector V2. `--discovery-run` cung cấp metadata option Bybit. Output có run/connection và snapshot ID nếu có. Tiếp theo dùng đúng lệnh Foundation `replay`, `normalize-trades` hoặc `normalize-state` với `--root`, `--quota-root`, các ID và `--retention-policy` cùng policy. [Lệnh và protocol](RECOVERY.md)

Bybit Spot, Bybit perpetual, Bybit Options và Derive có thể đưa vào index từ các Parquet chuẩn hóa và raw catalog tương ứng. Derive context dùng `foundation sample-derive-option`. Các scope riêng theo venue, instrument, expiry và session. Tape Derive thiếu parser native đã đối chiếu trong adapter build được bỏ qua; quote/Greeks Derive giữ phạm vi bổ sung.

## Đăng ký nhiều dataset và remap an toàn

Mỗi tên `dataset-index` bất biến, fingerprint raw catalog và Parquet, dùng đường dẫn tương đối. Chọn `--include` để tránh nối nhầm kho/session. Với bản sao được cấp quyền của Foundation frozen, dùng `dataset-import --name legacy-v2-copy --manifest /path/to/original.json --sha256 "$ORIGINAL_SHA"`. Dataset loader chỉ remap đường dẫn con từ root ghi trong manifest sang root hiện tại, xác minh raw index và SHA; tự sửa JSON gốc sẽ làm hash không khớp. Có thể mount nhiều manifest kết quả bằng `observatory serve MANIFEST_A MANIFEST_B`.

## Tardis historical L2

`uv run --locked python -m observatory tardis --fixture` kiểm CSV.gz và dựng snapshot/delta bằng dữ liệu tổng hợp. Với tệp thật đã được phép, dùng `--profile`, `--file` tương đối dưới root, `--sha256` và `--provider-authorized`. Kết quả lưu riêng L2 replay và các khoảng chất lượng, giữ provider receive timestamp và raw lineage. Nguồn định dạng CSV này chưa chứng minh liên tục sequence native. Hạ tầng Observatory hiện không ghép Tardis với live như cùng clock.

Tải mẫu chỉ thực hiện khi dùng `--download --provider-authorized --destination-approved`; host phải đã được môi trường thực sự cho phép. Host redirect duy nhất được xét là `s3.us-east-1.wasabisys.com`. Trong đợt này không mở allowlist và không tải payload Tardis, trạng thái vẫn `BLOCKED_PENDING_HOST_APPROVAL`.
