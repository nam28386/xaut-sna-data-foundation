# XAUT SNA · Kiểm tra kỹ thuật ứng viên G7

## Quyết định theo mục đích sử dụng

| Mục đích | Khuyến nghị | Ranh giới phát hành |
|---|---|---|
| A · Tiếp tục thu lịch sử và live | CONDITIONAL_ACCEPTANCE | Thu ngắn có giới hạn cho nguồn đã được cấp quyền, theo dõi lỗi nguồn, cap, publication backlog và dung lượng tổng. Giữ raw ngoài Git và truy dấu từng kết nối. |
| B · Replay offline tái lập | ACCEPTED_FOR_SCOPE | Playback trên sáu kết nối đối chiếu và archive đã kiểm. Áp khóa metadata, epoch và mask BBO, gap, depth frontier. Giữ tách phiên và clock. |
| C · Phát triển Measurement Engine dùng chung | CONDITIONAL_ACCEPTANCE | Phát triển offline lớp đọc và phép đo mô tả trong ma trận readiness. Trước khi chia sẻ feature, cần kiểm ràng buộc coverage theo row, quality mask, chống lặp và thời điểm feature thật có thể dùng. |
| D · Triển khai toàn bộ 18 SNA Behavior Families | REJECTED | Chưa đủ để phát hành cả 18 họ. Có thể dùng dữ liệu đã audit để nghiên cứu input mô tả. F08/F09 thiếu đồng cửa sổ quote đủ chất lượng và trade cùng mã. F01/F11 thiếu bằng chứng cho diễn giải nhân quả. |
| E · Vận hành persistent 24 giờ | INSUFFICIENT_EVIDENCE | Bằng chứng tối đa là soak điều phối 902,08 giây. G8 cần lần chạy được cấp phép cùng telemetry theo nguồn, kiểm crash recovery, retention và quota. |

Cuộc kiểm tra kỹ thuật đã thực hiện xong. Cùng tác nhân từng tham gia triển khai và công bố ứng viên trong phiên này đã thực hiện cuộc kiểm tra, nên điều kiện độc lập của hợp đồng chưa đạt. **G7 chính thức giữ NOT_RUN**. Quyền phê duyệt phát hành thuộc người vận hành.

## 1. Định danh và tái lập

- Checkout vật lý `/workspace/xaut-sna-data-foundation`, nhánh `xaut/final-data-foundation-acceptance`. `pwd`, `git status`, `git branch --show-current`, `git rev-parse HEAD` và kiểm `git ls-remote` xác nhận worktree sạch và SHA local/remote `bbdef625f87be34ad9ffe2c6640b37cf81e93e81`.
- Revision tạo bằng chứng `31e0d3a43407057e6d800ce3d50536a2d43e9be8`. Diff đúng tám đường dẫn tài liệu và evidence: COVERAGE, EVIDENCE, HANDOFF, SOURCE_REGISTRY, RECOVERY, lessons và hai JSON evidence cuối. Hợp đồng, cấu hình, khóa dependency, mã và test giữ nguyên. Đã đọc bộ hồ sơ bàn giao, hợp đồng, cấu hình nguồn/họ, hướng dẫn integration/recovery và hai manifest cuối.
- Cloud `[định danh Cloud được giữ trong log của phiên]`, chính sách restricted đang thực thi. Mẫu được giữ từ phiên thu trước. Đợt kiểm tra này đọc kho đã được cấp quyền và Git metadata. Không mở probe nguồn thị trường mới, tải lại mẫu, đổi allowlist hay chỉnh ứng viên.
- Python 3.12.14, uv 0.13.9, SQLite 3.53.1. Dependency thực tế: pyarrow 24.0.0, duckdb 1.5.6, websockets 16.1.1, httpx 0.28.1, anyio 4.16.0, certifi 2026.11.20, h11 0.16.0, httpcore 1.0.9, idna 3.21, typing_extensions 4.16.0.

| Tệp | SHA-256 đã kiểm |
|---|---|
| DATA_CONTRACT.md | `c9992e048b81b706c4d59e6ceb73f0b4c7aadb0da2851f98de4cf29cf5d54402` |
| EVAL_CONTRACT.md | `462407e7fe27be5984813175e7239f6145d9c3502ed8d34c71208bccf8635a35` |
| configs/families.json | `6318555c36ad0f8174de8bf417c89f2f26d91b966e0ef64fe1059276d5b8654d` |
| configs/sources.json | `734ab0669c680dd9c6b89083a926250bab0013a0db7e8b36fa69357eab4d72ee` |
| configs/connectivity.json | `08b67080786aa601704cf3cbbbb878365bd69cea63ed2d687b59a4d31c37211d` |
| uv.lock | `5ffe49cf92dba38e663a3977401cdd7400a9590a38979fbdb0356a639a766d7c` |

SHA-256 manifest và báo cáo coverage đóng băng: `final-data-foundation-2026-12-07.json` = `c64ff927264f4dbe7539fcc7aa0ad16d03d89e0f68909dd3ad5195ff5f8828d7`, `final-coverage-2026-12-07.json` = `30822d4321e7d0be6d35a3f1cc97428970941db228fd679745f9c53aa9d1066c`.

