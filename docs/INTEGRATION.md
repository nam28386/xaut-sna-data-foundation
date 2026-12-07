# Tích hợp dữ liệu XAUT và phạm vi xác minh

## Kết nối nguồn

Ngày 07-12-2026, chạy `uv run --locked python scripts/probe_connectivity.py --seconds 60` trên commit nền `69f4325`. Proxy trả CONNECT 403 cho ba HTTPS và ba WebSocket. Công cụ bỏ qua 11 REST và ba cấu hình WS còn lại trên các host bị chặn. Không có ACK, payload, độ trễ thị trường hoặc dữ liệu ngày nào được xác minh trong phiên này. Derive, Bybit Archives, Tardis và Binance Public Data giữ trạng thái của bằng chứng trước vì chính sách được kiểm tra vẫn chưa thay đổi. [Ma trận nguồn](../SOURCE_REGISTRY.md) · [Chứng từ lần chạy](../evidence/real-integration-connectivity.json)

## Archive và thời gian

- `backfill` xác minh nội dung ZIP với checksum chính thức trước khi lưu, giới hạn dữ liệu tải và kích thước khai nén. ZIP đã xác minh được dùng lại theo venue, sản phẩm, loại dữ liệu và ngày UTC. Nếu gián đoạn trước khi commit, lệnh chạy lại ở mức tệp; chưa hỗ trợ nối tiếp tại offset byte.
- `normalize-history` xuất Binance Spot/USD-M M1 và aggTrade từ ZIP đã lưu. Phân vùng theo ngày sự kiện UTC, giữ mã công cụ kèm phiên bản metadata, hash ZIP, tham chiếu raw và dòng CSV. Giá và lượng giữ dạng Decimal. Thời điểm nhận tại quá khứ và thời điểm khả dụng để trống.
- `reconcile-bars` chỉ đối chiếu những khoảng có cùng mã phiên bản, cùng đơn vị và đúng một loại tape. Kiểm số bản ghi và volume trong fixture; với aggTrade chỉ so được volume, không coi mỗi bản ghi là một giao dịch lẻ. Chưa chạy so sánh trên thị trường thật.
- Mốc đầu tiên cần xác minh là một ngày UTC đã đóng, đủ bốn tệp Spot/USD-M, M1/aggTrades. Chưa mở rộng lịch sử lên 30 ngày. Bybit và Tardis cần kiểm riêng schema, quyền và độ sâu.

## Sổ lệnh và thu thập

- `collect-streams` chạy tối đa tám cấu hình nguồn công khai đồng thời, mỗi cấu hình một topic, với tối đa 10.000 frame và 0–3 lần nối lại có backoff. Một lần reconnect dùng kết nối và lần ghi mới. Nếu mất chuỗi, frame gây lỗi và ranh giới được lưu trước khi nối lại. Với Binance depth, kết nối mới lấy snapshot mới. Với Bybit, kết nối mới chờ snapshot của sàn. Từ chối mạng, từ chối từ nhà cung cấp hoặc giới hạn tốc độ sẽ dừng việc thử lại trên host tương ứng.
- Capture ghi raw trước khi nhận diện trạng thái sổ. Trong khi đợi snapshot Binance, nhận frame qua WebSocket và giữ đệm kiểm tra tối đa 32 frame depth, bên cạnh hàng đợi thư viện. Đồng hồ nhận là thời điểm ứng dụng đọc payload, không phải timestamp tại socket hoặc độ khả dụng trong quá khứ.
- `replay` ghi `book_updates`, `book_checkpoints`, `book_levels`, `bbo` và `quality_intervals`. Quyền chọn ghi mức thay đổi vào `option_book_updates`. Checkpoint lưu toàn bộ mức giá mà luồng đã quan sát, theo stride cấu hình; delta và xóa mức có kích thước 0 giữ riêng native sequence. Không mở rộng độ sâu vượt quá phạm vi snapshot/topic nguồn. Từng kênh, ngày UTC và mã phiên bản giữ liên kết raw riêng. Dữ liệu availability chưa biết để null.
- Hạn mức kho dùng chung namespace cho raw, Parquet, manifest, journal và staging, đếm dung lượng tệp và chừa chỗ cho journal lúc ghi. Chính sách thời gian lưu được ghi vào manifest. Không tự xóa dữ liệu. Thiếu dấu vết ingest hoặc mất chuỗi cần điều tra theo từng kết nối. Việc xuất nhiều bảng xuất bản nguyên tử theo từng tệp; lần gián đoạn có thể để lại một phần bảng đã commit.
- G3 yêu cầu smoke thị trường thật 60–120 giây. Một soak 900 giây cần `--allow-soak` và quyền lưu trữ. Luôn dùng thời gian thực tế, lý do dừng và số frame; giới hạn frame có thể kết thúc sớm hơn. Chưa chạy smoke thực và chưa có chứng cứ vận hành 24 giờ.

## Bảng phái sinh và metadata

| Bảng | Trường và điều kiện |
|---|---|
| `instruments` | ID theo venue, market, mã native và hash metadata. Có base, quote, settle, strike/expiry/call-put nếu có, tick và lot. Multiplier và đơn vị để null nếu metadata chưa xác minh. |
| `futures_state` | Mark, index, OI, OI unit, funding, chu kỳ và thời điểm kế tiếp khi nguồn cung cấp. Premium chỉ lấy khi có trường native phù hợp. Các snapshot thiếu trường giữ null. |
| `liquidations` | Giá, lượng, hướng native và hai đồng hồ nguồn. Binance ghi hướng lệnh theo forceOrder công khai; Bybit ghi hướng vị thế và giá bankruptcy theo đặc tả kênh. Không suy luận tổng thanh lý từ số frame. |
| `option_chain` | Metadata strike/expiry/type, bid/ask và kích thước, IV ba phía, Greeks, OI, khối lượng, giá tham chiếu và tuổi quote khi có timestamp riêng. Chất lượng phân biệt thiếu, rỗng, một phía, stale, lỗi đồng hồ hoặc không biết tuổi. |
| `option_trades` | Trade ID và phạm vi, giá/lượng native, phía chủ động khi tài liệu có, các đồng hồ riêng. Topic Bybit theo underlying được ghi raw ở cấp XAUT và chỉ về mã cụ thể sau khi lọc đúng symbol. |
| `option_book_updates` | Delta/snapshot depth theo symbol từ danh mục option đang giao dịch, thông qua cùng engine L2. |

`discover` đọc Binance Spot/USD-M và Bybit spot/linear/inverse/option. Bybit ghi từng trang trước khi parse. Topic ticker và L25 dùng đúng mã Bybit có trạng thái Trading, chưa đáo hạn và có metadata nhận trong 15 phút. Tài liệu và fixture không xác định dữ liệu thật có đủ mọi trường. Derive SDK, dữ liệu lịch sử L2 và tham chiếu thời sự F01/F11 vẫn chưa có dữ liệu xác minh.

Ma trận 18 họ và 24 năng lực lưu riêng trạng thái cấu hình, kết nối, payload, schema fixture, replay fixture, lịch sử và vận hành. Kết quả thị trường vẫn là 0/24 và không có cửa sổ đồng thời cho họ nào. [Ma trận đọc bằng máy](../evidence/capability-coverage.json) · [Ma trận đọc cho người](../COVERAGE.md)
