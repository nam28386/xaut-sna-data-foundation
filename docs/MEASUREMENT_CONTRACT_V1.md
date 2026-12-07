# Hợp đồng đo lường V1

Registry máy đọc được nằm tại [configs/observatory-v1.json](../configs/observatory-v1.json). Nhóm có ID ổn định M01–M12, version `1.0.0`, input conditions, công thức, đơn vị, warm-up, quality, null và giới hạn. Khóa trường tương ứng là `<group_id>.<name>` cùng version. VSA dưới đây là công thức thử nghiệm vì hồ sơ truy cập được trong phiên không chứa định nghĩa Atlas gốc. Toàn bộ ngưỡng nghiên cứu được định riêng trong `parameters.thresholds`.

| ID | Công thức và phạm vi đã cài |
|---|---|
| M01 | OHLCV ghép từ đủ M1 đóng, UTC khóa lịch. Return chia close trước. Displacement thân nến, vị trí đóng, relative volume/range so nến trước, effort/result và độ lệch chuẩn population của return trailing. Phút 0 volume chỉ xác nhận khi nến có lượng 0; phút mất nến làm gián đoạn warm-up. |
| M02 | BUY taker dương, SELL âm; giữ aggregation, unit và namespace. Imbalance chia tổng lượng có dấu đã biết. CVD theo tape của session, intensity, tỷ lệ cùng chiều, burst lớn nhất theo giây và mean interarrival. Historical dùng Binance aggregate đã kiểm, không ghép raw execution vào volume. |
| M03 | Midprice, spread native, bps và tick nếu tick-size có metadata; top imbalance và recency. Mỗi quote gốc phải đạt `BookAsOf`; as-of online giữ quote đã quan sát trong 500 ms, ngắt khi epoch/gap/transport làm mất hiệu lực. |
| M04 | OFI đỉnh sổ từ thay đổi giá/lượng theo hai trạng thái liền kề hợp lệ. Depth top N trong frontier, giới hạn recency của level, depth theo bps quanh mid và tâm lượng. Snapshot/invalid là biên đoạn. |
| M05 | Depletion và replenish lượng hiển thị với level có mặt cả trước và sau. Depth deficit, tỷ lệ refill, sweep-like khi tape và hướng dịch chuyển top phù hợp. Phạm vi MBP. |
| M06 | Displacement mid cùng epoch, trị tuyệt đối, dấu flow, tỷ lệ mỗi lượng trong cửa sổ. Markout/retention/decay/adverse excursion ghi ở outcome riêng và có trạng thái censor. |
| M07 | Lấy depth và spread trước shock làm tham chiếu. Ghi thời gian spread về mốc và phần depth quan sát được. Censor nếu quá horizon, đổi epoch hoặc khoảng đứt dữ liệu. |
| M08 | Wave theo bar đóng, swing ứng viên theo đổi dấu bước gần nhất, displacement, pullback, duration, propagation, deceleration, re-initiation, maturity và bất đồng giữa khung. Khung chưa đủ warm-up giữ null. |
| M09 | VWAP, volume-at-price, phần lượng/span quanh mốc close đã biết, dịch chuyển VWAP, acceptance/rejection và compression/release mô tả. Một tape và đơn vị theo phạm vi. |
| M10 | Mark/index, premium native, OI và chênh OI nếu cùng sensor/unit, funding/interval, expiry metadata. Thiếu OI unit hoặc liquidation giữ giới hạn; chưa có futures curve đủ. |
| M11 | Cặp cùng XAUT/USDT settlement USDT, quote backward-only và metadata venue riêng. Chênh mid, thay đổi tương đối và lệch thời điểm nhận. Không quy thứ tự matching engine hoặc tác động nhân quả. |
| M12 | Strike/expiry, IV/Greeks/OI, moneyness, spread và eligibility quote. Đếm phân bố native theo ảnh chụp. Kiểm khả năng tạo surface theo strike/expiry cùng unit, multiplier, loại quyền chọn và reference. Mẫu chưa đáp ứng điều kiện; kịch bản long/short gamma chỉ nêu giả định định tính. |

## Clock, schema và chất lượng

`measurements` và `states` có UTC ns event, publication, receive, input-ready, processing, availability và anchor. Processing lấy giờ build. Availability của feature thực tế chưa quan sát nên để null. `archive_event_utc_simulated` dùng thời gian sự kiện cho tape và bar-end cho đóng nến, không gán lịch sử local receive. `collector_receive_utc` dùng receive hoặc input-ready bản tin book. Tại cùng clock, xử lý book/trade/bar theo thứ tự ổn định và kiểm nguồn với Foundation V2. Tape archive chia nửa mở tại biên nến. Peer join chọn giá trị đã có tại anchor và có freshness, không nội suy từ sau neo.

Giá trị chuẩn lưu Decimal(38,12). Giá, native unit, aggregation, interval, instrument version và parent artifact giữ trong metadata/lineage. Chi tiết số cột ở `observatory/contracts.py`. State biểu diễn mười chiều bằng quy tắc xác định. Outcome không xuất hiện trong schema trạng thái hay đầu vào evaluator. Prefix test bỏ qua sự khác biệt processing time giữa các run bằng clock cố định.

Giới hạn V1: impact/retention là mô tả theo episode, không chuẩn hóa theo horizon cố định; refill và auction profile dùng phạm vi đã quan sát; surface chỉ có kiểm eligibility và phân bố native ở dữ liệu hiện có; không có dự đoán hoặc hiệu chuẩn cơ chế.
