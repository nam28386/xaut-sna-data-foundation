# Độ phủ đầu vào 18 họ SNA

**21/24 năng lực có mẫu thật, 20/24 qua pipeline và 16/18 họ có đầu vào nghiệm thu trùng cửa sổ.**

Ngày 07-12-2026. Các ID, yêu cầu, giới hạn và điều kiện tùy chọn của hợp đồng v1 giữ nguyên. Các điểm neo dùng cùng phạm vi công cụ và cùng clock. Một điểm neo đủ input không thể hiện độ dài lịch sử phục vụ nghiên cứu hành vi.

| Họ | Bắt buộc | Thiếu năng lực đã nghiệm thu | Trùng đầu vào | Giới hạn |
|---|---|---|---|---|
| F01 | bars, signed_trades, bbo, cross_venue_quotes | — | 306 neo theo phạm vi | Cần sự kiện ngoài có timestamp để kiểm tác nhân thông tin. |
| F02 | l2_snapshot, l2_delta, bbo, signed_trades | — | 603 neo theo phạm vi | PROXY |
| F03 | signed_trades, bbo | — | 603 neo theo phạm vi | PROXY |
| F04 | signed_trades, l2_snapshot, l2_delta, bbo | — | 603 neo theo phạm vi | PROXY |
| F05 | bars, signed_trades, bbo | — | 454 neo theo phạm vi | OBSERVABLE_GEOMETRY |
| F06 | bars, trades | — | 454 neo theo phạm vi | OBSERVABLE_GEOMETRY |
| F07 | signed_trades, l2_snapshot, l2_delta, bbo | — | 603 neo theo phạm vi | Không xác định tồn kho riêng của tác nhân. |
| F08 | option_meta, option_quotes, option_iv_greeks, option_oi, option_trades, signed_trades, bbo | option_quotes | Chưa đủ cửa sổ | Không xác định vị thế dealer có dấu hoặc hedge flow. |
| F09 | option_meta, option_quotes, option_iv_greeks, option_oi, option_trades, signed_trades, bbo, l2_delta | option_quotes | Chưa đủ cửa sổ | OI công khai không xác định gamma ròng của dealer. |
| F10 | signed_trades, bbo, l2_delta | — | 603 neo theo phạm vi | PROXY |
| F11 | cross_venue_quotes, bbo, trades | — | 453 neo theo phạm vi | Không suy ra truyền dẫn nhân quả từ đồng hồ nhận. |
| F12 | bars, signed_trades | — | 454 neo theo phạm vi | OBSERVABLE_GEOMETRY |
| F13 | bars | — | 454 neo theo phạm vi | OBSERVABLE_GEOMETRY |
| F14 | bars, signed_trades | — | 454 neo theo phạm vi | OBSERVABLE_GEOMETRY |
| F15 | bars, signed_trades | — | 454 neo theo phạm vi | OBSERVABLE_GEOMETRY |
| F16 | trades, bars | — | 454 neo theo phạm vi | PROXY |
| F17 | bars | — | 454 neo theo phạm vi | OBSERVABLE_GEOMETRY |
| F18 | bars, signed_trades, bbo | — | 454 neo theo phạm vi | PROXY |

## 24 năng lực

| Năng lực | Nguồn đến được | Mẫu thật | Raw | Schema | Integrity | Replay | Tình trạng |
|---|---|---|---|---|---|---|---|
| instrument_meta | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| bars | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| trades | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| signed_trades | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| bbo | Có | Có | Có | Có | Có | Có | ACCEPTED_SAMPLE |
| l2_snapshot | Có | Có | Có | Có | Có | Có | ACCEPTED_SAMPLE |
| l2_delta | Có | Có | Có | Có | Có | Có | ACCEPTED_SAMPLE |
| mark_index | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| oi | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| funding | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| liquidations | Có | — | — | — | — | — | SUBSCRIBED_NO_EVENT_OBSERVED |
| cross_venue_quotes | Có | Có | Có | Có | Có | Có | ACCEPTED_SAMPLE |
| option_meta | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| option_chain | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| option_quotes | Có | Có | Có | Có | — | — | VERIFIED_SOURCE_SAMPLE |
| option_iv_greeks | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| option_oi | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| option_trades | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| option_l2 | Có | Có | Có | Có | Có | Có | ACCEPTED_SAMPLE |
| dated_futures_discovery | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| historical_bars | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| historical_trades | Có | Có | Có | Có | Có | — | ACCEPTED_SAMPLE |
| historical_l2 | — | — | — | — | — | — | BLOCKED_PENDING_HOST_APPROVAL |
| external_event_reference | — | — | — | — | — | — | NOT_RUN |

## Phạm vi và thời lượng quan sát

- Lịch sử Binance Spot một ngày UTC giữ clock sự kiện. Không ghép ngày lịch sử này với phiên live.
- Cửa sổ live ghép trên cùng clock nhận collector. Các scope hai sàn chỉ dùng XAUTUSDT perpetual, XAUT/USDT, settle USDT; lượng giao dịch không được cộng xuyên sàn.
- Neo live yêu cầu BBO phía đúng, book đã có đầu vào và recency tối đa 500 ms. Nến REST đã đóng trước thời điểm quan sát, khớp OHLCV của phút tape so sánh được và đã có mặt trước neo. Cửa sổ cho mỗi neo chỉ là danh tính quan sát, không tính liên tục qua gap.
- Thời lượng live tính từ đầu đến cuối quan sát theo từng phạm vi, không cộng giữa các phạm vi chồng lấn hoặc suy diễn hiệu ứng thị trường.
- final-perpetual:closed:binance:perpetual:XAUTUSDT:679c787c28c731b3e05b009fb389896f5ac68b95f2298f44b8324651683366bd: 454 điểm neo, khoảng đầu–cuối 822.606 giây.
- final-perpetual:cross:binance:perpetual:XAUTUSDT:679c787c28c731b3e05b009fb389896f5ac68b95f2298f44b8324651683366bd: 306 điểm neo, khoảng đầu–cuối 495.044 giây.
- final-perpetual:local:binance:perpetual:XAUTUSDT:679c787c28c731b3e05b009fb389896f5ac68b95f2298f44b8324651683366bd: 488 điểm neo, khoảng đầu–cuối 888.585 giây.
- final-perpetual:local:bybit:perpetual:XAUTUSDT:1745fcc4498ba13ed25c03162ba942e74a24ca8762cda76e438a23c92cdf0c6c: 115 điểm neo, khoảng đầu–cuối 558.780 giây.
- final-perpetual:paired:binance:perpetual:XAUTUSDT:679c787c28c731b3e05b009fb389896f5ac68b95f2298f44b8324651683366bd: 340 điểm neo, khoảng đầu–cuối 561.023 giây.
- final-perpetual:paired:bybit:perpetual:XAUTUSDT:1745fcc4498ba13ed25c03162ba942e74a24ca8762cda76e438a23c92cdf0c6c: 113 điểm neo, khoảng đầu–cuối 558.780 giây.

Độ phủ đầu vào đạt theo họ gồm F01, F02, F03, F04, F05, F06, F07, F10, F11, F12, F13, F14, F15, F16, F17, F18.

[Báo cáo JSON theo clock và phạm vi](evidence/final-coverage-2026-12-07.json) · [Manifest](evidence/final-data-foundation-2026-12-07.json) · [Độ phủ vòng trước](evidence/accepted-coverage-2026-12-07.json)
