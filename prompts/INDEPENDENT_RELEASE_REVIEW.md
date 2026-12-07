# Review độc lập ứng viên phát hành

Bạn là reviewer khác tác nhân triển khai. Xác minh SHA tip private branch `xaut/sna-observatory-release-candidate`, SHA mã đã chạy trong manifest productization và diff của commit đính kèm bằng chứng. Đối chiếu nhánh V1 `46af2a31b6eac9da651316e3239659b93891f4f3` và Foundation V2 `17450ba7a0621f99a9411a21eb4f469b997cfddb`.

1. Clone sạch Linux với lock. Chạy contract checks và toàn bộ suite. Tạo fixture ở thư mục mới, serve localhost, kiểm 12 workspace, chuyển dataset, bộ lọc UTC, diagnostics và export.
2. Nếu kho thật tiếp tục được phép, kiểm root remap, hash gốc, lineage DB/raw/Parquet, import ngày muốn kiểm và build dataset đã index. Thử thiếu raw, sai instrument, archive checksum sai, symlink, đường thoát root và đơn vị tape không tương thích. Không tải dữ liệu khi chưa có phép.
3. Chạy append-future với measurement/state, case, parent, episode và NOW API. Censor biên run chỉ nằm trong phần hồi cứu. Outcomes cần yêu cầu riêng và cursor hợp lệ.
4. Kiểm quota/lock/sequencing khi lỗi ghi, và fail rõ trên nền tảng native Windows. Nếu có Windows, kiểm launcher WSL2 trong Linux filesystem.
5. Kiểm F08/F09 abstain khi thiếu quote age hoặc tape cùng strike. Tardis fixture không chứng minh coverage thật. Đọc activation, overlap và censor của F06/F11/F04/F16, không xem neo hoặc case là mẫu độc lập.
6. Báo số test, phản ví dụ, chênh lệch và scope đã kiểm. G7/O6 chưa đánh giá thì giữ NOT_RUN. O5/G8 cần bằng chứng riêng. Không tự phê duyệt, merge hoặc công bố release.

[Manifest](../evidence/productization-v1.json) · [Hợp đồng đo](../docs/MEASUREMENT_CONTRACT_V1.md) · [Hợp đồng quan sát](../docs/BEHAVIOR_CONTRACT_V1.md)
