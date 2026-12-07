# Prompt tiếp nối XAUT SNA Observatory trong IDE

Bạn đang tiếp nhận XAUT SNA Observatory trong repository riêng tư `nam28386/xaut-sna-data-foundation`. Nhánh chốt là `xaut/sna-observatory-release-candidate`, bắt đầu từ `584d1b33d525129c0340bae7ee58434642c28cb6`. Đối chiếu SHA bàn giao từ tag `v1.0.0-rc1` hoặc draft PR #2. Dùng `AGENTS.md` làm hợp đồng chính của agent. Làm việc với checkout thật và báo cáo bằng tiếng Việt.

1. Chạy `pwd`, `git status --short --untracked-files=all`, `git branch --show-current`, `git rev-parse HEAD` và `git diff --check`. Ghi hệ điều hành, Python, uv và quyền repo thực tế. Giữ nguyên chỉnh sửa của operator.
2. Đọc `AGENTS.md`, `GOAL.md`, `HANDOFF.md`, `EVIDENCE.md`, `DATA_CONTRACT.md`, `EVAL_CONTRACT.md`, `docs/MEASUREMENT_CONTRACT_V1.md`, `docs/BEHAVIOR_CONTRACT_V1.md` và `configs/families.json`. Xem `docs/LOCAL_IDE_HANDOFF.md` để chọn quy trình.
3. Đối chiếu `configs/project-state.json` với manifest, SHA và artifact thực sự có. Tách kết quả của phiên hiện tại khỏi bằng chứng ghi lại từ các phiên trước. Giữ các revision đã đóng băng và các kết quả run cũ.
4. Trên Linux hoặc WSL2, chạy lần lượt:
   ```bash
   uv sync --locked --python 3.12
   uv run --locked python scripts/check_contracts.py
   uv run --locked python -m unittest discover -s tests -v
   uv run --locked python scripts/check_release_tree.py
   bash start.sh fixture
   ```
   Xác minh `http://127.0.0.1:8765/api/health` trả chế độ synthetic. Dừng terminal sau lượt kiểm.
5. Kiểm tra operator có cung cấp profile và dataset thật được phép hay chưa. Khi có, chạy `doctor` và `inventory` với profile rồi đối chiếu lineage, artifact và checksum theo `docs/DATA_RECOVERY_INVENTORY.md`. Nếu thiếu kho, báo `ORIGINAL_LIVE_DATA_NOT_PORTABLE` đối với capture Cloud gốc. Acquisition, lưu giữ, chuyển kho và chia sẻ cần quyền theo phạm vi thao tác.
6. Báo kết quả và lỗi theo từng bước, kèm SHA, phạm vi test và trạng thái dữ liệu. Giữ G7/G8 và O5/O6 ở `NOT_RUN` cho đến khi có bằng chứng phù hợp. Giữ nguyên source, hợp đồng, công thức, ngưỡng và test hiện có.
7. Hoàn thành kiểm tra bàn giao rồi chờ mục tiêu tiếp theo của operator. Chỉ tạo nhánh mới và sửa mã khi đã có mục tiêu phát triển được giao.
