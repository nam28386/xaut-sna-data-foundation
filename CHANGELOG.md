# Thay đổi

## Release candidate · Productization V1

- Profile kho cấp quyền, index phiên bản, remap manifest gốc theo SHA, chọn instrument/venue/ngày, output chung quota.
- Bootstrap Binance tối đa 30 ngày có kế hoạch và cờ thực thi. Nhập archive Binance M1/aggregate/execution và Bybit từ tệp cục bộ. Capture dùng Foundation có giới hạn.
- Adapter Tardis incremental L2 kiểm schema, clock, snapshot/delta, checksum và trạng thái replay. Mạng nguồn vẫn có cổng quyền riêng.
- Diagnostics mật độ quy tắc và case, tách kết thúc run khỏi transition thị trường. Terminal chọn dataset, venue, instrument, thời gian, lớp phủ và tốc độ.
- Launcher Linux/WSL2, template CI thủ công, nghiệm thu checkout sạch và hướng dẫn review.

## Observatory V1 và Foundation V2

Hai ứng viên đã đóng băng được ghi trong [hồ sơ Observatory](docs/OBSERVATORY_ACCEPTANCE.md) và [bàn giao](HANDOFF.md). Kết quả trước đây giữ nguyên theo từng commit.
