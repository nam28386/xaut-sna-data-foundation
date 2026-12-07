# Sổ bằng chứng

## Phạm vi và trạng thái

- **VERIFIED** nghĩa là đã quan sát được đầu vào đúng mã, đúng sản phẩm và đạt tiêu chí của phép kiểm. **PARTIAL** nghĩa là có bằng chứng thực tế cho một phần yêu cầu. **BLOCKED** nghĩa là điều kiện cần bị chặn và có dấu vết chứng minh. **NOT_RUN** nghĩa là phép kiểm chưa chạy.
- Ngày 2026-12-07, Codex Cloud, Python 3.12.14, curl 8.14.1. Log bên dưới dùng UTC. Lần kiểm ban đầu chạy trên `1d1ccce`. Lần kiểm theo hợp đồng bổ sung dùng `a221579`. Chính sách chạy là `restricted`, đang được thực thi, chỉ có nhóm tên miền trình quản lý gói. Không dùng khóa API.
- Có **8 yêu cầu HTTP thực tế** (6 GET, 2 HEAD) và **5 lần mở WebSocket thực tế**. Cả 13 lần dừng tại proxy với `CONNECT 403`. Số phản hồi HTTP từ máy chủ nguồn, ACK và payload thị trường đều bằng **0 trong lần kiểm này**. Trạng thái niêm yết, số giao dịch, độ trễ và vùng phủ dữ liệu tại sàn vẫn chưa biết. Không lưu payload thô hay khóa truy cập.
- Kết quả `200` của tài liệu chính thức chỉ xác nhận đọc được tài liệu. Nguồn tài liệu tải được gồm Binance Spot API, kho Binance Public Data, tài liệu Bybit và SDK Derive. Danh mục endpoint và topic dự kiến nằm trong [hợp đồng nguồn](configs/sources.json) và [danh mục thử bổ sung](configs/connectivity.json).

## Bằng chứng thực thi

| Mã | Thời gian UTC | Nguồn hoặc phép kiểm | Quan sát |
|---|---|---|---|
| E003 | 06:59:06 | Binance Spot, USD-M, Bybit Spot; checksum Binance; danh mục Bybit; Tardis | 7 yêu cầu, proxy CONNECT 403, curl 56, không có mã HTTP từ nguồn. [URL và kết quả](evidence/phase-1-initial-rest.json) |
| E004 | 06:59:37 | Binance Spot, Binance USD-M public, Bybit Spot, Derive mainnet | 4 kết nối WebSocket bị proxy từ chối 403, không có ACK hay payload. [URL và kết quả](evidence/phase-1-initial-ws.json) |
| E005 | 07:05:29 | Địa chỉ Binance Spot chính thức trong hợp đồng đã đồng bộ, `data-api.binance.vision` và `data-stream.binance.vision` | Một GET metadata và một bắt tay WS đều bị proxy từ chối 403. [HTTP](evidence/phase-1-contract-rest.json) · [WS](evidence/phase-1-contract-ws.json) |
| E006 | 06:58–07:02 | Tài liệu chính thức | Tài liệu archive trên GitHub và README Derive trả HTTP 200. Đã kiểm tài liệu Bybit trên GitHub tại `b1f090d`, tài liệu spot Binance chính thức, và cấu hình SDK Derive tại `eee1963`, API mainnet v3. Các trang developers.binance.com, bybit-exchange.github.io và docs.tardis.dev bị proxy từ chối. [Bản ghi truy cập ban đầu](evidence/phase-1-docs.json) |
| E007 | Sau khi đồng bộ `a221579` | `uv run --locked python scripts/check_contracts.py`, `uv run --locked python -m unittest discover -s tests -v` | Python 3.12.14, websockets 16.1.1 theo khóa uv. Kiểm được 18 ID duy nhất, 24 capability, 14 cấu hình REST và 10 kiểm thử ngoại tuyến dùng fixture tổng hợp. Kết quả đóng gói Python 3.13.5 trong bản starter thuộc lần chạy trước, không dùng làm bằng chứng cho lần này. |
| E008 | Sau khi đồng bộ `a221579` | Chạy CLI với bốn tệp bằng chứng chặn proxy | Công cụ đọc đủ 14 cấu hình REST trong hợp đồng và 6 cấu hình WebSocket đang triển khai. Tất cả được đánh dấu `SKIPPED_HOST_BLOCKED`, không gửi thêm yêu cầu. Đây là kiểm tra chức năng báo cáo và dừng, tách biệt với E003–E005. |

## Kết quả theo nguồn

