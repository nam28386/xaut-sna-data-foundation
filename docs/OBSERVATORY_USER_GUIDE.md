# Dùng Observatory offline

[Cài đặt Linux/WSL2](INSTALLATION.md) và [profile, bootstrap, import, build thật](DATA_BOOTSTRAP.md). Từ checkout, các lệnh chính:

```sh
uv sync --locked --python 3.12
uv run --locked python -m observatory demo --fixture
uv run --locked python -m observatory inventory --profile ./profile.local.json
uv run --locked python -m observatory replay --profile ./profile.local.json --dataset DATASET_ID --from-utc 2026-12-01 --through-utc 2026-12-01
uv run --locked python -m observatory query /path/to/manifest.json --family F13 --limit 5
uv run --locked python -m observatory serve /path/to/manifest-A.json /path/to/manifest-B.json --port 8765
```

`demo --fixture` in đường dẫn manifest fixture. Build và replay thật yêu cầu quyền lưu trữ trong profile và dataset ID. Có thể giới hạn `--venue`, `--instrument`, `--scope` hoặc mốc UTC ns. Khi tìm một trường date trong UI, các ô thời gian được hiểu theo UTC. Ô neo UTC ns giữ chữ số nguyên thay vì chuyển qua float.

Terminal mặc định localhost. Chọn Dataset, Venue, Instrument hoặc phạm vi, sau đó chọn M1/M5/M15/H1. Con trỏ và tốc độ replay điều khiển mốc có thể quan sát; lớp phủ giúp thêm flow, spread, OFI hoặc wave từ cùng phạm vi. Quote stale hoặc thiếu nguồn hiển thị trạng thái thay vì giả định giá trị. L2 lịch sử không có chỉ vì có tape và nến.

Ở Case Library, chọn bộ lọc và mở case để xem PAST, NOW, provenance, giả thuyết cạnh tranh, similar/contrasting và export. Hậu nghiệm phải mở riêng và chỉ xuất đến con trỏ. Ở workspace 18 họ, chẩn đoán hiển thị neo đủ điều kiện, tỷ lệ kích hoạt, episode, giao nhau, parent, liên kết episode trước, chất lượng và duration. Censor khi run chấm dứt nằm trong thống kê hồi cứu, không xuất hiện là transition thị trường trước mốc. Không ước lượng số quan sát thống kê độc lập từ số ứng viên.

[Khắc phục lỗi](TROUBLESHOOTING.md) · [Vận hành có giới hạn](OPERATIONS.md)
