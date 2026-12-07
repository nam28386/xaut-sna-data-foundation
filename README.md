# XAUT SNA Observatory

Terminal quan sát offline cho 12 nhóm đo và 18 họ thử nghiệm trên Data Foundation V2. Repository private chứa mã, khóa dependency, fixture và bằng chứng rút gọn. Raw và Parquet thị trường ở kho được cấp quyền.

```sh
bash setup.sh
bash start.sh fixture
```

Mở `http://127.0.0.1:8765/`; Ctrl+C để dừng. [Cài Linux và Windows qua WSL2](docs/INSTALLATION.md)

[Bàn giao IDE cục bộ](docs/LOCAL_IDE_HANDOFF.md) · [Prompt tiếp nối cho agent](prompts/RESUME_LOCAL_IDE.md) · [Kiểm kê dữ liệu](docs/DATA_RECOVERY_INVENTORY.md)

Luồng thật gồm profile root/quota, discovery hoặc nhập archive, normalize/reconstruct Foundation, đăng ký dataset, build/replay và serve/query. [Lệnh dữ liệu thật](docs/DATA_BOOTSTRAP.md)

[Kiến trúc](docs/OBSERVATORY_SCOPE_V1.md) · [Hợp đồng đo](docs/MEASUREMENT_CONTRACT_V1.md) · [Đặc tả họ](docs/BEHAVIOR_CONTRACT_V1.md) · [Schema case](docs/CASE_SCHEMA_V1.md) · [Terminal](docs/OBSERVATORY_USER_GUIDE.md)

[Vận hành](docs/OPERATIONS.md) · [Xử lý sự cố](docs/TROUBLESHOOTING.md) · [Checklist](docs/RELEASE_CHECKLIST.md) · [Thay đổi](CHANGELOG.md) · [Review độc lập](prompts/INDEPENDENT_RELEASE_REVIEW.md)

Foundation G7/G8 và Observatory O5/O6 giữ NOT_RUN.