| Nguồn | Trạng thái | Điều còn thiếu bằng chứng |
|---|---|---|
| Binance Spot | BLOCKED | Metadata XAUTUSDT, trade và phía chủ động, BBO, L2 snapshot/delta, bar. E003–E005. |
| Binance USD-M | BLOCKED | Loại hợp đồng, đơn vị, mark/index, OI, funding, liquidation; nhánh WS `/market` chưa thử riêng do dùng chung máy chủ bị chặn ở `/public`. E003–E004. |
| Bybit Spot / linear / inverse discovery | BLOCKED | Đã thử metadata spot và bắt tay spot. Linear, inverse, OI, funding, thanh lý và dữ liệu định ngày cần kiểm riêng khi mở mạng. E003–E004. |
| Bybit Options | BLOCKED | Cùng máy chủ REST/WS với spot đã bị chặn. Chưa xác minh danh sách XAUT, phân trang, strike/expiry, OI, IV/Greeks, quotes, trade tape, L2 của mã cụ thể. E003–E004, E006. |
| Derive mainnet | BLOCKED / NOT_RUN | Bắt tay v3 mainnet bị chặn. Lệnh lấy currencies, instruments, ticker qua SDK công khai và subscription của hợp đồng XAUT cụ thể chưa chạy. E004, E006. |
| Binance archive | BLOCKED | Chỉ thử HEAD đối với đường dẫn checksum M1 Spot ứng viên ngày 2026-12-01 UTC. Chưa lấy ZIP/checksum, chưa kiểm spot/perp trade hay độ phủ lịch sử. E003. |
| Bybit archive / Tardis | BLOCKED | Bybit archive giao dịch và trang danh mục, API metadata Tardis Bybit bị chặn. Tệp lịch sử L2, điều kiện mẫu miễn phí và quyền lưu trữ chưa xác minh. E003, E006. |
| Tham chiếu sự kiện bên ngoài | NOT_RUN | Sẽ cần nguồn chính thức có thời điểm công bố, danh tính và quyền sử dụng riêng. |

Thời gian kiểm kết nối trên đây không phải phạm vi ngày hoặc khoảng trống thị trường. Trang Bybit minh họa `XAUT` trong phản hồi mẫu và kho Binance ghi chú mốc timestamp spot theo microsecond từ 2025-01-01. Cả hai là đặc tả hoặc ví dụ, chưa phải mẫu XAUT xác minh trong phiên này.

## Kiểm toàn vẹn và tái lập

```text
d1a6580ef5091e1cd7f69240ef46e68ae3df099fdf451656f96556ec4316870d  evidence/phase-1-contract-rest.json
a6df7a0188fba7a0adac897e92e6df43e352b8605bb52e9c925daee5ecceaa46  evidence/phase-1-contract-ws.json
4da2546efb62016e321f8d1f901cca0b5a5cc53d964294e014f91b9c1275b1ad  evidence/phase-1-docs.json
5c134f6fdb2a67f99c9f7bdfa9c8661f8f682b71976992082d6b7338b390ef58  evidence/phase-1-initial-rest.json
89d271d08f0ace287b3f4cc9952192be318c1a03935fd772db306c3bf5c77643  evidence/phase-1-initial-ws.json
```

Các giá trị băm trên thuộc tệp tổng hợp kết quả, không phải checksum thị trường. Quy trình chạy lại và tiêu chí chuyển giai đoạn ở [HANDOFF.md](HANDOFF.md). Ma trận 18 họ ở [COVERAGE.md](COVERAGE.md).

## Khôi phục nhánh và triển khai kiểm thử biệt lập

| Mã | Thời gian UTC | Phép kiểm | Quan sát |
|---|---|---|---|
| E009 | 07:29–07:37 | `git status`, `git branch -vv`, `git log -5 --oneline`, `git remote -v`, `git ls-remote --heads origin`; lần đọc chính sách Cloud mới | Đã khôi phục và xuất bản nhánh `xaut/phase-0-1` từ commit `f56957b`. `main` vẫn ở `a221579`. Máy dùng cấu hình đã xuất bản hiện hành, `restricted` và `allowed_hosts=[]`. Nháp quyền mạng revision 3 có 13 hostname, chưa có hiệu lực trên máy này. Lần khôi phục gửi 0 probe thị trường mới để tránh lặp lỗi cùng chính sách. |
| E010 | 07:35–07:37 | `uv sync --locked --python 3.12`; `uv run --locked python scripts/check_contracts.py`; `uv run --locked python -m unittest discover -s tests -v`; CLI foundation | 23 kiểm thử ngoại tuyến đạt. HTTP và WS mô phỏng kiểm archive khớp checksum, sai checksum, duplicate, mở lại không tải lặp, giới hạn capture, snapshot/delta tách kết nối, mất chuỗi và hồi phục. SQLite, gzip JSONL, file Parquet và truy vấn DuckDB thực chạy trong thư mục tạm tổng hợp. |
| E011 | 07:36–07:37 | Phát lại và đối chiếu fixture | Phát lại cùng đầu vào cho cùng hash. DuckDB đọc 3 checkpoint: 1 `RECOVERING`, 1 `VALID_REPLAY`, 1 `INVALID`. Parquet giao dịch giữ Decimal, tách aggregate/individual, giữ `null` cho đơn vị và thời điểm khả dụng chưa biết. Kiểm tra sửa hỏng chunk chủ động từ chối checksum lệch. |

Đợt khôi phục ghi **0 payload thị trường thật**. Lịch sử P0/P1 chưa có một ngày thực xác minh. Mốc 60–120 giây và soak 15 phút chưa chạy với nguồn thật. Trạng thái đã đọc chính sách Cloud và kết quả fixture có phạm vi riêng.

## Tích hợp và hoàn thiện kỹ thuật

