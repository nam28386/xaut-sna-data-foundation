# Phạm vi XAUT SNA Observatory V1

Nhánh `xaut/sna-observatory-v1` phát triển chức năng quan sát offline trên Data Foundation V2 `17450ba7a0621f99a9411a21eb4f469b997cfddb`. Hợp đồng Foundation và 18 ID nguồn giữ nguyên. Phần hạ nguồn gồm Measurement Engine, Market State, quan sát ứng viên đa nhãn, replay, Case Library và terminal cục bộ.

Ứng viên là kết quả quy tắc thử nghiệm có thể tái tạo. Chưa kiểm định cơ chế và chưa phát hành. Bản V1 không thực hiện giao dịch, tạo khuyến nghị, tối ưu PnL, triển khai dịch vụ hoặc thu thập persistent. Không thay đổi quyền mạng, hạn mức lưu trữ hoặc các cổng G0–G8. Chỉ dùng archive/sổ lệnh đã lưu trong phiên được phép. Tardis, thanh lý và nguồn sự kiện ngoài giữ trạng thái của V2.

## Ba giai đoạn

1. **A · Đo lường và trạng thái.** Registry định nghĩa 12 nhóm. Dùng `replay_books`, `BookAsOf`, `unique_trade_rows`, quy tắc nguồn và metadata V2 qua adapter.
2. **B · Replay và case.** Pipeline tuần tự theo clock đã khai báo, đánh giá 18 đặc tả, tách PAST/NOW/outcome, ghi Parquet và tra cứu DuckDB.
3. **C · Terminal.** API cục bộ chỉ đọc bảng đã xác minh, đồng hồ con trỏ, chart, hồ sơ và export. Không cần mạng nguồn khi mở dataset đã sinh.

## Kiến trúc và cây thư mục

```text
foundation/                        Data Foundation V2 đóng băng
configs/families.json              Hợp đồng đầu vào của 18 họ
configs/observatory-v1.json        Registry và tham số thử nghiệm V1
observatory/
  contracts.py                    Cấu hình và schema Arrow
  data.py                         Nhập archive, replay raw, fixture
  measure.py                      12 nhóm đo và trạng thái
  behavior.py                     Eligibility, ứng viên, episode, outcome
  store.py                        Publication Parquet, case query DuckDB
  terminal.py                     API HTTP cục bộ
  static/                         HTML, CSS, Canvas, JavaScript
  __main__.py                     CLI inventory / demo / replay / query / serve
tests/test_observatory.py          Test hợp đồng và end-to-end
docs/                              Hợp đồng hạ nguồn, hướng dẫn, nghiệm thu
evidence/observatory-v1.json       Tóm tắt run, không mang market payload
```
