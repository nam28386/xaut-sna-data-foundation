# Nghiệm thu kỹ thuật Observatory V1

Revision mã tạo bằng chứng `6c4045be8e53505de2f4940e75c422fcd9e15c2e`. Các kết quả dưới đây do tác nhân triển khai thực hiện. Độ chính xác thực nghiệm của quy tắc quan sát và phê duyệt phát hành chưa được đánh giá độc lập.

## Phạm vi thực chạy

Dùng lại kho V2, kiểm hash manifest, catalog và artifact. Dữ liệu archive Binance ngày 01-12-2026 UTC dùng nến M1 và đúng một tape aggregate theo thị trường. Hai luồng perpetual trong soak V2 có sổ lệnh replay riêng cùng đồng hồ collector. Context mark/index/funding/OI, kỳ hạn và quyền chọn được đọc theo khóa nguồn. V2 vẫn giữ bằng chứng đối chiếu execution USD-M riêng. Không tải dữ liệu mới. Raw và Parquet của Observatory được giữ ngoài GitHub. Hai SQLite manifest gốc giữ nguyên SHA-256.

| Sản phẩm | Dữ liệu thật V1 | Fixture |
|---|---:|---:|
| Measurement rows | 30.093 | 2.366 |
| State rows | 5.502 | 360 |
| Đánh giá họ tại mốc | 89.208 | 5.544 |
| Case ứng viên | 3.667 | 312 |
| Transition records | 18.234 | 1.704 |
| Điểm giá hậu nghiệm quan sát | 20.655 | 1.840 |

Có 2.656 hồ sơ thật mang parent link theo khung hoạt động tại thời điểm tạo. 3.667 là số hồ sơ thử nghiệm và có thể chồng lấn theo họ hoặc theo khung. Không suy ra độ chính xác hay tần suất độc lập từ số này.

| Nhóm | Dòng thật | Giới hạn giữ nguyên |
|---|---:|---|
| M01 | 4.439 | 35 chưa đủ warm-up. VSA là công thức thử nghiệm công khai. |
| M02 | 5.480 | 317 dòng PARTIAL trong capture. Tách aggregate khỏi execution. |
| M03 | 1.487 | 74 STALE, không dùng trong quy tắc. |
| M04 | 1.413 | L2 chỉ có scope live đã lưu. |
| M05 | 1.413 | Thay đổi displayed size là proxy. |
| M06 | 1.345 | Markout và retention ở bảng hậu nghiệm riêng. |
| M07 | 1.347 | Mốc recovery bị censor khi mất dữ liệu hoặc quá horizon. |
| M08 | 4.404 | Cấu trúc pivot online, cần thêm lịch sử cho khung dài. |
| M09 | 3.721 | Profile theo tape và tham chiếu đã biết. |
| M10 | 932 | OI đổi lượng cần native unit, thiếu futures curve và thanh lý. |
| M11 | 1.052 | Đồng quan sát, chưa chứng minh truyền dẫn. |
| M12 | 3.060 | PARTIAL. Mẫu native, chưa đủ surface/term hedge đã chấp nhận. |

## 18 họ

Tất cả 18 đặc tả và đường eligibility có trong registry. Cột mốc đủ điều kiện tính từng mốc/khung; hồ sơ mới chỉ sinh ở khởi tạo episode. Candidate không đồng nghĩa kết luận cơ chế.

| Họ | Mốc đủ điều kiện | Mốc đạt quy tắc | Case |
|---|---:|---:|---:|
| F01 | 398 | 174 | 33 |
| F02 | 1.155 | 60 | 51 |
| F03 | 1.206 | 802 | 143 |
| F04 | 1.152 | 930 | 140 |
| F05 | 658 | 168 | 21 |
| F06 | 3.544 | 3.339 | 313 |
| F07 | 1.206 | 63 | 62 |
| F08 | 0 | 0 | 0 · BLOCKED_BY_DATA |
| F09 | 0 | 0 | 0 · BLOCKED_BY_DATA |
| F10 | 1.206 | 100 | 92 |
| F11 | 870 | 726 | 113 |
| F12 | 4.366 | 652 | 507 |
| F13 | 4.404 | 1.902 | 483 |
| F14 | 4.357 | 2.007 | 510 |
| F15 | 4.366 | 2.034 | 535 |
| F16 | 3.544 | 2.656 | 329 |
| F17 | 3.623 | 2.470 | 318 |
| F18 | 658 | 142 | 17 |