| Mã | Thời gian UTC | Phép kiểm | Kết quả |
|---|---|---|---|
| E012 | 08:13:08 | `uv run --locked python scripts/probe_connectivity.py --seconds 60`, commit nền `69f4325`, Python 3.12 | 3 REST thực và 3 bắt tay WS thực, cả sáu trả CONNECT 403 tại proxy. Dừng và bỏ qua 11 REST và 3 tuyến WS khác trên cùng host. Máy xác nhận đang thực thi policy `restricted`, `allowed_hosts=[]`, cùng phiên bản với cấu hình đã xuất bản hiện hành. Không có HTTP từ máy chủ nguồn, ACK hay payload. |
| E013 | Đợt tích hợp | `uv sync --locked --python 3.12`; `uv run --locked python scripts/check_contracts.py`; `uv run --locked python -m unittest discover -s tests -v` | Giữ 23 ca nền; 7 ca tích hợp mới đạt. Kiểm SQLite, gzip, Parquet, DuckDB thật trên dữ liệu tổng hợp. Fixture archive được xác minh checksum, có dòng và hash truy được, có một khoảng volume M1 khớp aggTrade. Số giao dịch lẻ của nến vẫn tách biệt. |
| E014 | Đợt tích hợp | Snapshot/delta, Parquet full-depth, chất lượng và tái kết nối | Fixture giữ bốn mức giá sau khi xóa một mức, tách BBO/updates/checkpoints/levels/quality, phát lại hai lần cho cùng kết quả. Fixture khác giữ frame Bybit sai thứ tự và ranh giới, đăng ký lại trên kết nối riêng và nhận snapshot mới. Cả hai thử nghiệm không dùng dữ liệu sàn. |
| E015 | Đợt tích hợp | Mock REST instrument/options và schema phái sinh | Hai trang Bybit fixture, lọc tài sản theo identity, sinh đúng ticker/L25 cho symbol đã khám phá. Kiểm bốn trạng thái quote, đơn vị và đồng hồ thiếu giữ null, mark/index tách riêng, liquidation giữ phía native. |

Tệp [lần thử kết nối](evidence/real-integration-connectivity.json) có SHA-256 `3f86aa301a40e8b1809c41093968ce51f126d437290b32bd616d257a56be7fbe`. [Độ phủ đọc bằng máy](evidence/capability-coverage.json) có SHA-256 `f74d3c3be2a4caa6d209c4c03d54fcd5c6f015cf991b113cde91122fd4ac11b2`. Hai tệp chỉ chứa tổng hợp và hợp đồng, không chứa dữ liệu thị trường thô. Xem [báo cáo kỹ thuật](docs/INTEGRATION.md) để biết phạm vi các bảng, giới hạn và phần chờ xác minh thật.

## Khôi phục runtime và kiểm dữ liệu thật ngày 07-12-2026

Checkout vật lý sạch tại `/workspace/xaut-sna-data-foundation`, nhánh `xaut/real-data-integration`, commit `553bb09ae7b78aeef108feaaf3b11be920da62ec`. `git ls-remote --exit-code origin refs/heads/xaut/real-data-integration` trả cùng SHA. Cloud báo `restricted`, `enforced`, quan sát hiện hành, revision 1, có 13 hostname thị trường được cấu hình và preset quản lý gói. Không dùng khóa API. Chọn ngày UTC 2026-12-01 vì cả bốn đường dẫn ứng viên đã có trong cấu hình, giúp kiểm đúng một ngày đã đóng trên cả hai sản phẩm.

| Mã | Phép kiểm | Quan sát |
|---|---|---|
| E016 | `uv sync --locked --python 3.12`, `uv run --locked python scripts/check_contracts.py`, `uv run --locked python -m unittest discover -s tests -v` | Python 3.12.14, đồng bộ thành công, 18 họ, 24 năng lực và 14 phép thử REST theo hợp đồng. 30/30 kiểm thử đạt trên baseline, 31/31 sau bản sửa probe. |
| E017 | `uv run --locked python scripts/probe_connectivity.py --seconds 60` | 14/14 GET qua proxy CONNECT 200 và origin 200, có metadata XAUT chính xác. Sáu tuyến WS nhận 4.465 khung đúng mã và dạng trong tổng 4.471 khung. Năm tuyến có ACK probe nhận diện được và đủ 60 giây. Option Bybit nhận 51 khung trong 41,256 giây rồi kết nối đóng. Không ghi frame thô. |
| E018 | Kiểm REST theo ngữ nghĩa và danh mục | 17 nến M1 đã đóng đạt kiểm schema, giá và timestamp trong bốn mẫu Spot/perp. 40 giao dịch spot/perp có phía native, hai BBO Binance hai phía và ba snapshot REST hợp lệ có sequence trong đợt bổ sung. Có mark/index, OI và funding thật. Bybit trả hợp đồng định ngày, tiêu biểu `XAUTUSDT-11DEC26` có loại `LinearFutures`. Truy vấn theo `baseCoin` có thể trả sản phẩm khác category, nên phân loại bằng `contractType`. |
| E019 | Quyền chọn Bybit và Derive | Bybit trả 486 bản ghi metadata XAUT trong một trang không còn cursor, 420 ticker XAUT, 364 báo giá hai phía có giá và lượng dương, 226 OI dương và 10 giao dịch REST hợp lệ. Có trường IV và delta/gamma/vega/theta ở 420 ticker, số trường hiện diện không thể hiện mọi IV đều dương hay quote còn mới. Derive mainnet trả 100 bản ghi option XAUT ở trang đầu, 52 ticker kỳ hạn 25-12-2026 (28 hai phía, 7 một phía, 17 không có giá dương), 34 OI dương, 50 bản ghi giao dịch XAUT và 22 khung sổ lệnh hai phía qua WS sau ACK. Derive dùng phương thức công khai của API v3 theo SDK, chưa tích hợp vào pipeline. |
| E020 | Lịch sử và mẫu công khai | Binance trả 4 manifest checksum đúng tên ZIP cho ngày 2026-12-01 UTC. Chưa tải ZIP, chưa đối chiếu SHA-256 với ZIP, schema hay volume. Bybit trả 206 cho tệp giao dịch công khai của ngày này. Đọc 100/100 dòng hợp lệ trong RAM, thời gian UTC 00:00:00,067800–00:00:28,903900. Trang danh mục L2 Bybit trả 301 về trang chủ. Tardis trả metadata đúng mã và ba phản hồi 302 cho mẫu L2 miễn phí. Mẫu Bybit chuyển đến `s3.us-east-1.wasabisys.com`, ngoài allowlist hiện hành. Không theo redirect. |

