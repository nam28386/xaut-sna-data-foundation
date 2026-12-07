# Độ phủ đầu vào của 18 họ SNA

Ảnh chụp trạng thái ngày 2026-12-07 trên Codex Cloud. ID và yêu cầu bắt buộc/tùy chọn lấy nguyên từ [hợp đồng v1](configs/families.json). Các ID cột dữ liệu giữ nguyên để đối chiếu tự động. **0/24 capability VERIFIED** và **0/18 họ có đủ đầu vào đã xác minh**. Trạng thái này phản ánh khả năng kiểm tra trong phiên, không suy ra nguồn dữ liệu không tồn tại. Xem [bằng chứng](EVIDENCE.md).

| Họ | Bắt buộc | Tùy chọn | Đầu vào bắt buộc | Giới hạn diễn giải |
|---|---|---|---|---|
| F01 | bars, signed_trades, bbo, cross_venue_quotes | external_event_reference, mark_index | BLOCKED | Cần sự kiện có thời điểm công bố để phân biệt tái định giá do thông tin với cú sốc thanh khoản cục bộ. |
| F02 | l2_snapshot, l2_delta, bbo, signed_trades | cross_venue_quotes | BLOCKED | Mức sâu biến mất hoặc hồi phục không cho biết từng lệnh hủy. |
| F03 | signed_trades, bbo | l2_delta, oi | BLOCKED | Dòng giao dịch kéo dài không nhận diện được lệnh mẹ. |
| F04 | signed_trades, l2_snapshot, l2_delta, bbo | cross_venue_quotes | BLOCKED | Thanh khoản ẩn chưa quan sát được. |
| F05 | bars, signed_trades, bbo | l2_delta, liquidations | BLOCKED | Bứt qua ngưỡng giá không chứng minh lệnh dừng đã kích hoạt. |
| F06 | bars, trades | l2_delta | BLOCKED | Đo thời gian và giao dịch quanh mức tham chiếu. |
| F07 | signed_trades, l2_snapshot, l2_delta, bbo | oi | BLOCKED | Tồn kho riêng của tác nhân chưa quan sát được. |
| F08 | option_meta, option_quotes, option_iv_greeks, option_oi, option_trades, signed_trades, bbo | option_l2, mark_index, l2_delta | BLOCKED | Thiếu vị thế dealer có dấu và bằng chứng nhận diện tác động phòng hộ. |
| F09 | option_meta, option_quotes, option_iv_greeks, option_oi, option_trades, signed_trades, bbo, l2_delta | option_l2 | BLOCKED | Không suy gamma ròng từ OI. |
| F10 | signed_trades, bbo, l2_delta | oi, liquidations | BLOCKED | Chưa tách được tạm dừng giao dịch, hấp thụ và dòng đối ứng. |
| F11 | cross_venue_quotes, bbo, trades | external_event_reference, mark_index | BLOCKED | Spot/perp đồng bộ chỉ là đầu vào quan sát cục bộ. Gán nhân quả cần thêm ngữ cảnh ngoài. |
| F12 | bars, signed_trades | l2_delta | BLOCKED | Chỉ dùng thông tin đã có tại thời điểm đo và không xác nhận swing bằng dữ liệu tương lai. |
| F13 | bars | l2_delta, signed_trades | BLOCKED | Co hẹp tự nó không xác định hướng. |
| F14 | bars, signed_trades | bbo, l2_delta | BLOCKED | Đối chiếu quỹ đạo bằng thông tin đã có tại thời điểm đo. |
| F15 | bars, signed_trades | l2_delta, bbo | BLOCKED | Kiểm tra reclaim và retest, tránh dùng pivot xác định bằng dữ liệu tương lai. |
| F16 | trades, bars | l2_delta, bbo | BLOCKED | Quan sát khối lượng theo giá và sự dịch chuyển. Danh tính người tham gia không có. |
| F17 | bars | signed_trades, cross_venue_quotes | BLOCKED | Chỉ dùng nến đã đóng. Hai khung từ cùng luồng không phải hai bằng chứng độc lập. |
| F18 | bars, signed_trades, bbo | l2_delta, oi | BLOCKED | Tiến triển biên không cho biết đỉnh cuối cùng tại thời điểm quan sát. |

## Trạng thái từng capability