## Replay, API và bằng chứng

Replay được chạy riêng trên một giờ Binance perpetual có nến đã lưu với mốc UTC ns `1796090400000000000–1796094000000000000`. DuckDB so sánh hai chiều với kết quả trong build cả ngày: **302 dòng measurement, 81 state, 1.218 đánh giá**, mỗi bảng đều không thiếu/thừa sau khi loại processing clock. Run cửa sổ sinh 71 case; trường hợp đang hoạt động trước cửa sổ không được giả định đã tồn tại trong run cửa sổ. Query F13 chính trên archive perpetual trả 226 case. Có thể lặp lại bằng `python -m observatory query MANIFEST --scope archive-perpetual --family F13 --limit 5` (bộ lọc CLI gồm cả nhãn phụ).

Đã chạy locked sync, `scripts/check_contracts.py`, `unittest discover` và các run trên. **75/75 test đạt**, gồm 62 test cũ và 13 test Observatory. Kiểm HTTP loopback và Chromium thật ở 1.440 px và 390 px cho cả dữ liệu thật và fixture. Xác nhận 12 workspace, bảng 18 họ, detail, JSON/Markdown, và con trỏ lùi ẩn case tương lai. Không có lỗi JavaScript hay HTTP trong smoke. Cloud chỉ có SSH, chưa có preview HTTP được cấu hình. Ảnh từ run thật nằm ngoài Git; ảnh dưới đây từ fixture tổng hợp đã chạy. [Ảnh terminal](images/observatory-fixture-v1.png) · [Dữ liệu nghiệm thu và tên test](../evidence/observatory-v1.json)

## Cổng phát hành

| Cổng Observatory | Kết quả | Bằng chứng hoặc phần mở |
|---|---|---|
| O0 Hợp đồng và registry | PASS | Hợp đồng Foundation giữ nguyên, 12 nhóm và 18 họ. |
| O1 Input thật và tính đủ điều kiện | PARTIAL | Có dữ liệu thật cả 12 nhóm ở mức mô tả. Thiếu L2 lịch sử, quote-age/same-strike, thanh lý và tham chiếu ngoài; warm-up khung dài hữu hạn. |
| O2 Temporal integrity / replay | PASS | Prefix fixture và so sánh cửa sổ thật. Availability giữ null, outcome tách bảng. |
| O3 Episode và Case Library | PASS | 16 họ có case thử nghiệm, 2 họ abstain; tìm kiếm và xuất hồ sơ có test. |
| O4 Terminal offline | PASS | HTTP local và Chromium smoke trên hai dataset. |
| O5 Kiểm định thực nghiệm | NOT_RUN | Ngưỡng thử nghiệm và chưa đánh giá ngoài mẫu. |
| O6 Phê duyệt độc lập | NOT_RUN | Chờ người đánh giá riêng và quyết định operator. |

Foundation V2 giữ **G0 PASS, G1–G6 PARTIAL, G7/G8 NOT_RUN**. Bybit cross-sequence chưa kết luận theo venue. Surface và hedge cơ chế thật còn thiếu comparability, tuổi quote và cùng strike. F01/F11 thiếu sự kiện ngoại sinh và đồng bộ clock venue. Cổng quota chỉ áp logic cho writer hợp tác. Xiết quyền truy cập và retention là điều kiện của kho phiên.

Người đánh giá dùng commit cuối của nhánh, xác minh revision mã và hash input, chạy suite locked, build fixture e2e và so sánh Parquet theo cửa sổ ở trên nếu vẫn có quyền kho. Kiểm chapter masks, raw lineage, đồng bộ clock sau reset, aggregate/individual partition, status abstain F08/F09, và không có đường lấy outcome vào feature NOW. Kiểm UI thử append dữ liệu và kéo lùi con trỏ. Phát hành và nghiên cứu cơ chế ngoài mẫu cần quyết định riêng.