| Lệnh | Exit | Quan sát |
|---|---:|---|
| `UV_OFFLINE=1 uv sync --locked --python 3.12` | 0 | Resolve 11, check 10. Dùng cache sẵn có. |
| `uv run --locked python scripts/check_contracts.py` | 0 | 18 họ, 24 năng lực, 14 nguồn. |
| `uv run --locked python -m unittest discover -s tests -v` | 0 | 43 test thực chạy, 0 fail, 0 skip, 0,430 giây. Tên từng test ở phụ lục. |
| `uv run --locked python scripts/report_coverage.py --manifest evidence/final-data-foundation-2026-12-07.json --verify-local` | 0 | JSON đầu ra và báo cáo đóng băng giống từng byte. |
| `uv run --locked python scripts/audit_usdm_volume.py --executions /workspace/scratch/xaut-real-acceptance/store/real/audit/XAUTUSDT-trades-2026-12-01.zip` | 0 | Khớp volume và số execution của 1.440 M1. |
| `UV_OFFLINE=1 uv run --locked python <script chẩn đoán>` ở checkout, script ngoài Git | 0 | `raw_audit.py`, `volume_oracle.py`, `book_oracle.py` + `joins_oracle.py`, `source_oracle.py`, `determinism.py`, `adversarial.py`. Với hai script import ứng viên, `PYTHONPATH="$PWD"`. Sáu thử nghiệm adversarial ghi nhận hành vi dự kiến thách thức hệ thống. |

Test sẵn có kiểm snapshot bridge, zero deletes, gap, sai instrument, hash fail, raw-before-monitor, tính idempotent, schema đơn vị và clock, data future, quote age null và các nguồn bị proxy chặn. Fixture coverage chủ yếu kiểm tính nhất quán của khai báo. Fault giữa publish file và commit, BBO một phía, scope hai leg, as-of qua gap và staging quota cần phép kiểm bổ sung. Các script chẩn đoán có lần chạy nháp vấp giả định ID USD-M liên tục, tên trường WS và key provenance. Đã sửa script ngoài checkout theo payload thật, rồi chạy lại các phép kiểm. Không đổi fixture, ngưỡng hay candidate.

## 2. Kho và provenance

Kho `/workspace/scratch/xaut-real-acceptance/store` truy cập được. Dùng SQLite immutable read-only, hashlib, gzip/ZIP, pyarrow và DuckDB, không dùng RawStore để xác thực raw. Hai SQLite trùng hash đã đóng băng và `PRAGMA integrity_check=ok`. Quét 25.286 chunk vật lý, 25.281 hash phân biệt, 41.164 envelope và payload hash. Namespace `real` có 18.676 chunk, `verified-run/real` có 6.610. Không mất file, orphan hoặc lỗ ingest sequence trong các stream đã ghi. 5 hash có bản vật lý ở hai namespace. Chỉ số ingest được gán sau `recv()`, do đó không tự chứng minh nguồn phát đủ frame.

Xác minh 152 artifact gồm 146 Parquet, 614.061 dòng vật lý và 6 archive. DuckDB đếm độc lập 614.061 dòng. Đọc schema theo artifact và đối chiếu 615.202 địa chỉ lineage, có kiểm instrument khi envelope mang khóa. Không thấy lỗi ref hoặc xung đột key trong tập này. Một số dạng book/checkpoint lưu theo hai version schema. Đọc theo header từng file, các hàng cũ có thể thiếu cột readiness. Kiểm trùng native ID trong từng bảng theo instrument version và native scope không thấy trùng trong danh mục Parquet. Đối chứng raw độc lập tìm lại 12 lần lặp đồng nhất và 0 mâu thuẫn giữa các session Bybit linear cũ, với 814 ID phân biệt theo scope. Tập cũ kiểm thêm 1.281 ID Binance USD-M và 22 Bybit Spot, không thấy lặp trong các kết nối tương ứng. Tập hợp dataset và chính sách khử trùng là hai lớp kiểm khác nhau.

Archive Binance Spot giữ µs, USD-M giữ ms, Bybit giữ giây thập phân, tất cả chuẩn ra ns. Tape core có lượng XAUT theo scope đã lưu. Metadata option và OI Bybit có trường unit null. Dung lượng thực 71.084.205/1.073.741.824 byte, khoảng 6,62%. Mẫu thật ngoài Git và tách namespace với fixture. Kiểm danh mục commit không thấy file dạng archive, CSV, Parquet, SQLite hay credential file theo đuôi tên thông dụng. Không có chứng cứ secret scan toàn bộ lịch sử hoặc cưỡng chế retention sau phiên. Provenance/hash kiểm tính toàn vẹn của bản lưu hiện tại. Archive Bybit có CRC và SHA cục bộ, không có checksum từ nhà cung cấp. Chi tiết tại `raw.json`, `raw.log`, `source.log`.

## 3. Binance USD-M và lịch sử bổ sung

Oracle riêng đọc CSV gốc, kiểm ZIP và provider checksum, dùng số thập phân chính xác và khoảng nửa mở `[open_ms, open_ms+60000)`. Có 114.770 execution ID duy nhất và 55.685 aggTrade ID duy nhất. Các nhóm nối đúng dải ID, cùng giá, cờ buyer-maker và tổng lượng. Mỗi execution xuất hiện đúng một nhóm. Có 28 vị trí ID bỏ qua trên toàn span ID, nhưng join archive và kline không có execution bị bỏ ngoài. Tất cả 1.440 phút khớp OHLC, volume, taker-buy volume và execution count. Giữ timestamp gốc ở toàn bộ 55.685 aggTrade chuẩn hóa.

