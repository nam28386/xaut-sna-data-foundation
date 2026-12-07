# XAUT SNA · Khắc phục Data Foundation V2

V2 đủ phạm vi để bàn giao cho người đánh giá độc lập. Khuyến nghị **CONDITIONAL_ACCEPTANCE** cho phát triển Measurement Engine offline trong phạm vi dữ liệu đã kiểm. Người triển khai thực hiện các lần tái kiểm dưới đây. G7 và G8 giữ `NOT_RUN`.

- Baseline đóng băng `bbdef625f87be34ad9ffe2c6640b37cf81e93e81`. Nhánh mới `xaut/data-foundation-remediation-v2`, revision mã tạo bằng chứng `08027b2b63602af270bf8f12879088e398df278c`. Commit bàn giao kế tiếp chứa báo cáo và evidence.
- Checkout `/workspace/xaut-sna-data-foundation`. Python 3.12.14, uv 0.13.9 và SQLite 3.53.1 chạy với dependency lock đã có. Mạng Cloud restricted được thực thi. Hồi quy dùng dữ liệu đã lưu.
- Hợp đồng, cấu hình, 43 test cũ và manifest đóng băng được giữ nguyên. `docs/BUILD_PLAN.md` không có trong checkout baseline. Ba báo cáo G7 và các script/log tái hiện có trong kho phiên. Hồ sơ đã rút thông tin nhạy cảm được lưu tại [bản lưu baseline](reviews/bbdef625/README.md).

## Ma trận chín phát hiện

| ID · Mức | Hành vi baseline và nguyên nhân | Sửa hoặc giới hạn | Kết quả |
|---|---|---|---|
| G7-01 · HIGH | Tệp sai nội dung vẫn được tính nếu SHA đúng, cờ manifest tự khai và một leg cũng có thể tính cross-venue. | Kiểm kiểu/schema, số dòng, raw catalog, khớp giá/lượng/clock thể hiện trong raw, khóa metadata và vai trò hai leg. Tái dựng neo live và kiểm cửa sổ lịch sử từ archive. | FIXED_AND_RETESTED |
| G7-02 · HIGH | Xóa mức cuối ở một phía vẫn phát BBO thành công vì chỉ dựa trạng thái sequence. | Giữ trạng thái replay và loại BBO thiếu phía. Mask `bbo_eligible` và `ofi_eligible` theo hai phía và continuity. | FIXED_AND_RETESTED |
| G7-03 · HIGH | Snapshot REST không đóng khoảng RECOVERING ở WS khác connection. As-of có thể vượt break; nến Binance cần binding request. | Dùng epoch/role, quality interval, `BookAsOf`, request URL có symbol/interval đúng. Retest fixture và 314 liên kết L25. | FIXED_AND_RETESTED |
| G7-04 · HIGH | Publish file đứng trước SQLite commit, lần ghi lặp vẫn tạo staging, hai namespace có thể tiêu dùng đồng thời. | Khóa chia sẻ, preflight, journal reservation, staging hữu hạn, xử lý lặp trước khi ghi. Restart phân loại vào quarantine hoặc giữ chunk đã commit. | FIXED_AND_RETESTED |
| G7-05 · MEDIUM | Khử trùng theo lần gọi; snapshot level không ghi mốc riêng sau khi duy trì qua session. | Dedup theo identity/aggregation, báo economics conflict, checkpoint mang ref và input-ready riêng cho level. | FIXED_AND_RETESTED |
| G7-06 · MEDIUM | Fixture Bybit có u tăng và seq lùi. Chưa chứng minh bất biến chặt hơn cho nguồn. | Bảo toàn trường seq ở depth, giữ quy tắc u hiện có. Chờ đặc tả venue/trace theo channel. | OPEN |
| G7-07 · HIGH | Không có tuổi quote native, trade đúng strike trong phiên và multiplier đủ cho diễn giải hedge. | Giữ native age null, ghép book theo epoch cùng key và có freshness. F08/F09 vẫn PARTIAL. | ACCEPTED_LIMITATION_PENDING_OPERATOR |
| G7-08 · HIGH | Soak 902,08 giây, Bybit cap 10.000 và có transport gap. 24 giờ chưa được quan sát. | Collector trả `QUOTA_EXHAUSTED` kèm trạng thái boundary và frame chưa commit. Chờ vận hành được phép. | OPEN |
| G7-09 · MEDIUM | Clock dữ liệu có ngữ nghĩa khác nhau, còn thiếu historical L2, thanh lý và event reference. | Guard giữ 500 ms/1,5 s/700 ms. Feature availability giữ null. Các nguồn thiếu giữ nguyên trạng thái. | ACCEPTED_LIMITATION_PENDING_OPERATOR |

