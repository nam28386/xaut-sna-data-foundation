# Xử lý sự cố

| Triệu chứng | Kiểm tra và cách tiếp tục |
|---|---|
| Git clone trả 404/403 | Kiểm tra tài khoản được cấp quyền repository private. Không đưa token vào URL. |
| Thiếu uv/Python | Cài uv trong Linux/Ubuntu WSL2. `uv sync --locked --python 3.12` cần cache phù hợp nếu chạy offline. |
| Native Windows dừng | Dùng Ubuntu WSL2, clone và lưu kho trong Linux filesystem. Tránh `/mnt/c` khi cần lock, fsync và hard link. |
| Không có dataset | Tạo dataset-index sau normalize hoặc nhập manifest frozen với SHA. Demo tổng hợp cần cờ `--fixture`. |
| Manifest thiếu raw | Kiểm DB/raw và hash; remap root bằng dataset-import. Nếu chỉ còn một phần, index lại phạm vi còn đủ lineage bằng ID mới. |
| Sai instrument/ngày/checksum | Dùng metadata cùng nguồn và archive đúng UTC day với checksum tương ứng. |
| Chart thiếu dữ liệu | Kiểm dataset/scope, venue, instrument, khung, cursor. Archive tape không có L2. Quote stale bị loại khỏi case. |
| Case chưa có outcome | Hậu nghiệm ẩn mặc định. Bật hiển thị và tiến cursor. Censor biên run là thống kê hồi cứu. |
| Quota đầy | Chạy doctor, giảm scope, tuân thủ retention. Không phá advisory lock. |
| Cổng bị dùng | Chọn `--port` khác hoặc Ctrl+C ở terminal cũ. |
| Tardis bị chặn | Chờ host phê duyệt, dùng fixture hoặc tệp có phép. |