| Nhóm | ID constituent | Timestamp đầu → cuối, ms | Phía chủ động | Phân bố qua phút |
|---|---|---|---|---|
| 16103659 | 31099565–31099571 | 1796092079948 → 1796092080044 | BUY | 5 execution/0,564 XAUT trước biên, 2/0,401 sau biên |
| 16126489 | 31148170–31148180 | 1796129159960 → 1796129160044 | BUY | 2 execution/0,008 XAUT trước biên, 9/0,346 sau biên |

Timestamp aggregate đúng timestamp execution đầu trong tập đối chứng. Chia phút theo timestamp aggregate đưa hai phần sau biên về phút trước. Chênh lệch official trừ aggregate là −0,401/+0,401 và −0,346/+0,346 XAUT. CVD theo phút dùng aggregate sẽ đẩy sớm các lượng BUY tương ứng. Trade intensity từ 55.685 aggregate đếm nhóm, còn execution intensity đếm 114.770 lần thực thi. Volume bars có thể cắt ngưỡng tại vị trí khác vì lượng được gộp. Chọn một tape cho mỗi phép đo và giữ namespace ID. Phép đối chiếu này giải thích trọn bốn sai khác của ngày 01-12-2026 UTC. Điều kiện ngoài ngày mẫu cần kiểm riêng. `volume.json`, `volume_oracle.log`.

Archive Spot có 1.440 M1, 27.471 aggTrade và volume khớp, gồm 1.410 phút có tape và 30 phút lượng bằng 0. Archive Bybit perpetual có 72.252 giao dịch, ID duy nhất và nằm đúng ngày UTC. Bộ live riêng Binance và Bybit có 496 aggregate và 526 trade, kiểm lại từng ref, instrument, side, quantity và timestamp với raw. Trong 22 nến Binance live đã đóng có 14 đối chiếu OHLCV đúng với tape, kiểm nguồn URL gắn đúng symbol. Bybit 14 phút được bàn giao có close/volume bằng tape và open bằng close phút trước. Quy tắc nến Bybit trong mẫu là giới hạn khi dùng chart official và tape song song. `source.log`, `book.log`, `EVIDENCE.md:159`.

## 4. L2, temporal integrity và vận hành

Oracle dùng map Decimal theo level, thứ tự gốc, size tuyệt đối và xóa khi 0. Binance Spot chờ bridge bao `lastUpdateId+1`, USD-M dùng cửa sổ đầu chứa `lastUpdateId` rồi kiểm `pu`. Bybit dùng snapshot WS, giữ `u`, `seq`, `cts`, `ts` riêng và chấp nhận ID nhảy trong session. Sổ crossed/locked phải bị loại và trạng thái đứt kết nối cần bootstrap lại. Test đóng băng thực chạy các tình huống gap, out-of-order, duplicate/restart, crossed và resync. Oracle thật đối chiếu giá, lượng hai phía, thời gian và checkpoint theo raw ref, thêm hai lần replay candidate so hash canonically serialised trong bộ nhớ cho từng kết nối. Các hash mới là hash stream chẩn đoán, độc lập với định dạng hash Parquet đã công bố.

| Kết nối | BBO khớp | Checkpoint đầy đủ khớp | Phạm vi thời lượng |
|---|---:|---:|---|
| Binance Spot cũ | 296 | 3 | 85,883 s đầu–cuối, 82,783 s sau cắt gap 2 s |
| Binance USD-M cũ | 4.668 | 47 | 898,310 s |
| Binance USD-M cuối | 4.209 | 22 | 898,320 s hợp lệ |
| Bybit linear L50 cuối | 9.971 | 50 | 570,151 s đầu–cuối, 565,512 s hợp lệ, cap 10.000 frame |
| Bybit option L25 trước ngắt | 751 | 4 | 738,350 s elapsed, 342,979 s hợp lệ, TRANSPORT_FAILURE |
| Bybit option L25 nối lại | 251 | 2 | 161,935 s elapsed, 105,884 s theo gap, 105,862 s sau publication mask, snapshot mới |

Tổng 20.146 BBO và 128 checkpoint có 167.266 dòng level khớp. Không có crossed, locked hay một phía trong tập valid đối chứng. USD-M cũ còn 403/474 mức bid/ask snapshot chưa được cập nhật đến cuối, USD-M cuối còn 516/562. Top hợp lệ không vượt frontier giá snapshot trong hai mẫu. Mức giữ lại là trạng thái ngầm theo protocol trong phạm vi đã biết, tuổi hoặc toàn bộ độ sâu sàn chưa được chứng minh. Reconnect option thực được xác nhận bằng hai connection và snapshot riêng. Fixture Bybit có seq hồi quy nhưng u tăng được chấp nhận. Cần đặc tả hoặc trace hợp lệ trước khi kết luận lỗi trong production.

