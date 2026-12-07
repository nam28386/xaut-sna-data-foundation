# Độ phủ đầu vào 18 họ SNA

**21/24 năng lực có mẫu thật, 20/24 qua pipeline và 13/18 họ có đủ đầu vào nghiệm thu trùng cửa sổ.**

Báo cáo ngày 07-12-2026 chỉ mô tả đầu vào. Điều kiện, ID, khả năng tùy chọn và giới hạn diễn giải giữ nguyên trong hợp đồng v1. Nghiệm thu cần raw, chuẩn hóa, xác minh integrity và replay khi áp dụng.

| Họ | Bắt buộc | Cửa sổ nghiệm thu chồng lấn | Giới hạn hợp đồng |
|---|---|---|---|
| F01 | bars, signed_trades, bbo, cross_venue_quotes | Một phần | Kiểm chất xúc tác nhân quả cần sự kiện ngoài có timestamp. |
| F02 | l2_snapshot, l2_delta, bbo, signed_trades | Có | PROXY |
| F03 | signed_trades, bbo | Có | PROXY |
| F04 | signed_trades, l2_snapshot, l2_delta, bbo | Có | PROXY |
| F05 | bars, signed_trades, bbo | Một phần | OBSERVABLE_GEOMETRY |
| F06 | bars, trades | Có | OBSERVABLE_GEOMETRY |
| F07 | signed_trades, l2_snapshot, l2_delta, bbo | Có | Không xác định tồn kho riêng của tác nhân. |
| F08 | option_meta, option_quotes, option_iv_greeks, option_oi, option_trades, signed_trades, bbo | Một phần | Không xác định vị thế dealer có dấu hoặc hedge flow. |
| F09 | option_meta, option_quotes, option_iv_greeks, option_oi, option_trades, signed_trades, bbo, l2_delta | Một phần | Không suy ra gamma ròng của dealer từ OI. |
| F10 | signed_trades, bbo, l2_delta | Có | PROXY |
| F11 | cross_venue_quotes, bbo, trades | Có | Không suy ra truyền dẫn nhân quả qua đồng hồ nhận. |
| F12 | bars, signed_trades | Có | OBSERVABLE_GEOMETRY |
| F13 | bars | Có | OBSERVABLE_GEOMETRY |
| F14 | bars, signed_trades | Có | OBSERVABLE_GEOMETRY |
| F15 | bars, signed_trades | Có | OBSERVABLE_GEOMETRY |
| F16 | trades, bars | Có | PROXY |
| F17 | bars | Có | OBSERVABLE_GEOMETRY |
| F18 | bars, signed_trades, bbo | Một phần | PROXY |

## 24 năng lực

| Năng lực | Tình trạng | Mẫu thật | Qua pipeline |
|---|---|---:|---:|
| instrument_meta | ACCEPTED_SAMPLE | Có | Có |
| bars | ACCEPTED_SAMPLE | Có | Có |
| trades | ACCEPTED_SAMPLE | Có | Có |
| signed_trades | ACCEPTED_SAMPLE | Có | Có |
| bbo | ACCEPTED_SAMPLE | Có | Có |
| l2_snapshot | ACCEPTED_SAMPLE | Có | Có |
| l2_delta | ACCEPTED_SAMPLE | Có | Có |
| mark_index | ACCEPTED_SAMPLE | Có | Có |
| oi | ACCEPTED_SAMPLE | Có | Có |
| funding | ACCEPTED_SAMPLE | Có | Có |
| liquidations | SUBSCRIBED_NO_EVENT_OBSERVED | — | — |
| cross_venue_quotes | ACCEPTED_SAMPLE | Có | Có |
| option_meta | ACCEPTED_SAMPLE | Có | Có |
| option_chain | ACCEPTED_SAMPLE | Có | Có |
| option_quotes | VERIFIED_SOURCE_SAMPLE | Có | — |
| option_iv_greeks | ACCEPTED_SAMPLE | Có | Có |
| option_oi | ACCEPTED_SAMPLE | Có | Có |
| option_trades | ACCEPTED_SAMPLE | Có | Có |
| option_l2 | ACCEPTED_SAMPLE | Có | Có |
| dated_futures_discovery | ACCEPTED_SAMPLE | Có | Có |
| historical_bars | ACCEPTED_SAMPLE | Có | Có |
| historical_trades | ACCEPTED_SAMPLE | Có | Có |
| historical_l2 | BLOCKED_PENDING_HOST_APPROVAL | — | — |
| external_event_reference | NOT_RUN | — | — |

Cửa sổ được ghép theo phạm vi công cụ và cùng cơ sở đồng hồ. Lịch sử Spot Binance 2026-12-01 UTC dùng thời gian sự kiện. Live dùng đồng hồ nhận, bao gồm ghép BBO as-of Binance/Bybit Spot. Các cửa sổ lịch sử và live được đánh giá độc lập.

- Bốn năng lực còn thiếu trước nghiệm thu gồm liquidations, historical_bars, historical_l2 và external_event_reference.
- Năng lực hiện thiếu mẫu thật gồm liquidations, historical_l2, external_event_reference.
- Năng lực chưa qua pipeline gồm liquidations, option_quotes, historical_l2, external_event_reference.
- Họ có đầu vào đã nghiệm thu trùng cửa sổ gồm F02, F03, F04, F06, F07, F10, F11, F12, F13, F14, F15, F16, F17.

[Báo cáo theo nguồn, clock và cửa sổ](evidence/accepted-coverage-2026-12-07.json) · [Manifest](evidence/real-data-acceptance-2026-12-07.json) · [Probe trước nghiệm thu](evidence/runtime-coverage-2026-12-07.json)
