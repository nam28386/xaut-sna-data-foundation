# Chạy Observatory trên máy cục bộ

Từ checkout nhánh `xaut/sna-observatory-v1`, dùng Python 3.12 và lock hiện hữu:

```sh
uv sync --locked --python 3.12
uv run --locked python -m observatory inventory
uv run --locked python -m observatory demo
```

`demo` thực hiện đo lường, replay, case và in đường dẫn manifest. Chạy với `--fixture` để sinh riêng dữ liệu tổng hợp nếu kho thật không còn, ví dụ `uv run --locked python -m observatory demo --fixture`. Chế độ thật dừng với lỗi truy cập khi thiếu artifact. Hãy giữ raw và Parquet ngoài Git. Mọi lần sinh thật dùng chung root/lock và hạn mức 1 GiB theo V2.

```sh
uv run --locked python -m observatory replay --scope archive-perpetual
uv run --locked python -m observatory query /path/to/manifest.json --scope archive-perpetual --family F13 --limit 5
uv run --locked python -m observatory serve /path/to/manifest.json --port 8765
uv run --locked python -m unittest discover -s tests -v
```

Mở `http://127.0.0.1:8765/` trong cùng runtime. Chọn phạm vi, khung, kéo thanh replay hoặc bấm Phát lại. Archive theo UTC event mô phỏng; live L2 giữ clock collector. Màn Sổ lệnh và liên sàn cần phạm vi live tương ứng. Các contract options/futures nằm trong các scope context. Chọn một hồ sơ trong Case Library để xem PAST, NOW, lineage, tình huống tương tự, phản đề và export. Hậu nghiệm mặc định ẩn.

Replay hỗ trợ `--start-ns` và `--end-ns` UTC. Các input sớm hơn được dùng warm-up, nhưng phép phát điểm/case chỉ nằm trong cửa sổ chọn. Dùng `/api/health` để xác nhận run. Cloud hiện có cổng SSH; terminal phục vụ loopback, URL HTTP Cloud chưa được công bố.
