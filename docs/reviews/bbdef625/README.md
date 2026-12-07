# Lưu hồ sơ kỹ thuật của ứng viên bbdef625

Bản sao báo cáo kỹ thuật và sổ phát hiện làm đầu vào cho V2. Báo cáo kỹ thuật được soạn bởi tác nhân từng triển khai ứng viên và không cấp phê duyệt G7. Bản sao bỏ hai giá giao dịch minh họa và định danh Cloud. Raw, quote, cursor, DB và Parquet được giữ trong kho tạm được phép. Bản gốc và log tại `/workspace/scratch/xaut-g7-review/` nếu vẫn thuộc phiên có quyền.

Để tái hiện sáu hành vi trước khi sửa, chạy trong worktree riêng ở `bbdef625f87be34ad9ffe2c6640b37cf81e93e81`. Đặt `XAUT_REVIEW_SCRIPT` là đường dẫn tuyệt đối đến `reproduce_baseline.py` thuộc nhánh V2.

```sh
UV_OFFLINE=1 uv sync --locked --python 3.12
UV_OFFLINE=1 PYTHONPATH="$PWD" uv run --locked python "$XAUT_REVIEW_SCRIPT"
UV_OFFLINE=1 uv run --locked python -m unittest discover -s tests -v
```

Sáu phép thử tái hiện baseline có kết quả `ok` khi hành vi bị thách thức xuất hiện. Các kiểm thử V2 ở `tests/test_remediation_v2.py` kiểm yêu cầu sửa theo hướng ngược lại hoặc ghi nhận giới hạn nguồn. Chỉ dùng fixture khi chạy thử crash và quota. Quy trình kiểm ứng viên mới nằm trong [báo cáo V2](../../REMEDIATION_REPORT.md).