| Tuyến WS của probe gốc | ACK | Khung giao dịch | Khung BBO | Khung L2 | Khung khác |
|---|---:|---:|---:|---:|---|
| Binance Spot | 1 | 14 | 284 | 258 delta | — |
| Binance USD-M public | 1 | — | 979 | 295 delta | — |
| Binance USD-M market | 1 | 28 aggTrade | — | — | 60 mark; 0 thanh lý |
| Bybit Spot | 1 | 13 | 199 | 682 L50 | 69 ticker |
| Bybit linear | 1 | 6 | 285 | 1.053 L50 | 189 ticker; 0 thanh lý |
| Bybit Option | 0 do parser gốc | 1 | — | 1 L25 | 49 ticker |

Đếm khung WS theo mã và dạng của payload. Một khung Bybit có thể chứa nhiều bản ghi giao dịch. Giá trị 0 của hai tuyến thanh lý chỉ mô tả cửa sổ probe. Mọi khung depth Binance trong bảng là delta WS. Bybit L50 có snapshot và delta. Chưa đối chiếu sequence của các khung với snapshot thực hoặc chạy phát lại để đo gap, sổ chéo hay tỷ lệ thời gian sổ hợp lệ.

[Bằng chứng tổng hợp và hash phản hồi](evidence/runtime-recovery-2026-12-07.json) · [Độ phủ lần chạy](evidence/runtime-coverage-2026-12-07.json)

**E021 — Kiểm lại Bybit Option và kiểm cửa sổ đồng thời.** Mẫu điều khiển trực tiếp xác nhận `COMMAND_RESP` có `successTopics` cho đủ ba topic. Phiên thử có cả ping giao thức và ping ứng dụng nhận pong ứng dụng nhưng client vẫn gửi close 1011 với lý do `keepalive ping timeout`. Phiên đối chứng chỉ dùng heartbeat ứng dụng dừng đúng hạn sau 60 giây. Bản sửa giới hạn thiết lập này ở tuyến Bybit Option trong probe và trình thu thập. Lần kiểm lại đủ bộ topic dừng đúng hạn sau 60,003 giây, có 1 ACK xác nhận ba topic, 1 khung giao dịch, 74 ticker và 1 snapshot L25. Chưa xác minh continuity của L25.

Probe song song Binance Spot và Bybit Spot nhận lần lượt 341 và 206 khung BBO trong 60 giây cùng 30 và 3 khung giao dịch. Giao của khoảng nhận cả bốn topic là 09:17:27,197026–09:17:37,642066 UTC. Một phép kiểm REST Bybit Spot riêng xác minh 124 nến M1 đã đóng, 60 giao dịch có phía native và 55 giao dịch nằm trong 5 nến M1 đã đóng theo timestamp sàn. Mẫu có đủ M1 cho 24 khoảng M5, 8 khoảng M15 và 1 khoảng H1. Chưa xuất các nến đa khung.

Phiên chỉ lưu số đếm, trường schema, timestamp tổng hợp, checksum và định danh công cụ khi lập bằng chứng. Bước dùng `--storage-authorized` đang đợi phê duyệt kho tạm. Chưa sinh Parquet hay SQLite từ thị trường thật và chưa chạy DuckDB trên đầu ra thật. Các kết quả nguồn không thay cho nghiệm thu pipeline.

## Nghiệm thu dữ liệu thật đầu-cuối ngày 07-12-2026

Kho tạm được người vận hành phê duyệt cho phiên Cloud này, ở `/workspace/scratch/xaut-real-acceptance/store` ngoài Git. Hạn mức 1.073.741.824 byte gồm raw nén, SQLite, journal, staging và Parquet. Kết quả công bố chỉ chứa số đếm, phạm vi, checksum, đường dẫn cục bộ và thống kê tổng hợp.