Bước lùi cũ đúng **392.020.154 ns**. Snapshot REST nhận tại `1796636255472398412`, frame trước snapshot theo native ID nhận sớm hơn nhưng xếp sau snapshot để dò bridge. Frame đó bị loại `before_snapshot`. Replay đối chứng tính max receipt của các input đã dùng; inequality giữ trên BBO, không đẩy mốc readiness về trước snapshot. `available_ts_ns` null. Điểm bảo toàn thời gian được kiểm thêm bằng fixture và so giá trị input-ready trên artifact schema mới. REST snapshot tự có `RECOVERING` interval với end null và connection riêng, nên join quality theo instrument mà bỏ epoch/role sẽ mơ hồ. `book.log`, `determinism.log`, G7-02/03/06.

Clock hợp đồng giữ event time (Spot chỉ có E trong depth mẫu), exchange publication, local receive, input-ready, feature available và decision time. `input_ready_ts_ns` là cận dưới quan sát; còn cần thời gian parse, dựng sổ và phân phối feature. Không có decision time trong mẫu. 500 ms là tuổi quan sát top ở thời điểm join, 1,5 s lọc publication lag, 700 ms chặn publication đi trước giờ nhận quá xa. Sáu RTT riêng nằm khoảng 256,252–675,907 ms, cận offset quan sát −109,305 đến +571,550 ms. Đây là mẫu REST bị ảnh hưởng bởi bất đối xứng tuyến, timestamp granularity và drift. Không suy chuẩn đồng hồ matching engine xuyên sàn, tuổi resting quote, mức mất frame nguồn hay lead–lag nhân quả. Backward as-of chặn future và mã sai khi dùng đúng khóa, cần quality mask ngoài API để loại gap. Nến REST closed theo guard 700 ms và biết thời điểm nhận. Tách clock live với archive và version metadata, không mang tick cũ qua mốc đổi logic/phiên.

Collector dùng WS max queue 16, frame 1 MiB và giới hạn buffer snapshot 32. Batch depth tối đa 24 hoặc 120 ms, hai frame đầu flush sớm. Chunk và boundary được commit trước replay, backoff giới hạn khi lỗi transport/continuity, dừng khi policy/provider/rate limit hoặc cap. Vẫn ghi đồng bộ SQLite, fsync và scan quota trong vòng async; publication backlog đã xuất hiện ở các đợt trước. Kho hiện sạch và các fixture locking/concurrency đã đạt, nhưng fault-injection tái hiện raw orphan và staging quá quota. Bảo toàn dấu vết nguồn, rotation và checksum hiệu lực trong mẫu. Crash recovery/retention toàn runtime, loss trước `recv()` và scheduling bền chưa chứng minh. Elapsed của điều phối 902,08 giây lấy từ manifest, đối chứng lại thời lượng per-source bằng raw. G8 giữ NOT_RUN.

## 5. Options và dữ liệu còn thiếu

Oracle kiểm 5 trang Bybit có cursor phân biệt và cursor cuối rỗng, 486 mã XAUT duy nhất. Mã chọn `XAUT-8DEC26-3750-C-USDT` có base XAUT, premium quote/settle USDT, CALL, strike 3750 và expiry `1796716800000` ms. Lot step 0,1 không xác nhận contract multiplier. Ticker WS dùng bid/ask/top size và `markPriceIv` theo schema riêng, giữ native chain metadata và unit chưa biết. Toàn bộ 1.166 hàng ticker hai phía khớp raw về giá/lượng, IV, delta/gamma/vega/theta, OI và publication. 314 match L25 có đủ hai giá/lượng đúng key, book đủ đầu vào trước ticker, recency ≤500 ms, publication guard và span không qua khoảng trống >2 s. Mọi book link có matching engine clock checked. Bỏ mask span làm 397 match. Có 0 quote age native và 0 trade cùng mã tại phiên, tape có 19 bản ghi ở 16 strike khác. Tách trade ở capture trước, tránh ghép strike khác. Ticker lag và recency L25 giữ riêng, trường thiếu giữ null.

Derive `XAUT-20261225-3700-C` có clock expiry giây, ticker ms, quote USDC theo metadata, settle và multiplier chưa rõ. Mẫu cuối kiểm đọc có `EMPTY_QUOTE`, native quote age null và publication lag 1.961.883.730 ns. Số 0 ở giá rỗng do nguồn mang, các trường thiếu vẫn null. Snapshot chu kỳ, tape và ticker cũ kiểm trong phạm vi riêng, không đưa vào 314 match Bybit. Dùng OI/IV/Greeks làm context native theo strike, expiry và venue khi chất lượng cho phép. F08/F09 PARTIAL, mức công khai hiện tại chưa nhận diện hedge flow, signed dealer inventory hay signed net GEX.

Bốn năng lực chưa pipeline-accepted:

- `option_quotes` có mẫu thật, thiếu quote age native/contract units và cùng cửa sổ với trade cùng mã. Khớp book hỗ trợ tính nhất quán, quote age cần bằng chứng nguồn.
- `historical_l2` giữ `BLOCKED_PENDING_HOST_APPROVAL`. Redirect Tardis HTTPS sang `s3.us-east-1.wasabisys.com` nằm ngoài allowlist hiện hành. Kiểm lại quyền mẫu, redirect host/path, CRC, header và timestamp/đơn vị, replay snapshot/deletion/censor rồi mới nâng trạng thái theo `docs/RECOVERY.md:19-26`. Case mining lịch sử hiện dùng được OHLCV/tape, thiếu đường diễn biến L2 để rà vacuum, OFI, withdrawal/replenishment hay resilience.
- `liquidations` giữ `SUBSCRIBED_NO_EVENT_OBSERVED`. 45 frame phiên cuối gồm control và không có event payload hợp lệ. Không suy tổng liquidation hay thị trường không phát sinh thanh lý từ mẫu.
- `external_event_reference` giữ `NOT_RUN`. F01/F11 đủ input đồng quan sát theo mẫu nhưng chưa cô lập được tác nhân thông tin, GC/USD/lãi suất, hoặc thứ tự nhân quả. Hai hạn chế nguồn tùy chọn này không hủy chấp nhận replay offline.

