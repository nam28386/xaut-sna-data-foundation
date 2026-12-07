# Danh mục nguồn XAUT

Danh mục cấu hình ở [configs/sources.json](configs/sources.json) và [configs/connectivity.json](configs/connectivity.json). Mỗi nguồn là dữ liệu thị trường công khai, không dùng tài khoản, ví hay khóa API. Việc truy cập công khai cần được phân biệt với quyền lưu trữ và tái phân phối. [Bằng chứng](EVIDENCE.md) · [Ma trận 18 họ](COVERAGE.md)

## Ma trận nguồn và chất lượng đầu vào

Trong lần kiểm ngày 07-12-2026, không có payload từ máy chủ nguồn. Cột cửa sổ mô tả dữ liệu quan sát được, không phải thời gian gửi yêu cầu. Các dòng có `BLOCKED` liên hệ đến từ chối HTTPS proxy hoặc tuyến phụ thuộc vào host bị chặn. Các endpoint không được gửi riêng có trạng thái phép thử `NOT_RUN` và giữ nguyên tình trạng khả dụng chưa biết.

| Nguồn và mã ứng viên | Endpoint hoặc channel | Xác thực | Payload, cửa sổ, toàn vẹn | Thời gian và đơn vị cần đối chiếu | Trạng thái, giới hạn và bằng chứng |
|---|---|---|---|---|---|
| Binance Spot XAUTUSDT | `exchangeInfo`, `depth`, `klines`, `aggTrades`; `trade`, `bookTicker`, `depth@100ms` | Công khai | 0; không có; chưa kiểm trên feed thật | Event/publish theo trường gốc, giá và lượng native; đóng nến và phía taker theo trường maker | REST và WS **BLOCKED** ở proxy; E003–E005. [API Spot](https://developers.binance.com/docs/binance-spot-api-docs) |
| Binance USD-M XAUTUSDT | `fapi/v1/exchangeInfo`, `depth`, `premiumIndex`, `openInterest`, `fundingRate`; luồng `public` và `market` gồm depth, aggTrade, markPrice, forceOrder | Công khai | 0; không có; chưa kiểm trên feed thật | Phân biệt mark/index, lượng theo đặc tả hợp đồng, cầu nối update ID/U/u/pu và phạm vi thanh lý công khai | REST, WS public **BLOCKED**; WS market **NOT_RUN**; E003–E004. [API USD-M](https://developers.binance.com/docs/derivatives/usds-margined-futures/general-info) |
| Bybit Spot và Linear XAUTUSDT, inverse nếu khám phá được | `/v5/market/instruments-info`, `recent-trade`, `orderbook`, `tickers`; `publicTrade`, `orderbook.1/50`, `tickers`, `allLiquidation` | Công khai | 0; không có; chưa kiểm trên feed thật | `ts`, `cts`, `T` giữ riêng. Đơn vị lot, quote/settle và trường state cần metadata theo từng sản phẩm | Spot REST/WS **BLOCKED**; linear/inverse và state **NOT_RUN** trên các host bị chặn; E003–E004, E006. [Tài liệu Bybit](https://bybit-exchange.github.io/docs/v5/market/instrument) |
| Bybit Options, baseCoin XAUT | `option-base-coins`, `instruments-info`, `tickers`, `recent-trade`; `publicTrade.XAUT`, `tickers.{symbol}`, `orderbook.25.{symbol}` | Công khai | 0; không có; chưa kiểm trên feed thật | Thời điểm quote và trade, strike/expiry, kích thước theo contract, coin settle, OI/IV/Greeks và dữ liệu thiếu | Kiểm option riêng **NOT_RUN**, host **BLOCKED**; mã theo strike chưa xác nhận; E003–E004, E006. [Bybit option base coins](https://bybit-exchange.github.io/docs/v5/market/option-base-coins) |
| Derive mainnet v3, XAUT chưa xác nhận | SDK công khai `get_all_currencies`, `get_all_instruments`, `get_ticker`; `/v3/ws` | Công khai | 0; không có; chưa kiểm trên feed thật | Cần xác nhận contract, quantity unit và timestamp từ kết quả mainnet | Bắt tay WS **BLOCKED**; truy vấn SDK và đăng ký kênh **NOT_RUN**; E004, E006. [SDK Derive](https://github.com/derivexyz/derive-py) |
| Binance Public Data, XAUTUSDT Spot/USD-M | `/data/{spot,futures/um}/daily/{klines,aggTrades}/XAUTUSDT/…` | Công khai | 0; chưa xác minh ngày nào; checksum thật chưa lấy được | Tài liệu ghi Spot đổi sang µs từ 2025-01-01, USD-M dùng ms; local receive lịch sử không biết | **BLOCKED** tại HEAD checksum M1 spot ngày 2026-12-01; fixture checksum/restart đã kiểm; E003, E010. [Binance Public Data](https://github.com/binance/binance-public-data) |
| Kho công khai Bybit, mã/ngày ứng viên | `public.bybit.com/trading/XAUTUSDT/`, danh mục `/en/market-data` | Công khai trong phạm vi thử | 0; chưa xác minh ngày nào; chưa có tệp hoặc checksum | Cần xác minh native time, qty, quyền tải và schema L2 theo tệp | **BLOCKED**; quyền lưu trữ và tải lịch sử L2 **NOT_RUN**; E003. [Danh mục Bybit](https://www.bybit.com/en/market-data) |
| Tardis, phạm vi Binance/Bybit | `/v1/exchanges/{exchange}`, mẫu ngày đầu nếu đủ điều kiện | Metadata công khai; mẫu chưa xác nhận | 0; chưa xác minh ngày nào; chưa có tệp hoặc checksum | Cần xác minh mẫu XAUT, mapping mã, độ sâu và độ phân giải timestamp | Metadata **BLOCKED**; mẫu và quyền sử dụng **NOT_RUN**; E003, E006. [Mẫu Tardis](https://docs.tardis.dev/downloadable-csv-files) |
| Tham chiếu ngoài cho F01/F11 | Nguồn công bố sự kiện chính thức và tham chiếu GC/USD/lãi suất nếu phù hợp | Chưa xác định | Không có | Cần timestamp công bố gốc, quyền sử dụng và nhận dạng độc lập | **NOT_RUN**; không dùng dữ liệu ngày để suy ra độ trễ nội ngày. |

Sáu mốc được theo dõi riêng là **đã cấu hình**, **đã kết nối đến nguồn**, **đã quan sát payload hợp lệ**, **đã kiểm toàn vẹn replay**, **đã xác minh archive**, và **đã kiểm vận hành**. Chỉ mốc cấu hình hoàn thành cho các tuyến P0/P1 được liệt kê. Replay fixture tổng hợp đi qua mã kiểm toàn vẹn và không thay đổi các trạng thái live.

## Xác nhận lại khi tích hợp

E012 đã thử lại đúng sáu hostname REST/WS chính trong hợp đồng. Ba yêu cầu REST và ba lần mở WebSocket đều bị proxy từ chối trước nguồn. Các tuyến phụ cùng host được đánh dấu bỏ qua. Chính sách được kiểm tra vẫn đang thực thi danh sách hostname tùy chỉnh trống. Tình trạng Derive, Tardis và kho lịch sử dựa trên E003–E006, chưa có lý do thử lại trên cùng chính sách. [Kết quả mới](evidence/real-integration-connectivity.json)

## Nguồn đã nghiệm thu ngày 07-12-2026

| Nguồn | Dữ liệu đầu-cuối | Phạm vi còn mở |
|---|---|---|
| Binance Spot | Trade live, snapshot REST và delta ghép sequence, BBO từ replay. OHLCV M1/aggTrade ngày 2026-12-01 UTC có checksum và Parquet, volume khớp 1.410 phút có tape. | Dữ liệu lịch sử đo theo UTC với timestamp µs. Không có đồng hồ nhận lịch sử. |
| Binance USD-M | AggTrade, L2 và funding/mark/index/OI thật. Premium index từ endpoint kline riêng. Archive M1 và aggTrades có checksum, timestamp ms, bốn phút lệch volume đã ghi nhận. | Phạm vi ước tính thanh lý dựa trên native payload đã thấy. Không suy tổng thanh lý từ ACK. |
| Bybit Spot và Linear | Metadata và trade/depth thật có replay, L50 tái khởi tạo bằng snapshot sau khi một kết nối ngắt. Bybit linear có OI, funding, mark/index và hợp đồng LinearFutures `XAUTUSDT-11DEC26`. | Nguồn niêm yết quote định ngày có mẫu hai phía, chưa đủ cho một futures curve. Multiplier chưa xác minh. |
| Bybit Options | Danh mục 5 trang hoàn tất, 420 ticker ghép với metadata hoạt động, tape công khai và hai mã put L25 dùng cả snapshot lẫn delta. | Tuổi riêng của báo giá chưa quan sát. Tape thực có strike khác hai sổ chọn. |
| Derive mainnet v3 | XAUT/USDC, ticker và tape cho một mã đã chuẩn hóa. WebSocket xác minh sổ theo dạng snapshot định kỳ ở `orderbook.XAUT-20261225-3700-C.1.10`. | Đơn vị lượng, multiplier và settle chưa xác minh. Scope bổ sung độc lập. |
| Bybit archive | Tệp giao dịch chính thức có 72.252 dòng ngày 2026-12-01 UTC, đã kiểm CRC gzip và chuẩn hóa Parquet. Danh mục orderbook tại host này trả 404. | Kiểm L2 lịch sử tiếp theo cần tuyến nguồn và quyền riêng. |
| Tardis | Catalog có XAUTUSDT. Endpoint mẫu L2 ngày 2026-12-01 UTC trả redirect HTTPS đến `s3.us-east-1.wasabisys.com`. | `BLOCKED_PENDING_HOST_APPROVAL`. Chỉ lưu hostname, giao thức và kết quả kiểm đường dẫn; người vận hành giữ nguyên chính sách. |

[Bằng chứng và giới hạn](EVIDENCE.md) · [Manifest có đường dẫn, checksum và nguồn](evidence/real-data-acceptance-2026-12-07.json)

## Xác minh ngữ nghĩa trong ứng viên cuối

- Binance USD-M phân biệt archive aggregate và execution. Khóa first/last trade ID nối constituent thật. Phạm vi M1 dùng timestamp execution UTC. Phép đối chiếu giữ nguyên clock và lượng gốc của aggregate. [Binance Public Data](https://github.com/binance/binance-public-data#futures) · [Binance aggregate trades](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Compressed-Aggregate-Trades-List)
- Bybit L50/L25 giữ snapshot và delta theo đúng topic. Timestamp publication và matching-engine book không đồng nghĩa với thời gian thay đổi riêng của giá bid/ask trong ticker. [Bybit orderbook](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook) · [Bybit ticker](https://bybit-exchange.github.io/docs/v5/websocket/public/ticker)
- Binance và Bybit perpetual được ghép theo cùng underlying XAUT, mã XAUTUSDT, sản phẩm perpetual và quote/settle USDT. Phép ghép dùng clock nhận và chặn quote quá 500 ms. Không cộng lượng giữa hai sàn hoặc suy ra độ trễ truyền dẫn từ phép ghép này.
- Derive giữ mẫu độc lập với đơn vị và currency của Derive. Không ghép tape quyền chọn với Bybit như cùng hợp đồng.