| Mã | Phép kiểm | Quan sát |
|---|---|---|
| E022 | Backfill và chuẩn hóa lịch sử Binance, 2026-12-01 UTC | Khớp đủ bốn SHA-256 ZIP chính thức. Spot có 1.440 nến và 27.471 aggTrade, timestamp µs. USD-M có 1.440 nến và 55.685 aggTrade, timestamp ms. Cả hai có đủ 1.440 phút, không lặp thời điểm mở nến hay ID aggTrade. Đồng hồ nhận và khả dụng lịch sử để null. |
| E023 | Đối chiếu volume bằng DuckDB | Spot khớp 1.410/1.410 phút có aggTrade. 30 phút còn lại có volume nến bằng 0. USD-M khớp 1.436/1.440 phút. Chênh lệch nến trừ tape theo XAUT là −0,401/+0,401 ở 02:27/02:28 và −0,346/+0,346 ở 12:45/12:46 UTC. Hai cặp bù nhau tại phút liền kề. Giữ nguyên sai khác ở M1 và chưa xác định nguyên nhân. |
| E024 | Smoke Spot và Perpetual đồng thời trên Binance và Bybit | Tám tuyến trade/depth, giới hạn 90 giây. Binance Spot 37 giao dịch, Binance USD-M 53 aggTrade, Bybit Spot 14 và Bybit Perpetual 50 bản ghi. Binance Spot có 296 cập nhật sổ hợp lệ sau cầu nối, USD-M 442. Bybit Spot L50 có 564 cập nhật hợp lệ. Bybit Perpetual ngắt một lần, khởi tạo lại từ snapshot mới và giữ hai cửa sổ hợp lệ tách biệt. |
| E025 | Replay và truy vấn Parquet thật | Phát lại hai lần trên mỗi kết nối lưu trữ, đối chiếu nội dung Parquet và hash dòng. Bảng `book_updates`, `book_checkpoints`, `book_levels`, `bbo`, `quality_intervals` và `trades` có lineage tới raw đã kiểm hash. Độ sâu Binance chỉ bao gồm mức từng thấy qua snapshot và delta. Bybit dùng thứ tự update ID native và chấp nhận bước nhảy hợp lệ. |
| E026 | Phái sinh Binance và Bybit | Đã ghi mark, index, OI, funding và kỳ funding 4 giờ ở hai sàn. Binance premium có nguồn kline riêng. Bybit `XAUTUSDT-11DEC26` đang Trading, đáo hạn 11-12-2026 08:00 UTC, settle USDT và có một quan sát quote hai phía. Metadata chưa xác định multiplier. |
| E027 | Bybit Options và Derive | Bybit duyệt hết 5 trang, 486 bản ghi trong đó 420 đang Trading và chưa đáo hạn, khớp 420 ticker. Có 365 báo giá hai phía và 227 OI dương. Hai mã put gần ATM có phiên L25 gồm snapshot và delta, thu cùng phiên trade/depth Bybit Perpetual. Tape quyền chọn ghi nhận một giao dịch ở strike khác. Derive xác minh XAUT/USDC và kỳ hạn của một mã, chuẩn hóa ticker và 25 bản ghi giao dịch, kiểm 13 khung snapshot sổ hai phía trong mẫu độc lập. |
| E028 | Độ phủ đồng thời và L2 lịch sử | Ghép as-of 294 báo giá BBO Binance Spot/Bybit Spot theo đồng hồ nhận, ngưỡng một giây, độ lệch cặp lớn nhất khoảng 358 ms. Có 37/14 giao dịch tương ứng trong cửa sổ. Tardis trả redirect HTTPS từ endpoint mẫu đủ điều kiện sang đích ngoài allowlist. Người vận hành chọn tiếp tục các nguồn hiện có. Bybit public không có danh mục orderbook ở đường dẫn đã thử. |

Phiên smoke đầu gặp tranh chấp SQLite khi có tiến trình ghi khác. Các chunk đã commit được giữ và phiên chính được chạy lại với một tiến trình ghi. Bản sửa cô lập lỗi khóa ở tuyến gặp lỗi. Kiểm schema thật cũng phát hiện Bybit Option WS dùng `bidPrice`, `bidSize`, `bidIv` và các trường phía bán tương ứng, khác tên trường REST. Sau bản sửa, hai ticker stream có 126 và 144 hàng với giá/lượng hai phía. Không có timestamp riêng cho tuổi của từng báo giá. Đồng hồ publication, receive và availability lưu riêng.

Các họ quan sát cơ chế vẫn chịu giới hạn hợp đồng v1. Sổ MBP tổng hợp không xác định hủy lệnh cá nhân, hàng đợi MBO hay thanh khoản ẩn. Dữ liệu quyền chọn và OI công khai không xác định vị thế có dấu hay giao dịch hedge của dealer.

[Manifest nghiệm thu](evidence/real-data-acceptance-2026-12-07.json) · [Độ phủ nghiệm thu](evidence/accepted-coverage-2026-12-07.json)

