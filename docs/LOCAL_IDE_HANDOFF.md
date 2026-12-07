# Bàn giao XAUT SNA Observatory cho IDE cục bộ

Repository riêng tư [nam28386/xaut-sna-data-foundation](https://github.com/nam28386/xaut-sna-data-foundation). Nhánh bàn giao là `xaut/sna-observatory-release-candidate`, bắt đầu đợt chốt này từ `584d1b33d525129c0340bae7ee58434642c28cb6`. Evidence productization chạy trên mã `85547624a99b3052eb4fc748a9bd06a2f207226e`. SHA giao cuối được ghi ở draft [PR #2](https://github.com/nam28386/xaut-sna-data-foundation/pull/2) và ref Git đã xác minh.

## Mục đích và kiến trúc

Observatory tái dựng và quan sát hoạt động thị trường XAUT từ dữ liệu đã lưu. `foundation/` đảm nhiệm discovery, acquisition hữu hạn, raw SQLite catalog, chuẩn hóa Parquet và replay L2. `observatory/` chọn dataset qua profile, dùng DuckDB để hỏi dữ liệu, dựng phép đo và trạng thái, ghi case ứng viên và phục vụ 12 workspace tại localhost. Case NOW dùng thời điểm sẵn có tại cursor. Kết quả hậu nghiệm và censoring được trình bày riêng. [Kiến trúc](OBSERVATORY_SCOPE_V1.md)

## Cài và chạy

Dùng Git, uv và Python 3.12. Linux x86_64 đã kiểm bằng uv 0.13.9 và Python 3.12.14. Trên Windows, cài Ubuntu WSL2, để checkout và kho dữ liệu trên filesystem Linux, rồi dùng cùng các lệnh. Launcher PowerShell đã có sẵn. WSL2 và tích hợp riêng của từng IDE chưa được chạy. Storage trên Windows native trả lỗi unsupported. [Cài uv và WSL2](INSTALLATION.md)

```bash
git clone --branch xaut/sna-observatory-release-candidate \
  https://github.com/nam28386/xaut-sna-data-foundation.git
cd xaut-sna-data-foundation
bash setup.sh
uv run --locked python -m unittest discover -s tests -v
bash start.sh fixture
```

Mở `http://127.0.0.1:8765/`. Dừng bằng Ctrl+C. VS Code có sáu task theo workflow uv. Mở thư mục checkout từ phiên Linux hoặc qua kết nối WSL của VS Code khi dùng Windows. Với Codex, Gemini hoặc Antigravity, mở cùng checkout trong runtime Linux và dùng prompt bàn giao dưới đây. Extension Python của VS Code chỉ là đề xuất.

## Dữ liệu thật

Sao chép [profile mẫu](../configs/observatory-profile.example.json) sang `profile.local.json`, chọn root ngoài Git, output tương đối, quota và thời hạn được cấp. Chạy `doctor` rồi `inventory` với `--profile ./profile.local.json`. Tạo dataset mới bằng `dataset-index` từ nguồn đã chuẩn hóa hoặc dùng `dataset-import` với manifest gốc và SHA đã biết. Chọn đúng archive tape và scope, rồi chạy `build` hoặc `replay` với `--dataset`. Phục vụ kết quả bằng `bash start.sh manifest "$MANIFEST"` với đường dẫn mà build in ra. Nếu chưa có dữ liệu, chỉ chạy fixture cho đến khi có quyền bootstrap/capture mới. [Lệnh dữ liệu thật](DATA_BOOTSTRAP.md) · [Kiểm kê và phục hồi](DATA_RECOVERY_INVENTORY.md)

## Đọc để tiếp tục mà không cần lịch sử chat

1. [AGENTS.md](../AGENTS.md), [GOAL.md](../GOAL.md), [HANDOFF.md](../HANDOFF.md) và [EVIDENCE.md](../EVIDENCE.md).
2. [DATA_CONTRACT.md](../DATA_CONTRACT.md), [EVAL_CONTRACT.md](../EVAL_CONTRACT.md), [hợp đồng đo](MEASUREMENT_CONTRACT_V1.md), [hợp đồng hành vi](BEHAVIOR_CONTRACT_V1.md) và [đặc tả họ](../configs/families.json).
3. [Index trạng thái](../configs/project-state.json), [manifest productization](../evidence/productization-v1.json) và [hướng dẫn vận hành](OPERATIONS.md).
4. Dán [RESUME_LOCAL_IDE.md](../prompts/RESUME_LOCAL_IDE.md) cho agent. Xác minh commit, quyền dữ liệu và test trước khi yêu cầu thay đổi.

Baseline đạt 85/85 test, 12 nhóm đo, 18 đặc tả, 47.898 dòng đo thật, 10.720 trạng thái, 183.096 đánh giá và 4.455 case ứng viên. Tardis historical L2 chờ quyền host Wasabi, F08/F09 còn thiếu bằng chứng option, Bybit còn bất định cross-sequence và Derive còn thiếu parser tape live native. G7/G8 và O5/O6 giữ `NOT_RUN`. [Phạm vi nghiệm thu](PRODUCTIZATION_REPORT.md)

Sau khi nhận mục tiêu phát triển, tạo nhánh mới từ tag bàn giao đã fetch:

```bash
git fetch origin tag v1.0.0-rc1
git switch -c xaut/local-development 'v1.0.0-rc1^{commit}'
```

Đối chiếu SHA mà tag trỏ tới với PR trước khi làm việc. Nếu GitHub chưa có tag, dùng SHA bàn giao đã được xác minh trong PR. Giữ các revision Foundation V2 `17450ba7a0621f99a9411a21eb4f469b997cfddb` và Observatory V1 `46af2a31b6eac9da651316e3239659b93891f4f3` để tái kiểm.