## 6. Độ phủ năng lực

Báo cáo đóng băng và bản sinh lại có **21/24 mẫu thật, 20/24 pipeline-accepted, 16/18 họ có đầu vào trùng phạm vi**. Audit chứng thực các artifact và đối chiếu độc lập đầu vào cốt lõi. Trạng thái `ACCEPTED_SAMPLE` là mức giới hạn của hợp đồng mẫu, dựa một phần vào cờ khai báo khi chạy reporter. Cột đối chứng nêu bằng chứng xem lại và mức công bố thích hợp.

| Năng lực | Trạng thái báo cáo | Đối chứng và giới hạn |
|---|---|---|
| instrument_meta | ACCEPTED_SAMPLE | Metadata/parquet có lineage và version. Hợp đồng cần giữ unit, effective time null khi chưa xác minh. |
| bars | ACCEPTED_SAMPLE | 1.440 M1 mỗi thị trường Binance theo archive. 22 nến Binance live đã đóng, 14 khớp OHLCV với tape. |
| trades | ACCEPTED_SAMPLE | 496 Binance aggTrade, 526 Bybit live, đối chiếu ID/giá/lượng/clock. Execution tape có scope riêng. |
| signed_trades | ACCEPTED_SAMPLE | Kiểm maker→taker và side Bybit; tránh aggregate/execution double-count. |
| bbo | ACCEPTED_SAMPLE | 20.146 BBO ở sáu kết nối; áp mask hai phía và epoch ở consumer. |
| l2_snapshot | ACCEPTED_SAMPLE | Binance bootstrap REST theo ID; Bybit WS mỗi session riêng; chất lượng snapshot không đại diện toàn sàn. |
| l2_delta | ACCEPTED_SAMPLE | Đồng oracle với state theo delta, deletion, checkpoint; gap chưa luôn có dấu ở nguồn. |
| mark_index | ACCEPTED_SAMPLE | Binance 905 mark, 900 index; Bybit 1/1 ở danh mục Parquet. Không dùng thay nhau. |
| oi | ACCEPTED_SAMPLE | Binance 1 điểm ghi XAUT, Bybit 6 điểm giữ đơn vị null. |
| funding | ACCEPTED_SAMPLE | Có trường 905 dòng Binance, 6 Bybit. Snapshot và chuỗi funding được diễn giải theo ngữ nghĩa nguồn. |
| liquidations | SUBSCRIBED_NO_EVENT_OBSERVED | Đăng ký có dấu, 0 event payload cuối. |
| cross_venue_quotes | ACCEPTED_SAMPLE | Reconstruct 340/113 neo hai leg cùng key từng sàn và settle USDT, 306 có thêm nến. Clock collector. |
| option_meta | ACCEPTED_SAMPLE | 486 mã Bybit, 5 trang, mã chọn rõ strike/expiry/type; multiplier null. |
| option_chain | ACCEPTED_SAMPLE | Lineage chain và ticker đã đọc; giá trị có mặt theo từng sàn và đợt chụp. |
| option_quotes | VERIFIED_SOURCE_SAMPLE | 1.166 hai phía, 314 match, age native 0 dòng. |
| option_iv_greeks | ACCEPTED_SAMPLE | 1.166 khớp raw cho bid/ask/mark IV và các Greek quan sát, chưa kiểm model theo venue. |
| option_oi | ACCEPTED_SAMPLE | 1.166 giá trị Bybit khớp raw; OI tổng công khai. |
| option_trades | ACCEPTED_SAMPLE | Trade native trong phạm vi nguồn đã khai, 19 print khác strike và 0 cùng mã trong phiên cuối. |
| option_l2 | ACCEPTED_SAMPLE | 1.002 BBO theo hai kết nối Bybit L25 cùng mã, kiểm reconnect và scope. Derive snapshot cũ riêng. |
| dated_futures_discovery | ACCEPTED_SAMPLE | Thấy bốn mã kỳ hạn Bybit trong metadata, gồm XAUTUSDT-11DEC26; chưa chứng minh curve. |
| historical_bars | ACCEPTED_SAMPLE | Binance Spot/USD-M một ngày hoàn tất, archive checksum và time unit đã tái kiểm. |
| historical_trades | ACCEPTED_SAMPLE | 27.471 Spot agg, 55.685 USD-M agg, 114.770 USD-M execution, 72.252 Bybit trades. |
| historical_l2 | BLOCKED_PENDING_HOST_APPROVAL | Tardis chờ host redirect, chưa có raw L2 lịch sử. |
| external_event_reference | NOT_RUN | Chưa có nguồn event đã xác minh và ghép clock. |

## 7. Độ phủ đồng thời theo họ