**E029 — Nghiệm thu bổ sung và bàn giao.** Bybit Perpetual có 72252 dòng archive ngày 2026-12-01 UTC, timestamp giây thập phân, 0 ID trùng, 0 lần timestamp lùi theo thứ tự tệp. CRC gzip và SHA-256 cục bộ đã kiểm. Nguồn không cung cấp checksum archive. Chuẩn hóa 420 hàng chain Bybit từ raw đã lưu. Tổng cộng 9/9 kết nối cho cùng kết quả phát lại. SQLite integrity check đạt. Kiểm 10457 chunk, 12460 envelope và lineage của toàn bộ Parquet, dùng 33256230 byte trên hạn mức 1073741824 byte.

Soak Binance USD-M có elapsed 902.476 giây theo trình điều phối. Manifest ghi thời gian thực, payload, trạng thái và stop reason riêng từng tuyến. Thanh lý ghi nhận SUBSCRIBED_NO_EVENT_OBSERVED. 21/24 năng lực có mẫu thật, 20/24 qua pipeline và 13/18 họ có đủ đầu vào nghiệm thu trùng cửa sổ. G7/G8 giữ NOT_RUN.

## Nghiệm thu Data Foundation cuối

**E030 — Tái kiểm kho và bằng chứng đã công bố.** Checkout bắt đầu tại `81520b9cda57a6b5ec5affeefa4d01b36f483430`. Kho cũ vẫn hiện diện. Đã kiểm 10.457 chunk raw cũ, chỉ mục byte-for-byte, mọi payload hash, bản ghi SQLite tương ứng và 87 artifact cũ. Kích thước kho lúc bắt đầu là 33.256.230 byte. SQLite đã thêm bản ghi của phiên mới, vì vậy hash tệp SQLite cuối được ghi riêng. Các hash raw và Parquet cũ giữ nguyên. Định danh nguồn của vòng capture mới độc lập với phiên cũ.

**E031 — Nguyên nhân bốn sai khác volume Binance USD-M.** Đã lấy archive giao dịch lẻ `XAUTUSDT-trades-2026-12-01.zip` chính thức, dài 1.104.470 byte, SHA-256 `15b14034c775bbc54d4e740d3cf98c2b9683bedfa7500eece2468784ccbe013d` khớp checksum nguồn. Đối chiếu 114.770 execution với 55.685 aggTrade theo dải ID, giá, phía maker và tổng lượng. Không có nhóm thiếu execution hoặc execution không thuộc nhóm. Dùng timestamp execution gốc thì cả 1.440 M1 khớp volume và số giao dịch.

- Nhóm `16103659`, ID `31099565–31099571`, có timestamp aggTrade ở 02:27 UTC. Hai execution sau mốc 02:28 cộng 0,401 XAUT. Tổng theo timestamp aggTrade ghi toàn bộ nhóm vào phút trước.
- Nhóm `16126489`, ID `31148170–31148180`, có timestamp aggTrade ở 12:45 UTC. Các execution sau mốc 12:46 cộng 0,346 XAUT. Tổng theo timestamp aggTrade cũng ghi toàn bộ nhóm vào phút trước.

