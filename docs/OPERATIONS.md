# Vận hành cục bộ có giới hạn

Chạy `observatory doctor --profile ./profile.local.json` trước capture và bootstrap. Các writer dùng cùng root, cùng quota và filesystem Linux. Tham số `--measured-mib-per-hour N --projected-hours 24` ngoại suy từ tốc độ đã đo của đúng tập nguồn. Giữ dự phòng staging, SQLite journal, báo cáo và phiên trước. Hạn mức này tính dung lượng logic, không thay thế quota của filesystem.

Capture 60–120 giây, tối đa 10.000 frame, cần quyền và cờ thực thi. Bootstrap lập kế hoạch tối đa 30 ngày, mặc định thực thi dừng sau một ngày khi đã cho phép. Collector Foundation V2 giữ stop reason và boundary nếu còn ghi được. Khi artifact thiếu, tạo dataset mới từ các phạm vi đủ lineage. Không sửa bản frozen. Một build chưa hoàn tất không có manifest để terminal mount.

Terminal chỉ bind loopback theo mặc định. Bind ngoài loopback cần phép riêng và cờ rõ ràng. Dừng bằng Ctrl+C. Không chạy lịch tự động.

## Runbook G8 trong tương lai

1. Xin quyền 24 giờ cho đúng nguồn, retention, chi phí, runtime và outbound route. Ghi SHA/config và dự trù dung lượng thực từ một giờ mẫu.
2. Chạy smoke theo venue. Ghi RTT, heartbeat, lost frames, reconnect, snapshot, trùng lặp, sequence, stale gap, backpressure, peak storage, stop reason. Xác định mất dữ liệu và các khoảng quote thiếu.
3. Nếu được cấp quyền, chạy collector 24 giờ với giới hạn dưới quota, cảnh báo và quyền dừng. Báo coverage theo từng đoạn và nguồn, không tự chuyển sang host bị từ chối.
4. Kiểm raw checksum, schema, gap và replay theo clock thật. Người đánh giá G8 dùng bằng chứng thực và hồ sơ có quyền.

G8 giữ NOT_RUN trong sprint này.
