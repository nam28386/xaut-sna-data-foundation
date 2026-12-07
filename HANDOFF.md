# Bàn giao Data Foundation cuối

Checkout /workspace/xaut-sna-data-foundation, nhánh xaut/final-data-foundation-acceptance, tiếp nối baseline 81520b9cda57a6b5ec5affeefa4d01b36f483430. Mạng Cloud restricted được thực thi. Kho tạm /workspace/scratch/xaut-real-acceptance/store giữ raw ngoài Git trong phiên được phép.

**21/24 năng lực có mẫu thật, 20/24 qua pipeline và 16/18 họ có đầu vào nghiệm thu trùng cửa sổ.**

| Cổng | Trạng thái | Bằng chứng hoặc việc còn lại |
|---|---|---|
| G0 · Hợp đồng | PASS | 43 kiểm thử đạt; các ID và hợp đồng đóng băng giữ nguyên. |
| G1 · Khám phá nguồn | PARTIAL | Tái xác minh công cụ đang hoạt động, metadata, WS và candle REST. Còn thiếu sự kiện thanh lý nếu stream không phát payload. |
| G2 · Lịch sử | PARTIAL | Bốn archive cũ còn nguyên; archive execution mới xác minh toàn bộ M1 USD-M. Historical L2 chờ quyền mạng. |
| G3 · Thu thập | PARTIAL | Phiên đồng thời mất 902.08 giây theo trình điều phối. Xem giới hạn, ngắt, và thời gian book hợp lệ riêng từng kết nối. |
| G4 · Tái dựng | PARTIAL | Hai lượt replay được đối chiếu nội dung, hash và bất biến độ sâu. Tái kiểm theo execution giải thích đủ sai khác M1 USD-M. |
| G5 · Lưu trữ | PASS | Xác minh 25286 raw chunk và lineage Parquet. SQLite integrity check đạt. Dùng 71084205 / 1073741824 byte. |
| G6 · Độ phủ | PARTIAL | 21/24 năng lực có mẫu thật, 20/24 qua pipeline và 16/18 họ có đầu vào nghiệm thu trùng cửa sổ. |
| G7 · Đánh giá độc lập | NOT_RUN | Chờ đánh giá commit được đóng băng. |
| G8 · Vận hành 24 giờ | NOT_RUN | Chờ runtime persistent được phép và bằng chứng 24 giờ. |

## Bàn giao cho người đánh giá độc lập

- Checkout đúng SHA ứng viên rồi chạy uv sync --locked --python 3.12, uv run --locked python scripts/check_contracts.py và uv run --locked python -m unittest discover -s tests -v.
- Sinh lại báo cáo bằng uv run --locked python scripts/report_coverage.py --manifest evidence/final-data-foundation-2026-12-07.json. Nếu kho được cấp quyền vẫn hiện diện, thêm --verify-local để kiểm từng đường dẫn và SHA-256. Nếu kho hết phiên, ghi rõ tình trạng và chỉ tải lại mẫu tối thiểu sau khi được phép.
- Chạy uv run --locked python scripts/audit_usdm_volume.py --executions /workspace/scratch/xaut-real-acceptance/store/real/audit/XAUTUSDT-trades-2026-12-01.zip. Kiểm dải ID của hai nhóm băng phút, lượng sau biên, số dòng và việc giữ timestamp aggTrade.
- Soát replay old/new và mốc input_ready_ts_ns. Kiểm cửa sổ bắt đầu sau snapshot, chỉ dùng quote đã nhận trước neo, và tách age quote native khỏi publication lag và recency của matching book.
- Rà ID và phạm vi của từng họ. Cửa sổ quan sát ngắn chỉ chứng minh đầu vào kỹ thuật. G7 và G8 giữ NOT_RUN.

## Phần còn mở