| Capability | Trạng thái | Dữ liệu hoặc nguồn cần kiểm | Bằng chứng |
|---|---|---|---|
| instrument_meta | BLOCKED | Binance Spot/USD-M, Bybit Spot/linear | E003, E005 |
| bars | BLOCKED | REST Binance và Bybit spot/perp | E003, E005 |
| trades | BLOCKED | Trade tape Binance/Bybit spot/perp | E004, E005 |
| signed_trades | BLOCKED | Trade tape và ngữ nghĩa native của phía chủ động | E004–E006 |
| bbo | BLOCKED | Book ticker Binance và BBO Bybit | E004, E005 |
| l2_snapshot | BLOCKED | REST snapshot Binance, Bybit snapshot theo topic | E003–E005 |
| l2_delta | BLOCKED | Binance/Bybit public WS và đồng bộ với snapshot | E004, E005 |
| mark_index | BLOCKED | Premium index Binance và ticker Bybit linear | E003, E004 |
| oi | BLOCKED | Binance và Bybit linear | E003, E004 |
| funding | BLOCKED | Binance và Bybit linear | E003, E004 |
| liquidations | BLOCKED | Binance và Bybit linear, theo ngữ nghĩa kênh | E004 |
| cross_venue_quotes | BLOCKED | BBO và thời gian có thể đối chiếu giữa các nguồn | E004, E005 |
| option_meta | BLOCKED | Bybit khám phá baseCoin XAUT. Derive SDK chưa chạy | E003, E004, E006 |
| option_chain | BLOCKED | Ticker Bybit theo baseCoin và expiry/strike. Derive SDK chưa chạy | E003, E004 |
| option_quotes | BLOCKED | Bid/ask và kích thước theo quyền chọn XAUT | E003, E004 |
| option_iv_greeks | BLOCKED | Các trường IV/Greeks và đơn vị của quyền chọn XAUT | E003, E004 |
| option_oi | BLOCKED | OI theo strike/expiry và đơn vị của quyền chọn XAUT | E003, E004 |
| option_trades | BLOCKED | Trade tape quyền chọn Bybit, topic publicTrade.XAUT | E003, E004, E006 |
| option_l2 | BLOCKED | Topic quyền chọn được chọn từ mã đang giao dịch đã xác minh | E003, E004 |
| dated_futures_discovery | BLOCKED | Metadata Binance và Bybit linear/inverse. Không giả định niêm yết | E003 |
| historical_bars | BLOCKED | Checksum ZIP ứng viên Binance M1 và danh mục Bybit | E003 |
| historical_trades | BLOCKED | Danh mục Binance/Bybit, metadata Tardis | E003 |
| historical_l2 | BLOCKED | Danh mục Bybit và metadata Tardis, mẫu miễn phí chưa kiểm | E003, E006 |
| external_event_reference | NOT_RUN | Nguồn thời điểm công bố sự kiện XAUT/GC/USD/lãi suất cần hợp đồng riêng | — |

## Cập nhật đợt khôi phục

[Đăng ký nguồn](SOURCE_REGISTRY.md) ghi thêm từng venue, mã ứng viên, endpoint, xác thực, số payload, độ phủ, đồng hồ, đơn vị và tình trạng toàn vẹn. Kiểm thử kho, archive, replay và SQL trên dữ liệu tổng hợp là bằng chứng kỹ thuật [E010–E011](EVIDENCE.md#khôi-phục-nhánh-và-triển-khai-kiểm-thử-biệt-lập). Trạng thái đầu vào của 18 họ vẫn dựa trên payload từ nguồn nên bảng trên giữ nguyên.

## Đợt tích hợp dữ liệu

Lần thử tại E012 vẫn bị proxy chặn cả sáu phép kết nối thực mới. Số payload hợp lệ, ngày dữ liệu đã xác minh và cửa sổ đồng thời vẫn bằng 0. Báo cáo JSON tách `configured`, `source_reachable`, `valid_instrument_discovered`, `real_payload_observed`, `schema_normalized`, `replay_integrity_verified`, lịch sử và vận hành. Các trường kiểm schema/replay từ fixture có nguồn bằng chứng `synthetic_fixture`. Trường hợp chưa biết lịch sử và khối lượng thật được biểu diễn bằng tập cửa sổ trống, không suy ra hoạt động thị trường.

[JSON 24 năng lực và 18 họ](evidence/capability-coverage.json) · [Ma trận từng venue](SOURCE_REGISTRY.md) · [Lần thử và kết quả kỹ thuật](EVIDENCE.md)
