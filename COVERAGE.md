# Độ phủ đầu vào của 18 họ SNA

Ảnh chụp ngày 07-12-2026. Probe xác minh mẫu nguồn ở **20/24 năng lực** và tìm thấy đầu vào trùng cửa sổ ở **8/18 họ** trong phạm vi mẫu. Nghiệm thu qua pipeline lưu trữ, chuẩn hóa và phát lại hiện là **0/24 năng lực và 0/18 họ**. Yêu cầu đóng băng ở [hợp đồng v1](configs/families.json).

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

| Capability | Trạng thái | Mẫu quan sát và giới hạn | Bằng chứng |
|---|---|---|---|
| instrument_meta | VERIFIED_SOURCE_SAMPLE | Đúng XAUTUSDT trên Binance và Bybit, phân biệt Spot/Perpetual. | E017 |
| bars | VERIFIED_SOURCE_SAMPLE | Nến M1 đã đóng trên Binance và Bybit, có 124 nến M1 Bybit Spot trong phép kiểm đồng bộ. | E018/E021 |
| trades | VERIFIED_SOURCE_SAMPLE | Giao dịch Spot và Perpetual trên Binance và Bybit. | E017/E018 |
| signed_trades | VERIFIED_SOURCE_SAMPLE | REST Spot/perp của Binance và Bybit có phía theo trường native. | E018/E021 |
| bbo | VERIFIED_SOURCE_SAMPLE | BBO Binance và Bybit Spot/perp, mẫu REST Binance có giá/lượng hai phía hợp lệ. | E017/E018 |
| l2_snapshot | VERIFIED_SOURCE_SAMPLE | Snapshot có sequence và giá/lượng hai phía hợp lệ; đã thấy snapshot Bybit qua WS. | E017/E018 |
| l2_delta | VERIFIED_SOURCE_SAMPLE | Khung delta nguồn đúng mã và dạng. Chờ nối sequence và replay thật. | E017 |
| mark_index | VERIFIED_SOURCE_SAMPLE | Mark và index tách trường ở Binance USD-M và Bybit linear. | E018 |
| oi | VERIFIED_SOURCE_SAMPLE | Có OI từ Binance USD-M và Bybit linear; chưa gộp đơn vị. | E018 |
| funding | VERIFIED_SOURCE_SAMPLE | Mỗi sàn có 5 bản ghi funding history XAUTUSDT. | E018 |
| liquidations | PARTIAL | ACK hai tuyến; 0 payload thanh lý trong cửa sổ quan sát. | E017 |
| cross_venue_quotes | VERIFIED_SOURCE_SAMPLE | BBO Binance Spot và Bybit Spot trùng cửa sổ đồng hồ nhận; độ lệch đồng hồ nguồn chưa đo. | E021 |
| option_meta | VERIFIED_SOURCE_SAMPLE | Metadata Bybit 486 bản ghi XAUT và Derive 100 ở trang đầu. | E017/E019 |
| option_chain | VERIFIED_SOURCE_SAMPLE | Ticker Bybit 420 và Derive 52 ở một kỳ hạn. | E019 |
| option_quotes | VERIFIED_SOURCE_SAMPLE | Bybit 364 báo giá hai phía có lượng dương, Derive 28 có giá hai phía dương. | E019 |
| option_iv_greeks | VERIFIED_SOURCE_SAMPLE | Có IV và delta/gamma/vega/theta theo trường nguồn; chưa đo độ mới và chất lượng mô hình. | E019 |
| option_oi | VERIFIED_SOURCE_SAMPLE | OI dương ở 226 ticker Bybit và 34 ticker Derive. | E019 |
| option_trades | VERIFIED_SOURCE_SAMPLE | Bybit 10 bản ghi REST hợp lệ, Derive trả 50 bản ghi đúng mã. | E019 |
| option_l2 | VERIFIED_SOURCE_SAMPLE | L25 Bybit có snapshot, Derive có 22 khung sổ lệnh hai phía ở một mã. | E019/E021 |
| dated_futures_discovery | VERIFIED_SOURCE_SAMPLE | Metadata Bybit có hợp đồng LinearFutures XAUTUSDT-11DEC26 và ngày đáo hạn. | E017/E018 |
| historical_bars | PARTIAL | Có manifest checksum Binance; chưa tải và kiểm ZIP. | E020 |
| historical_trades | VERIFIED_SOURCE_SAMPLE | Mẫu Bybit 100 dòng đầu của ngày 2026-12-01 UTC; chưa xác minh cả tệp. | E020 |
| historical_l2 | BLOCKED | Có metadata và redirect Tardis ra ngoài allowlist; chưa có dòng L2 lịch sử. | E020 |
| external_event_reference | NOT_RUN | Chưa chọn và kiểm nguồn tham chiếu ngoài. | — |

## Cập nhật đợt khôi phục

[Đăng ký nguồn](SOURCE_REGISTRY.md) ghi thêm từng venue, mã ứng viên, endpoint, xác thực, số payload, độ phủ, đồng hồ, đơn vị và tình trạng toàn vẹn. Kiểm thử kho, archive, replay và SQL trên dữ liệu tổng hợp là bằng chứng kỹ thuật [E010–E011](EVIDENCE.md#khôi-phục-nhánh-và-triển-khai-kiểm-thử-biệt-lập). Trạng thái đầu vào của 18 họ vẫn dựa trên payload từ nguồn nên bảng trên giữ nguyên.

## Đợt tích hợp dữ liệu

Lần thử tại E012 vẫn bị proxy chặn cả sáu phép kết nối thực mới. Số payload hợp lệ, ngày dữ liệu đã xác minh và cửa sổ đồng thời vẫn bằng 0. Báo cáo JSON tách `configured`, `source_reachable`, `valid_instrument_discovered`, `real_payload_observed`, `schema_normalized`, `replay_integrity_verified`, lịch sử và vận hành. Các trường kiểm schema/replay từ fixture có nguồn bằng chứng `synthetic_fixture`. Trường hợp chưa biết lịch sử và khối lượng thật được biểu diễn bằng tập cửa sổ trống, không suy ra hoạt động thị trường.

[JSON 24 năng lực và 18 họ](evidence/capability-coverage.json) · [Ma trận từng venue](SOURCE_REGISTRY.md) · [Lần thử và kết quả kỹ thuật](EVIDENCE.md)

## Độ phủ quan sát trong lần chạy mới

- F06, F12, F14, F15 và F16 có 55 giao dịch đúng mã và phía native rơi trong 5 nến M1 đã đóng của Bybit Spot. F13 có 124 nến M1 đã đóng. F17 có đầu vào M1 liên tục đủ cho 24 cửa sổ M5, 8 cửa sổ M15 và 1 cửa sổ H1, còn chờ xác minh nến đa khung đã chuẩn hóa.
- F03 có trade/BBO chồng lấn trên Binance Spot. F11 có trade/BBO từ Binance và Bybit Spot chồng lấn ít nhất 10 giây theo đồng hồ nhận tại cùng runtime. Chưa đo sai lệch đồng hồ sàn hay độ trễ truyền dẫn.
- Các họ cần L2 đã tái dựng, dữ liệu quyền chọn đồng bộ với cơ sở, hoặc đủ bar/trade/BBO trong cùng cửa sổ còn thiếu chứng cứ. Khả năng quan sát đầu vào không xác nhận cơ chế SNA.

[Độ phủ JSON của lần chạy](evidence/runtime-coverage-2026-12-07.json) · [Bằng chứng nguồn và probe](evidence/runtime-recovery-2026-12-07.json)