- Thanh lý ghi SUBSCRIBED_NO_EVENT_OBSERVED. Nguồn sự kiện bên ngoài vẫn là phần mở rộng riêng.
- Tuổi quote native có 0 dòng có timestamp xác minh trong mẫu ticker. Không gán bằng đồng hồ L25. Không suy luận hedge flow, dealer inventory hoặc gamma ký dấu.
- Mức cao cho lịch sử L2. Tardis giữ BLOCKED_PENDING_HOST_APPROVAL. Cần duyệt chính xác s3.us-east-1.wasabisys.com và kiểm lại quyền sử dụng mẫu. [Quy trình tích hợp riêng](docs/RECOVERY.md#bàn-giao-riêng-tardis-historical-l2)
- Mức vừa cho đối chiếu Bybit. Open của nến chính thức trong 14 mẫu bằng close phút trước; chưa dùng định nghĩa đó thay cho OHLC trade-only.

[Manifest mới](evidence/final-data-foundation-2026-12-07.json) · [Ma trận JSON](evidence/final-coverage-2026-12-07.json) · [Bằng chứng](EVIDENCE.md)

## Bàn giao ứng viên remediation V2

Nhánh phát triển `xaut/data-foundation-remediation-v2`. Revision mã tạo bằng chứng `08027b2b63602af270bf8f12879088e398df278c`. Sau khắc phục, 62/62 test đạt. Coverage strict là 21/24 mẫu, 20/24 pipeline và 16/18 họ có overlap. Sáu phiên replay tái lập 20.146 BBO và 167.266 mức checkpoint. Dùng `BookAsOf`, mask BBO/OFI và lineage từng mức depth khi phát triển Measurement Engine offline. Trong hồ sơ V2, G0 PASS, G1–G6 PARTIAL, G7/G8 NOT_RUN. Các nội dung phía trên là bàn giao của ứng viên trước đó.

[Khắc phục và quy trình retest](docs/REMEDIATION_REPORT.md) · [Test thực chạy](evidence/remediation-test-results-v2.json) · [Hồi quy](evidence/remediation-real-data-v2.json) · [Coverage](evidence/remediation-coverage-v2.json) · [Readiness](docs/MEASUREMENT_READINESS_V2.md)

## Bàn giao Observatory V1

Nhánh `xaut/sna-observatory-v1`, phần mã tạo bằng chứng ở `6c4045be8e53505de2f4940e75c422fcd9e15c2e`. Bộ hạ nguồn hoạt động offline với 12 nhóm đo, 18 đặc tả, episode và case, replay, terminal và kiểm schema/hash Parquet. Run thật có 30.093 dòng đo và 3.667 hồ sơ ứng viên thử nghiệm; F08/F09 abstain. Khi kho thật hết quyền, dùng fixture có nhãn riêng. Foundation và G7/G8 giữ nguyên. Chờ người đánh giá độc lập thực hiện retest.

[Kiến trúc](docs/OBSERVATORY_SCOPE_V1.md) · [Cách chạy](docs/OBSERVATORY_USER_GUIDE.md) · [Nghiệm thu và quy trình kiểm](docs/OBSERVATORY_ACCEPTANCE.md) · [Evidence](evidence/observatory-v1.json)

## Bàn giao ứng viên đóng gói Observatory

Nhánh `xaut/sna-observatory-release-candidate` bắt đầu từ V1 đóng băng. Dùng profile để chọn root được cấp quyền, tạo dataset bất biến, rồi chạy build, replay và terminal. Checkout Linux sạch cài được từ lock và đạt 85/85 test. Bản chạy thật đọc lại kho tạm hiện có, tái lập tape riêng và không mở tải mới. Chromium đã kiểm 12 workspace trên fixture và dữ liệu thật. Launcher WSL2 có quy trình sử dụng và cần một lượt kiểm thực tế trên Windows.

[Ma trận nghiệm thu](docs/PRODUCTIZATION_REPORT.md) · [Manifest](evidence/productization-v1.json) · [Handoff review độc lập](prompts/INDEPENDENT_RELEASE_REVIEW.md)

## Chốt repository cho IDE cục bộ

Bắt đầu từ ứng viên `584d1b33d525129c0340bae7ee58434642c28cb6`. Điểm vào mới tập hợp lệnh clone, môi trường khóa, fixture, quy trình dữ liệu thật và cách mở nhánh tiếp theo từ tag ứng viên. Các capture thật gốc giữ trạng thái `ORIGINAL_LIVE_DATA_NOT_PORTABLE` theo quyền hiện tại. Đối chiếu bản clone đích với SHA giao hàng ở draft PR #2.

[Bàn giao IDE](docs/LOCAL_IDE_HANDOFF.md) · [Prompt tiếp nối](prompts/RESUME_LOCAL_IDE.md) · [Index trạng thái](configs/project-state.json) · [Kiểm kê dữ liệu](docs/DATA_RECOVERY_INVENTORY.md)