[Sổ khắc phục từng finding, module, phạm vi họ/năng lực và tiêu chí retest](../evidence/remediation-findings-v2.json)

## Kiểm thử và sự cố ghi

Trước khi sửa, 43/43 test baseline đạt. Cả sáu thử nghiệm đối nghịch đã tái hiện hành vi bị thách thức gồm artifact sai nội dung, BBO một phía, as-of qua gap, Bybit seq hồi quy, orphan khi INSERT lỗi và staging vượt quota khi ghi lặp. Dòng `ok` của harness baseline nghĩa là đã thấy hành vi cần kiểm tra.

Sau sửa, các lệnh locked thoát 0. Có **62/62 test đạt** gồm 43 test cũ và 19 test mới, 0 fail, 0 skip. Trên fixture, tiến trình bị kết thúc ở bốn biên: trước fsync, staging hoàn tất, sau publish trước commit và sau commit. Kết quả restart đưa staging/raw chưa commit vào quarantine hoặc giữ indexed chunk đã commit. Lỗi SQLite INSERT được thử bằng trigger. Kiểm tra tiếp manifest với file thiếu/hỏng, retry, journal reserve, mở rộng gzip/ZIP và Parquet, cạnh tranh hai namespace và collector cạn quota. Báo cáo kết quả kèm lệnh, exit code, tên test và hash log. [Kết quả thực chạy](../evidence/remediation-test-results-v2.json)

V2 chọn quarantine cho raw chưa commit vì catalog chưa xác nhận code revision và retention của những bản ghi đó. Tệp được giữ nguyên nội dung bên ngoài catalog hoạt động. SQLite mất trang hoặc lỗi thiết bị lưu trữ nằm ngoài fault injection đã chạy. Check quota tính dung lượng logic của tệp thường, kể cả staging, archive, DB và journal trong shared root. Các writer hợp tác giữ khóa xuyên reservation và publish. SQLite dùng journal DELETE với dự phòng rollback và giới hạn tăng trang. ZIP giải nén theo luồng để kiểm kích thước; Parquet serialize có giới hạn byte trước publish. Bảo đảm này phụ thuộc writer dùng cùng root, cùng mức ngân sách và giao thức khóa. Filesystem block rounding, metadata allocation, tiến trình bên ngoài và retention lifecycle cần phép kiểm riêng. Chưa có host-level project quota được chứng minh. G5 giữ PARTIAL trên cơ sở đó.

## Hồi quy dữ liệu thật

Run `remediation-v2-bb012a5648474b448dc85e88bc9dc369` lưu dưới kho được phép với tên mới. Hai manifest SQLite của bản gốc giữ nguyên hash. Tổng dung lượng **83.964.207 / 1.073.741.824 byte** sau run cuối, gồm 6.443.148 byte tăng trong run cuối và Parquet của run chẩn đoán trước. Raw không tải thêm. Kiểm strict coverage mất 33,337 giây với RSS đỉnh 393.048 KiB. Replay thực mất 74,043 giây với RSS đỉnh 876.368 KiB. Các tiến trình thực hiện song song trên Cloud.

| Đối chứng | Kết quả |
|---|---|
| Binance USD-M | 114.770 execution, 55.685 aggregate, 1.440 M1. Sai khác volume/count khi đối chiếu execution bằng 0. Bốn sai khác phút khi nhóm theo timestamp aggregate vẫn được giải thích. |
| Replay và DuckDB | Sáu kết nối dựng hai lượt cùng hash, 20.146 BBO và 167.266 dòng level khớp bản cũ. 137 dòng checkpoint gồm checkpoint hợp lệ và marker khôi phục/trạng thái. DuckDB count khớp Parquet theo bảng. |
| Clock và continuity | Dữ liệu đã hợp lệ giữ giá, lượng và thời gian. File V2 thêm role/epoch, mốc nguồn theo level và mask OFI/BBO. RECOVERING được đóng theo input-ready của stream khi nối cầu. Feature availability null. |
| Options | 1.166 ticker và 314 L25 link đúng mã như trước. 0 native quote age. Giới hạn trade đúng strike và Derive riêng vẫn áp dụng. |
| Coverage | `ARTIFACT_VERIFIED_REPRODUCTION` đạt 21/24 mẫu, 20/24 pipeline, 16/18 họ. Xác minh chặt giảm số quan sát khai báo được chấp nhận từ 116 xuống 83; những cap tổng vẫn có bằng chứng khác. F01 306, F05/F18 454, F11 453. |
| Phạm vi lịch sử | Giữ UTC archive tách khỏi receive-clock live. Biên cuối dữ liệu giao dịch Spot đổi sang dạng nửa mở để gồm tick cuối. Năm cửa sổ trình bày theo họ đổi 1 ns ở end; số neo live giữ nguyên. |
| Hạn chế nguồn | `option_quotes` có mẫu nhưng chưa qua acceptance, Tardis `BLOCKED_PENDING_HOST_APPROVAL`, `liquidations` `SUBSCRIBED_NO_EVENT_OBSERVED`, `external_event_reference` `NOT_RUN`. |

