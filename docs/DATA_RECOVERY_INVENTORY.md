# Kiểm kê và phục hồi dữ liệu XAUT

Handoff ngày 7/12/2026 đã kiểm kê kho tạm Cloud và đối chiếu fingerprint của các catalog, hai SQLite nguồn, raw index và ZIP execution. Dung lượng logic là **190.841.483 byte**, trong quota hợp tác 1 GiB. Quyền lưu giữ gắn với tác vụ Cloud hiện tại. Bản clone chứa bằng chứng tổng hợp và checksum. Quyền hiện tại chưa bao gồm chuyển kho, xuất bền vững hay chia sẻ dữ liệu provider.

**`ORIGINAL_LIVE_DATA_NOT_PORTABLE`.** IDE cục bộ chỉ đọc được capture gốc nếu sau này nhận bản sao được phép, gồm raw stream, REST snapshot, metadata, SQLite và catalog tương ứng. Một capture mới có session ID, đồng hồ receive, quality intervals và lineage riêng. Backup hoặc replica được phép phải qua xác minh hash ở đích. Đợt bàn giao này chỉ kiểm kê kho hiện có.

## Dataset và fingerprint

Các SHA dưới đây băm byte của catalog. Catalog trong kho tạm lập chỉ mục các tệp real. [Manifest Foundation đã rút gọn](../evidence/final-data-foundation-2026-12-07.json) · [Manifest productization đã rút gọn](../evidence/productization-v1.json)

| Dataset | Loại, phạm vi và schema | SHA-256 catalog gốc |
| --- | --- | --- |
| `release-verified-v1` | Foundation catalog v1, tape aggregate. Archive ngày 1/12 và capture/context 7/12, 176 mục artifact. | `e8fbfea195aba3eae4b654811b6f72b842c0499600e51fcabf6dc6b0a52739ca` |
| `release-frozen-v1` | Import Foundation đóng băng, wrapper schema v1 trỏ manifest Foundation schema v2. Tape aggregate. | `6614efbcab8167fa3773d5680883da454295d7dbfd5c19a1ac1e15f08b0a0885` |
| `release-executions` | Foundation catalog v1, Binance USD-M execution ngày 1/12, kèm scope nến Spot riêng. Tape individual. | `f4f921d7b04ab5236d3a53bea9b411a0862ed80e14d263a5c3e9ab41b6b1d3b9` |
| `release-bybit-tape` | Foundation catalog v1, Bybit XAUTUSDT perpetual ngày 1/12. Tape as-reported. | `be83aa40e6272f338838298d26edf2814db784d99512e53d0e3dfc2707b44662` |
| Fixture Observatory | Dựng offline từ source, tách riêng kho thật. Manifest Observatory `1.0.0`. | Theo manifest của từng run fixture. |

SHA-256 của manifest Foundation gốc dùng cho `dataset-import` là `c64ff927264f4dbe7539fcc7aa0ad16d03d89e0f68909dd3ad5195ff5f8828d7`, khác với SHA wrapper ở trên.

| Artifact đầu vào đã kiểm | SHA-256 gốc |
| --- | --- |
| SQLite catalog chính | `9bd3d9ff433b70713671c6f551499a4b3dfa2293668ede18f56c6608e93dbf34` |
| SQLite catalog `verified-run` | `140f572bcc425ec2321c5085942503f9715eb03c3a8a7e3ca9035b37e9174073` |
| Raw index Foundation | `821c4e54ebe1a5407ec00ab77d4c29f92c8cbee312f0755125fa796f070a7a8e` |
| Manifest run Observatory thật tổng hợp | `ace727aa765da8618200b5ed60addf3fd3c44378c66d9136c5ccb88bc04cb406` |

## Archive có thể yêu cầu lại

Tất cả là XAUTUSDT ngày **1/12/2026 UTC**. Checksum Binance đã đối chiếu với CHECKSUM provider. SHA Bybit là digest của file được quan sát, kèm kiểm gzip CRC. Kiểm lại availability, điều khoản và quyền lưu giữ tại thời điểm truy xuất. Nếu provider trả file khác hash, ghi dataset mới cùng provenance tương ứng. Timestamp sự kiện của archive giữ theo schema nguồn, với Spot Binance dùng microsecond và USD-M dùng millisecond.

| Nguồn | Loại archive | Số dòng | SHA-256 archive gốc |
| --- | --- | ---: | --- |
| Binance Spot | ZIP M1 klines | 1.440 | `4e1a72074c3207ff51d5a73b5c9d0194a31799a4689538580ccccc4d4f4925cc` |
| Binance Spot | ZIP aggTrades | 27.471 | `9f00982b346972d5f0f637812420c1849a7a0372ad9440d05885d07e910b32ec` |
| Binance USD-M | ZIP M1 klines | 1.440 | `729686dbb1992f0a5119b89cf351f578c848aec80d8aacd5ae6916b0bbd2057a` |
| Binance USD-M | ZIP aggTrades | 55.685 | `17b6fd4455862fc77a397946247ea4bf71014fcd9c595e710973342a45736bf6` |
| Binance USD-M | ZIP individual trades | 114.770 | `15b14034c775bbc54d4e740d3cf98c2b9683bedfa7500eece2468784ccbe013d` |
| Bybit perpetual | CSV.GZ trades | 72.252 | `f902ec0b75de11bef426992b3e646d10c5d3590924a0227f3b8f6e95b88edd93` |

