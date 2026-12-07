# Case Library và schema V1

Mỗi run mới ghi thư mục `normalized/observatory-v1` của namespace được cấp quyền. Manifest ghi version, scope, clock, SHA-256, schema và số dòng tệp được kiểm khi terminal mở. `observatory/contracts.py` là định nghĩa Arrow. Terminal chạy DuckDB memory trên Parquet chỉ đọc.

| Bảng | Chính sách |
|---|---|
| measurements / states / evaluations | Đến anchor, có provenance và trạng thái theo nhóm/họ. |
| cases | Khóa case/dataset/code, instrument/venue/session, anchor, nhãn chính/phụ, parent/previous, premise, phản chứng, hypotheses, invalidation, VSA, quality và outcome ID. |
| case_past | State gần nhất cùng khung trước anchor. Có thể không có khi bắt đầu cửa sổ. |
| case_now | Số đo tại neo cùng raw ref và normalized parent hash. Không có outcome. |
| episodes | Vòng đời nối thêm theo mốc quan sát. End chỉ có khi xác nhận completion/invalidation. |
| outcome_path | Đường giá theo mốc đã quan sát sau neo, có giá native và lineage riêng. |
| outcomes | Đường giá tóm tắt về sau, markout, retention, decay, adverse excursion, end nếu đã quan sát và censor. Truy vấn riêng và có điều kiện cursor. |

Độ giống dùng RMS của khoảng cách chuẩn hóa theo các features có mặt ở hai case. Fit mean/σ trên tối đa 300 mốc **trước** neo, cùng scope/scale/clock. Loại field thiếu mẫu hoặc σ bằng 0; cần ít nhất ba field chung. Trả reference ID, cutoff, feature, khoảng cách. Đối lập xếp từ xa trong cùng tập so sánh. Kết quả không dựa vào outcome.

Bộ lọc DuckDB gồm family chính hoặc phụ, thời gian, instrument/scope, vòng đời tại cursor, giá, VSA, flow, liquidity và quality. Endpoint export Markdown/JSON có thể giữ hậu nghiệm ẩn, và chỉ hiển thị hậu nghiệm có timestamp đã đến cursor.