Những quan sát cũ được từ chối trong strict mode gồm các claim L2/BBO ngoài phiên được replay trong bộ coverage, các claim có count ngữ nghĩa khác khi kiểm nội dung, và một số nguồn chưa có phép xác minh native trong reporter. Việc hạ số claim là hệ quả dự kiến của phạm vi kiểm. Mã không nâng những cửa sổ thiếu chứng cứ chỉ để đạt tỷ lệ cũ. [Manifest hồi quy](../evidence/remediation-real-data-v2.json) · [Coverage V2](../evidence/remediation-coverage-v2.json) · [Readiness](MEASUREMENT_READINESS_V2.md)

## Ma trận G0–G8

| Cổng | Trạng thái | Phạm vi |
|---|---|---|
| G0 | PASS | Hợp đồng không đổi, cấu hình 18/24/14, 62 test đạt. |
| G1 | PARTIAL | Nguồn đã chụp có danh tính và payload; sự kiện thanh lý và tham chiếu ngoài chưa xác minh. |
| G2 | PARTIAL | Archive ngày mẫu kiểm được. Historical L2 và mục tiêu 30 ngày còn mở. |
| G3 | PARTIAL | Dùng lại soak bị cap/backlog và reconnect. Test quota fixture đã đạt. |
| G4 | PARTIAL | Replay và mask đã tái kiểm đủ sáu phiên. Nguồn sâu ngoài phạm vi và Bybit cross seq chưa kết luận. |
| G5 | PARTIAL | Restart/fault và quota cho writer hợp tác đã qua test. Cần runtime/retention và kiểm mức filesystem. |
| G6 | PARTIAL | 21/20/16 theo artifact và scope đã kiểm; F08/F09 thiếu đầu vào. |
| G7 | NOT_RUN | Tái kiểm của tác nhân triển khai. Chờ người đánh giá độc lập trên commit cuối. |
| G8 | NOT_RUN | Chưa có 24 giờ trong runtime được phép. |

## Bàn giao cho người đánh giá độc lập

Checkout tip nhánh V2 và xác nhận commit hồ sơ chỉ khác revision mã tạo bằng chứng `08027b2b63602af270bf8f12879088e398df278c` ở tài liệu/evidence. So hash hợp đồng, thử 62 test, chạy bốn mốc crash và hai writer vào synthetic storage. Dùng đúng base manifest đã đóng băng và một run mới để chạy các lệnh sau:

```sh
UV_OFFLINE=1 uv sync --locked --python 3.12
UV_OFFLINE=1 uv run --locked python scripts/check_contracts.py
UV_OFFLINE=1 uv run --locked python -m unittest discover -s tests -v
UV_OFFLINE=1 uv run --locked python scripts/report_coverage.py --manifest evidence/final-data-foundation-2026-12-07.json
UV_OFFLINE=1 uv run --locked python scripts/report_coverage.py --manifest evidence/final-data-foundation-2026-12-07.json --verify-local
UV_OFFLINE=1 uv run --locked python scripts/replay_remediation.py
```

Chỉ chạy hai lệnh đọc kho thật cuối khi quyền lưu và tệp thực tế còn hiệu lực. Khi hết quyền kho, ghi rõ `MANIFEST_ONLY_REPRODUCTION` và yêu cầu operator cấp phạm vi bằng chứng mới. Đối chiếu lại số dòng/neo và test adversarial cho đúng nội dung, source/metadata, bao phủ clock, hai leg và trạng thái sau crash. Thử nghiệm độc lập phải tự phân loại lỗi mới và không cập nhật G7 bằng kết quả của sprint này. [Hồ sơ trước khắc phục](reviews/bbdef625/README.md)