Từ raw và Parquet, oracle tái tạo chính xác tập timestamp của sáu phạm vi. Chọn quote cùng key đã đạt input-ready trước hoặc tại neo, còn trong span theo kết nối, có delta L2 đủ điều kiện và thỏa 500 ms, 1,5 s, 700 ms. Trade lấy đúng clock receive và publication qua guard. Cặp xuyên sàn dùng perpetual XAUTUSDT/USDT rõ venue, đối chiếu hành vi hai leg riêng. Nến phải đã nhận, đã đóng, đúng OHLCV với tape và trong cửa sổ cũ tối đa 70 giây theo receive, 100 giây sau bar close. Các giới hạn bar trên dùng để đối chiếu mẫu, hợp đồng không được sửa. Không gán input-ready thành available.

| Phạm vi live | Declared | Tái dựng | Chênh tập timestamp |
|---|---:|---:|---:|
| Binance local | 488 | 488 | 0 |
| Bybit local | 115 | 115 | 0 |
| Binance paired | 340 | 340 | 0 |
| Bybit paired | 113 | 113 | 0 |
| Binance closed | 454 | 454 | 0 |
| Binance cross + closed | 306 | 306 | 0 |

Số điểm ở mỗi họ dưới đây là hợp của các scope tương ứng, tránh đếm lặp cùng neo trong scope con. Đối chiếu riêng archive Spot một ngày UTC cho F06/F12–F17, giữ clock event và không nhập vào số neo live. Các span trong báo cáo chỉ mô tả đầu–cuối của tập mẫu, chất lượng theo thời gian còn có gap. Các neo không phải quan sát thống kê độc lập và độ phủ đầu vào không xác định detector có hiệu lực.

| Họ | Đầu vào yêu cầu | Neo live / lịch sử được kiểm | Giới hạn diễn giải và bước retest |
|---|---|---|---|
| F01 Information repricing | bars, signed_trades, bbo, cross_venue_quotes | 306 | Thiếu sự kiện công bố bên ngoài và clock ordering. Chỉ đồng quan sát. |
| F02 Liquidity vacuum/recovery | l2_snapshot, l2_delta, bbo, signed_trades | 603 | Proxy theo độ sâu quan sát. Censor gap/reconnect, cần lịch sử L2. |
| F03 Persistent execution | signed_trades, bbo | 603 | Proxy hướng và lặp; Binance live đếm aggregate. |
| F04 Absorption/exhaustion | signed_trades, l2_snapshot, l2_delta, bbo | 603 | Proxy thay đổi lượng hiển thị; kiểm frontier và khớp tape. |
| F05 Threshold/acceleration | bars, signed_trades, bbo | 454 | Hình học theo mẫu. Cần warm-up và continuity theo cửa sổ. |
| F06 Price acceptance/rejection | bars, trades | 454 + Spot UTC 1 ngày | Hình học; khác nhau về trade-only và nến Bybit. |
| F07 Inventory rotation | signed_trades, l2_snapshot, l2_delta, bbo | 603 | Quan sát tape và sổ, không nhận diện tồn kho tác nhân. |
| F08 Hedge-feedback amplification | option_meta, option_quotes, option_iv_greeks, option_oi, option_trades, signed_trades, bbo | 0 · PARTIAL | Thiếu option_quotes đã nghiệm thu, trade cùng mã và ký dấu vị thế. |
| F09 Hedge-feedback damping | option_meta, option_quotes, option_iv_greeks, option_oi, option_trades, signed_trades, bbo, l2_delta | 0 · PARTIAL | Như F08, thêm ràng buộc L2 đúng thời điểm. OI không xác định signed gamma. |
| F10 Flow exhaustion/reversal | signed_trades, bbo, l2_delta | 603 | Proxy; kiểm mask bid/ask và gap. |
| F11 Delayed cross-market transmission | cross_venue_quotes, bbo, trades | 453 | Đồng clock nhận, thiếu tham chiếu ngoại sinh và ordering matching engine. |
| F12 Re-initiation/competing scales | bars, signed_trades | 454 + Spot UTC 1 ngày | Hình học, cần warm-up đa khung. |
| F13 Compression & release | bars | 454 + Spot UTC 1 ngày | Hình học, cần nhiều giai đoạn để hiệu chuẩn. |
| F14 Pullback anatomy | bars, signed_trades | 454 + Spot UTC 1 ngày | Hình học, censor biên và kiểm lượng/timestamp. |
| F15 Reversal topology | bars, signed_trades | 454 + Spot UTC 1 ngày | Hình học, giữ phần follow-up tách khỏi mốc quyết định. |
| F16 Auction transition | trades, bars | 454 + Spot UTC 1 ngày | Proxy từ tape/bar; dữ liệu công khai không tách cơ chế vi mô riêng. |
| F17 Hierarchy conflict | bars | 454 + Spot UTC 1 ngày | Hình học; cần warm-up cho từng tầng và phiên. |
| F18 Wave maturity | bars, signed_trades, bbo | 454 | Proxy; kiểm BBO, continuity, warm-up và censor. |

## 8. Cổng và thứ tự kiểm lại

