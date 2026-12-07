# XAUT SNA Data Foundation và Observatory

Data Foundation thu, lưu và replay dữ liệu XAUT công khai theo hợp đồng đóng băng. Observatory V1 bổ sung đo lường, quan sát thử nghiệm 18 họ, Case Library và terminal offline trên nhánh riêng. Người đánh giá độc lập quyết định phát hành.

```sh
uv sync --locked --python 3.12
uv run --locked python -m observatory demo --fixture
uv run --locked python -m observatory serve /path/to/manifest.json
uv run --locked python -m unittest discover -s tests -v
```

[Phạm vi và kiến trúc Observatory](docs/OBSERVATORY_SCOPE_V1.md) · [Cách chạy và tra cứu](docs/OBSERVATORY_USER_GUIDE.md) · [Trạng thái nghiệm thu](docs/OBSERVATORY_ACCEPTANCE.md)

[Data Foundation](DATA_CONTRACT.md) · [Cổng Foundation G0–G8](EVAL_CONTRACT.md) · [Bàn giao](HANDOFF.md)