Bốn chênh lệch −0,401/+0,401 và −0,346/+0,346 của phép tính từ aggTrade được giữ nguyên. M1 dùng UTC millisecond, khoảng nửa mở đến biên phút tiếp theo. Phép kiểm không đổi timestamp, phân bổ lại volume hay sửa raw. Tái lập bằng `scripts/audit_usdm_volume.py --executions <zip trong kho>`. [Đặc tả archive công khai](https://github.com/binance/binance-public-data#futures)

**E032 — Audit thời điểm đủ đầu vào L2.** Bước lùi 392.020.154 ns trong soak USD-M trước là thứ tự replay nạp snapshot REST trước delta WebSocket đã nhận sớm hơn. Delta này ở trạng thái `before_snapshot`. Giữ toàn bộ `receive_ts_ns`; trường mới `input_ready_ts_ns` là mốc sớm nhất mọi đầu vào đã có mặt ở runtime. Mốc này không lùi trên 4.672 sự kiện của phiên cũ. `available_ts_ns` vẫn null. Snapshot tham chiếu có 1.000 mức mỗi phía. Đến cuối phiên còn 403/474 mức snapshot chưa nhận cập nhật tương ứng. BBO hợp lệ trong mẫu kiểm không vượt biên giá snapshot; chưa có bằng chứng mọi mức sâu vẫn đại diện cho toàn bộ sổ sàn. Audit cùng canonical key và namespace ID trên các kết nối cũ thấy 12 bản lặp đồng nhất, không có bản lặp mâu thuẫn.

**E033 — Phân biệt các đồng hồ quyền chọn.** Ticker, matching-engine book, clock nhận, độ trễ quan sát và age riêng của báo giá được giữ ở các trường riêng. Chỉ đính kèm quan sát L25 khi cùng canonical key, cả bốn giá/lượng top trùng nhau, book đã có mặt và cách ticker tối đa 500 ms. Không lấy timestamp phát bản tin hoặc mốc book để điền native quote age. Khối lượng hiển thị không bảo đảm thực thi và spread được tính trên trung điểm premium.

Tardis giữ `BLOCKED_PENDING_HOST_APPROVAL`; `s3.us-east-1.wasabisys.com` không có trong allowlist hiệu lực. Không tải lại mẫu. [Quy trình Tardis](docs/RECOVERY.md#bàn-giao-riêng-tardis-historical-l2)

**E034 — Soak đồng thời, nến đóng và overlap.** Phiên yêu cầu 900 giây. Trình điều phối thực tế 902.080 giây gồm thiết lập/đóng kết nối. Bảng bên dưới tách thời gian và lý do dừng theo kết nối. Tổng thời gian book hợp lệ dùng các đoạn đã kiểm và bỏ qua khoảng chờ quá 2 giây và các publication quá cũ; thống kê này phân biệt với elapsed và với khoảng đầu–cuối toàn phiên.

| Topic | Khung | Stop | Elapsed giây | Book có thể dùng giây | Trade chuẩn hóa |
|---|---:|---|---:|---:|---:|
| xautusdt@aggTrade | 497 | DEADLINE | 902.036 | — | 496 |
| xautusdt@depth@100ms | 4210 | DEADLINE | 902.078 | 898.320 | — |
| publicTrade.XAUTUSDT | 444 | DEADLINE | 901.312 | — | 526 |
| orderbook.50.XAUTUSDT | 10000 | MESSAGE_CAP | 572.517 | 565.512 | — |
| allLiquidation.XAUTUSDT | 45 | DEADLINE | 901.220 | — | — |
| tickers.XAUT-8DEC26-3750-C-USDT | 1211 | DEADLINE | 901.245 | — | — |
| orderbook.25.XAUT-8DEC26-3750-C-USDT | 788 | TRANSPORT_FAILURE | 738.350 | 342.979 | — |
| orderbook.25.XAUT-8DEC26-3750-C-USDT | 259 | DEADLINE | 161.935 | 105.884 | — |
| publicTrade.XAUT | 62 | DEADLINE | 901.266 | — | 0 |

- binance có 22 nến REST đã đóng; 14/14 phút cùng scope khớp OHLCV từ tape. Bỏ 0 revision mâu thuẫn.

**E035 — Quote và L25 cùng mã.** Chọn XAUT-8DEC26-3750-C-USDT từ 35 ứng viên có báo giá hai phía và hoạt động tape gần nhất. Phiên sau chọn có 1166 ticker, 1166 hai phía và 0 trade đúng mã. 314 ticker có top L25 tương ứng trong 500 ms và 314 hàng ghép có clock matching engine. Có 1166 quan sát độ trễ publication; 0 quan sát age quote native. Trung vị spread là 1415.094339622642 bps của premium. Thanh lý là SUBSCRIBED_NO_EVENT_OBSERVED.

**E036 — Kiểm tra Bybit OHLC và transport L50.** Cả 14 phút Bybit có close và volume trùng tape. Open chính thức bằng close chính thức phút trước ở 14/14 phút. High/low chính thức bằng extrema của tape cộng giá close phút trước ở 14/14 phút. Đây là mẫu quan sát về định nghĩa nến, chưa phải bằng chứng đặc tả chung. Giữ riêng kết quả nhà cung cấp và trade-only; các phút này không được dùng làm neo bar chồng lấn. Một phản hồi candle có HTTP 200 nhưng retCode 10006 đã được giữ ở raw và loại khỏi danh sách nến chuẩn hóa.

L50 dùng ping protocol có sẵn hoặc chỉ ping cấp ứng dụng đều nhận 2.844 frame book, ACK và năm pong ứng dụng trong phép đối chứng 120 giây. Chưa quy nguyên nhân ngắt của phiên đồng thời cho heartbeat. Phiên L50 cô lập được dừng khi phát hiện publication backlog; raw đã commit và ranh giới CANCELLED được giữ. Phép thử ghi theo lô đầu tiên trong namespace cũ cũng dừng khi backlog kéo dài. Điều kiện khôi phục cuối sử dụng lô tối đa 24 bản tin hoặc 120 ms, duyệt dung lượng bằng scandir và namespace riêng với ngân sách 128 MiB nằm trong ngân sách tổng 1 GiB. Thời gian, stop reason và số frame từng lần thử nằm trong manifest.

**E037 — Bàn giao.** 21/24 năng lực có mẫu thật, 20/24 qua pipeline và 16/18 họ có đầu vào nghiệm thu trùng cửa sổ. Kho dùng 71084205 byte/1 GiB. Các đường dẫn, hash, số hàng, clock, ID run, ngưỡng as-of, các điểm neo và trạng thái từng cổng có trong [manifest](evidence/final-data-foundation-2026-12-07.json) và [ma trận](evidence/final-coverage-2026-12-07.json). G7 và G8 giữ NOT_RUN.

Phiên tải đồng thời trước khi sửa ghi 3 trade đúng cùng mã quyền chọn. Phiên khôi phục giữ đúng mã và nhận tape công khai theo underlying, nhưng có 0 trade đúng strike trong cửa sổ mới. Không ghép trade của lần trước vào lần khôi phục để hoàn thành F08/F09. Dữ liệu Derive XAUT/USDC được chuẩn hóa lại từ raw cũ theo schema clock mở rộng và vẫn là bằng chứng bổ sung độc lập.

## Hồi quy khắc phục V2

**E037 · Replay và kiểm dữ liệu V2.** Run `remediation-v2-bb012a5648474b448dc85e88bc9dc369` dùng archive và sáu kết nối đã cấp quyền. Kết quả 114.770 execution khớp volume/count của 1.440 M1, tái phát 20.146 BBO và 167.266 mức checkpoint. Parquet mới có đường dẫn riêng ngoài Git, tổng kho sau run 83.964.207 byte trên 1 GiB. Không thu thêm payload. [Manifest hồi quy](evidence/remediation-real-data-v2.json)

**E038 · Coverage theo artifact và điều kiện epoch.** Strict verifier đọc schema, identity, lineage và xây lại neo từ tape/L2. 83 quan sát được nghiệm thu so với 116 khai báo của bảng cũ. Tổng 21/24 mẫu, 20/24 pipeline, 16/18 họ, F01 306, F05/F18 454 neo. 1.166 ticker Bybit có 314 L25 link và 0 dòng tuổi quote native. [Coverage V2](evidence/remediation-coverage-v2.json)

**E039 · Crash consistency và giới hạn quota.** 62 test đạt trong đó có kiểm crash ở bốn biên, ghi SQLite lỗi, file thiếu/hỏng, quota staging/journal, writer cạnh tranh và collector dừng khi hết quota. Kho phiên giữ hash manifest cũ. Đây là retest của tác nhân triển khai. G7/G8 giữ NOT_RUN. [Test](evidence/remediation-test-results-v2.json) · [Phát hiện](evidence/remediation-findings-v2.json)

## Bằng chứng Observatory V1

**OEV01 · Dataset offline**. Mười hai nhóm có 30.093 dòng đo, 5.502 state và 3.667 hồ sơ ứng viên ở 16 họ. F08/F09 abstain. Case và đường giá sau neo tách bảng. Raw input lấy từ kho được cấp phép và hash hai SQLite Foundation vẫn khớp. [Artifact summary](evidence/observatory-v1.json)

**OEV02 · Temporal và terminal**. 75 test đạt, gồm 62 test cũ. Replay archive một giờ khớp 302 measurement, 81 state và 1.218 đánh giá với cùng cửa sổ của build cả ngày. Chromium kiểm bản thật và fixture qua loopback, 12 workspace, case export, con trỏ và chế độ 390 px. [Nghiệm thu](docs/OBSERVATORY_ACCEPTANCE.md)

## Ứng viên đóng gói Observatory

Mã thực chạy `85547624a99b3052eb4fc748a9bd06a2f207226e`. Bộ test Linux trả 0 và đạt 85/85. Fixture có 2.366 dòng đo, 360 trạng thái và 312 case ứng viên. Dataset thật tổng hợp 47.898 dòng đo, 10.720 trạng thái và 4.455 case ứng viên. Replay cửa sổ Binance USD-M đối chiếu theo `anchor_ns` với run cả ngày cho kết quả trùng toàn bộ 302 dòng đo, 81 trạng thái và 1.218 đánh giá sau khi bỏ timestamp xử lý. Hai checksum SQLite nguồn khớp hồ sơ đã đóng băng. Ảnh công bố lấy từ fixture. Trạng thái G7/G8 và O5/O6 vẫn `NOT_RUN`.

[Manifest nghiệm thu đóng gói](evidence/productization-v1.json) · [Báo cáo](docs/PRODUCTIZATION_REPORT.md)

## Kiểm khi chốt repository cho IDE

Trên Linux x86_64 với Python 3.12.14 và uv 0.13.9, ứng viên bàn giao chạy các lệnh sau:

| Lệnh | Kết quả trước khi commit |
| --- | --- |
| `uv sync --locked --python 3.12` | Exit 0. Môi trường khớp lock. |
| `uv run --locked python scripts/check_contracts.py` | Exit 0. 18 đặc tả họ, 24 năng lực, 14 phép kiểm REST theo hợp đồng. |
| `uv run --locked python -m unittest discover -s tests -v` | Exit 0. 85/85 test đạt. |
| `uv run --locked python scripts/check_release_tree.py` | Exit 0. Các tệp staged qua phép kiểm kiểu artifact và mẫu credential. |
| `UV_OFFLINE=1 bash start.sh fixture` | Exit 0 cho lượt kiểm HTTP. Trang chính trả 200, `/api/health` trả `OK` và `synthetic`. Tiến trình được dừng sau kiểm. |

Release tree checker dựa trên tên, loại tệp và một số mẫu credential. Đối chiếu thêm danh sách staged, nội dung tài liệu mới và quy tắc ignore; các mục bị bỏ qua quanh checkout là môi trường ảo, cache Python và log probe cục bộ. Không có workflow thực thi bắt buộc chỉ nằm trong Cloud. Kho thật chỉ được kiểm kê và đối chiếu hash. Kết quả clone lại từ GitHub và SHA cuối được ghi ở draft PR #2. [Kiểm kê dữ liệu](docs/DATA_RECOVERY_INVENTORY.md)