| Cổng | Đóng băng | Đánh giá kỹ thuật | Bằng chứng hoặc phần còn mở |
|---|---|---|---|
| G0 Hợp đồng | PASS | PASS | SHA, diff, hash hợp đồng, 18/24/14 và 43 test. |
| G1 Nguồn | PARTIAL | PARTIAL | Duyệt dữ liệu thật và pagination từ kho. Thiếu event liquidation và external reference. |
| G2 Lịch sử | PARTIAL | PARTIAL | Một ngày UTC đã kiểm, historical L2 bị chặn, mục tiêu 30 ngày chưa có. |
| G3 Live capture | PARTIAL | PARTIAL | Có raw và boundary, chạm cap, transport/reconnect và backlog. |
| G4 Replay | PARTIAL | PARTIAL | 6 session replay deterministic + semantic. BBO một phía và epoch mask cần xử lý; độ sâu có giới hạn. |
| G5 Storage | PASS | PARTIAL | Kho hiện tại qua kiểm hash, query, integrity/quota. Fault injection chưa đạt recovery và hard quota, kiểm secret/retention đầy đủ còn thiếu. |
| G6 Coverage | PARTIAL | PARTIAL | Tái lập 21/20/16 và tập neo đã kiểm. Reporter còn tin cờ và thiếu typed lineage/role. |
| G7 Review độc lập | NOT_RUN | NOT_RUN | Đã hoàn tất kiểm kỹ thuật trong phiên. Điều kiện người đánh giá độc lập chưa đủ. |
| G8 Vận hành 24 giờ | NOT_RUN | NOT_RUN | Chưa có phép chạy 24 giờ và artifact chứng minh theo nguồn. |

Findings gồm 0 CRITICAL, 6 HIGH, 3 MEDIUM, 0 LOW. Lần kiểm sau nên ưu tiên ràng buộc coverage, mask BBO và epoch, crash/quota, rồi khóa source semantics cho options. Với hoạt động tiếp tục có giới hạn, kiểm lại report trên đúng SHA và kho được phép, thích ứng schema cũ và khử lặp xuyên session. Hạ công bố nếu gặp current-source drift, tuổi quote không rõ, mất dữ liệu, hoặc không còn quyền truy cập kho để lặp lại đối chứng. Rủi ro còn lại gồm censor theo kết nối/thời điểm, nguồn công khai có depth hữu hạn, unobserved updates trước collector, maker flags và quote clocks khác ngữ nghĩa, correction của provider, warm-up ngắn và confounding bên ngoài. Mẫu hỗ trợ kiểm đường ống và công cụ đo mô tả trong phạm vi đã ghi.

Sổ phát hiện có ref, phép tái hiện, ảnh hưởng, đề xuất và retest ở `FINDINGS_REGISTER.json`. Ma trận 12 nhóm đo ở `MEASUREMENT_READINESS.md`. Các tệp và log ở cùng thư mục `/workspace/scratch/xaut-g7-review`, ngoài checkout và ngoài Git.

## Phụ lục · Tên test thực thi