SQLite, raw lineage và Parquet được giữ ở kho theo quyền. Bốn ZIP M1/aggTrades và CSV.GZ Bybit được kiểm kê theo raw envelope trong manifest; ZIP execution và CHECKSUM có tệp riêng trong kho tạm. Kiểm tra từng artifact cần thiết trước khi chọn luồng phục hồi. [Manifest acquisition, UTC và schema](../evidence/real-data-acceptance-2026-12-07.json)

## Capture và context cần bảo toàn nguyên bản

Các khoảng dưới đây là UTC ngày **7/12/2026**, tổng hợp từ các trường receive trong manifests. Mỗi kết nối giữ biên, clock và quality mask riêng.

| Provider và instrument | Phạm vi nguồn đã lưu | Artifact chuẩn hóa theo khả dụng |
| --- | --- | --- |
| Binance Spot `XAUTUSDT` | Smoke 09:31:22–09:32:51, trade và depth | Trades, BBO, snapshot/delta, checkpoint và quality intervals |
| Binance USD-M `XAUTUSDT` | Smoke 09:31:21–09:32:51. Soak khoảng 09:37:34–09:52:33 và 10:43:56–10:58:55 | Aggregate tape, checkpoint, book updates/levels, BBO, quality intervals, futures context |
| Bybit Spot và perpetual `XAUTUSDT` | Smoke 09:31:21–09:32:50. Perpetual soak 10:43:56–10:58:42, depth chính đến 10:53:26 | Trades, BBO, L2, quality intervals, futures context. Cross-sequence còn bất định. |
| Bybit Options XAUT | Smoke 09:29:32–09:31:00 với `XAUT-8DEC26-3760-P-USDT` và `XAUT-9DEC26-3760-P-USDT`. Soak 10:43:56–10:58:55, ví dụ `XAUT-8DEC26-3750-C-USDT`. | Chain, ticker/IV/Greeks, trade và order book theo scope. Bằng chứng F08/F09 còn thiếu. |
| Derive XAUT | Mẫu mainnet ngày 7/12, ví dụ `XAUT-20261225-3700-C`. Đồng hồ context độc lập. | Instrument, option chain và dữ liệu phụ trợ theo manifest. Tape native live Observatory còn thiếu parser đã xác minh. |

Các tệp gốc cần có khi phục hồi gồm raw envelope schema v1 theo hash, SQLite catalog, metadata instrument và snapshot liên kết. Các partition Foundation cần đúng schema theo từng bảng. Một run Observatory hợp lệ có manifest v1.0.0 và Parquet cho measurements, states, evaluations, cases, case_past, case_now, episodes, outcome_path và outcomes. [Hợp đồng dữ liệu](../DATA_CONTRACT.md) · [Schema case](CASE_SCHEMA_V1.md) · [Đối chứng replay V2 và checksum từng partition](../evidence/remediation-real-data-v2.json)

## Quy trình phục hồi ở IDE

1. Đặt bản sao có quyền sử dụng trong một root ngoài checkout và chỉ tạo `profile.local.json` sau khi xác định quota và thời hạn lưu. Dùng `doctor` và `inventory` để kiểm root. Với manifest Foundation gốc, dùng lệnh sau để import và tự remap các đường dẫn đã xác minh. Manifest Git đứng riêng chưa đủ để dựng dataset.
   ```bash
   uv run --locked python -m observatory dataset-import \
     --profile ./profile.local.json --name foundation-original-v2 \
     --manifest evidence/final-data-foundation-2026-12-07.json \
     --sha256 c64ff927264f4dbe7539fcc7aa0ad16d03d89e0f68909dd3ad5195ff5f8828d7
   ```
2. Khi lấy lại archive bằng quyền mới, dùng `observatory bootstrap` cho Binance M1/aggTrades, hoặc `observatory archive-import` cho file local theo loại và checksum. Bootstrap thực hiện backfill và chuẩn hóa với Foundation. Với backfill đã có ở tầng Foundation, dùng `foundation normalize-history` theo đúng run và ngày. Giữ riêng tape `aggregate`, `individual` và `as_reported`. [Lệnh bootstrap và nhập archive](DATA_BOOTSTRAP.md)
3. Với capture giữ lại, dùng `foundation replay` cho L2, `foundation normalize-trades` cho trades và `foundation normalize-state --table TABLE` với một trong các giá trị `futures_state`, `option_chain` hoặc `liquidations`. Dùng `--run-id`, `--source`, `--connection-id`, `--instrument-key`, `--protocol`, `--symbol` và `--market` của session tương ứng, cùng root, quota và retention đã cấp. Binance L2 cần thêm `--snapshot-connection-id`. Với capture mới, lấy các ID từ kết quả `observatory capture`. [Lệnh Foundation và quy trình recovery](RECOVERY.md)
4. Đăng ký kết quả mới bằng `observatory dataset-index --profile ./profile.local.json --name DATASET --include NAMESPACE --tape TAPE`. Khi namespace viết thẳng xuống thư mục `real`, dùng `--include real`. Chạy `observatory replay --profile ./profile.local.json --dataset DATASET --from-utc 2026-12-01 --through-utc 2026-12-01` cho ví dụ archive ngày trên. Dùng manifest in ra với `bash start.sh manifest "$MANIFEST"`. Với capture mới, lọc theo ngày nhận được ghi trong scope.

Tardis historical L2 giữ `BLOCKED_PENDING_HOST_APPROVAL`. Cần quyền đích Wasabi, quyền provider và quota trước khi dùng mẫu thật. [Quy trình Tardis](DATA_BOOTSTRAP.md#tardis-historical-l2)