- `test_connectivity.RestProbeTest.test_each_pagination_request_uses_the_run_budget.test_each_pagination_request_uses_the_run_budget` · đạt
- `test_connectivity.RestProbeTest.test_empty_page_and_api_error_are_distinct.test_empty_page_and_api_error_are_distinct` · đạt
- `test_connectivity.RestProbeTest.test_headers_and_json_without_market_records_are_not_gate_passes.test_headers_and_json_without_market_records_are_not_gate_passes` · đạt
- `test_connectivity.RestProbeTest.test_pagination_stops_on_repeated_cursor_and_redacts_cursor.test_pagination_stops_on_repeated_cursor_and_redacts_cursor` · đạt
- `test_connectivity.RestProbeTest.test_proxy_block_stops_subsequent_requests_to_same_host.test_proxy_block_stops_subsequent_requests_to_same_host` · đạt
- `test_connectivity.RestProbeTest.test_source_asset_is_exact_and_cursors_are_preserved.test_source_asset_is_exact_and_cursors_are_preserved` · đạt
- `test_connectivity.WebSocketProbeTest.test_ack_and_distinct_matching_shape_are_counted.test_ack_and_distinct_matching_shape_are_counted` · đạt
- `test_connectivity.WebSocketProbeTest.test_blocked_host_never_connects.test_blocked_host_never_connects` · đạt
- `test_connectivity.WebSocketProbeTest.test_bybit_option_command_response_accounts_for_partial_subscription.test_bybit_option_command_response_accounts_for_partial_subscription` · đạt
- `test_connectivity.WebSocketProbeTest.test_bybit_snapshot_and_delta_are_distinguished.test_bybit_snapshot_and_delta_are_distinguished` · đạt
- `test_connectivity.WebSocketProbeTest.test_option_trade_topic_rejects_wrong_underlying.test_option_trade_topic_rejects_wrong_underlying` · đạt
- `test_final_acceptance.CaptureBatchRegression.test_batched_book_frames_and_terminal_boundary_are_durable_in_order.test_batched_book_frames_and_terminal_boundary_are_durable_in_order` · đạt
- `test_final_acceptance.FinalAcceptance.test_book_recency_does_not_fill_native_quote_age.test_book_recency_does_not_fill_native_quote_age` · đạt
- `test_final_acceptance.FinalAcceptance.test_closed_candle_and_asof_exclude_unfinished_future_and_wrong_scope.test_closed_candle_and_asof_exclude_unfinished_future_and_wrong_scope` · đạt
- `test_final_acceptance.FinalAcceptance.test_constituent_execution_after_boundary_explains_aggregate_difference.test_constituent_execution_after_boundary_explains_aggregate_difference` · đạt
- `test_final_acceptance.FinalAcceptance.test_coverage_admits_only_declared_quality_checked_anchors.test_coverage_admits_only_declared_quality_checked_anchors` · đạt
- `test_final_acceptance.FinalAcceptance.test_duplicate_execution_is_rejected.test_duplicate_execution_is_rejected` · đạt
- `test_final_acceptance.FinalAcceptance.test_local_recency_cannot_admit_backlogged_publication.test_local_recency_cannot_admit_backlogged_publication` · đạt
- `test_final_acceptance.FinalAcceptance.test_snapshot_can_precede_delta_in_replay_but_not_in_observation_time.test_snapshot_can_precede_delta_in_replay_but_not_in_observation_time` · đạt
- `test_foundation.ArchiveTest.test_checksum_mismatch_leaves_no_committed_raw.test_checksum_mismatch_leaves_no_committed_raw` · đạt
- `test_foundation.ArchiveTest.test_perpetual_klines_reject_duplicate_time.test_perpetual_klines_reject_duplicate_time` · đạt
- `test_foundation.ArchiveTest.test_verified_fixture_archive_restarts_without_download.test_verified_fixture_archive_restarts_without_download` · đạt
- `test_foundation.BookTest.test_binance_usdm_checks_bridge_and_previous_update.test_binance_usdm_checks_bridge_and_previous_update` · đạt
- `test_foundation.BookTest.test_bybit_snapshot_restart_and_skip_are_distinct.test_bybit_snapshot_restart_and_skip_are_distinct` · đạt
- `test_foundation.BookTest.test_explicit_timestamp_units_and_unknown.test_explicit_timestamp_units_and_unknown` · đạt
- `test_foundation.BookTest.test_spot_deletes_and_quarantines_gap_then_resync.test_spot_deletes_and_quarantines_gap_then_resync` · đạt
- `test_foundation.BookTest.test_wrong_asset_crossed_and_negative_levels_invalidate.test_wrong_asset_crossed_and_negative_levels_invalidate` · đạt
- `test_foundation.CaptureTest.test_raw_capture_stops_with_limit_and_keeps_ack_as_raw_frame.test_raw_capture_stops_with_limit_and_keeps_ack_as_raw_frame` · đạt
- `test_foundation.CaptureTest.test_snapshot_http_and_ws_are_separate_streams_then_replayed.test_snapshot_http_and_ws_are_separate_streams_then_replayed` · đạt
- `test_foundation.StorageTest.test_quota_and_real_permission_are_enforced.test_quota_and_real_permission_are_enforced` · đạt
- `test_foundation.StorageTest.test_restart_idempotent_replay_queries_real_parquet.test_restart_idempotent_replay_queries_real_parquet` · đạt
- `test_foundation.TradeTest.test_scope_quantity_and_clock_survive_parquet_round_trip.test_scope_quantity_and_clock_survive_parquet_round_trip` · đạt
- `test_integration.ArchiveIntegration.test_history_normalizes_and_reconciles_without_counting_aggregate_as_individual.test_history_normalizes_and_reconciles_without_counting_aggregate_as_individual` · đạt
- `test_integration.DepthIntegration.test_full_depth_zero_delete_and_gap_are_queryable_and_repeatable.test_full_depth_zero_delete_and_gap_are_queryable_and_repeatable` · đạt
- `test_integration.DepthIntegration.test_multiple_calendar_partitions_and_namespace_budget.test_multiple_calendar_partitions_and_namespace_budget` · đạt
- `test_integration.MultiStreamIntegration.test_contended_manifest_does_not_cancel_other_streams.test_contended_manifest_does_not_cancel_other_streams` · đạt
- `test_integration.MultiStreamIntegration.test_raw_gap_evidence_survives_automatic_resubscription.test_raw_gap_evidence_survives_automatic_resubscription` · đạt
- `test_integration.MultiStreamIntegration.test_reconnect_retries_continuity_but_stops_on_network_block.test_reconnect_retries_continuity_but_stops_on_network_block` · đạt
- `test_integration.OptionsIntegration.test_futures_liquidation_keeps_native_side_and_separate_clocks.test_futures_liquidation_keeps_native_side_and_separate_clocks` · đạt
- `test_integration.OptionsIntegration.test_public_pages_dynamic_topics_and_quality_use_observed_identity.test_public_pages_dynamic_topics_and_quality_use_observed_identity` · đạt
- `test_integration.PublicSchemaRegression.test_bybit_option_ws_quote_names_preserve_native_values.test_bybit_option_ws_quote_names_preserve_native_values` · đạt
- `test_integration.PublicSchemaRegression.test_coverage_requires_same_clock_scope_and_real_lineage.test_coverage_requires_same_clock_scope_and_real_lineage` · đạt
- `test_integration.PublicSchemaRegression.test_derive_expiry_seconds_and_ticker_milliseconds.test_derive_expiry_seconds_and_ticker_milliseconds` · đạt

Sáu phép thử challenge ngoài repo đều tái hiện đúng kết quả được ghi trong `adversarial.log`.
