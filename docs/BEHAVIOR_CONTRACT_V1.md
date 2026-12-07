# Hợp đồng quan sát hành vi V1

Mỗi họ giữ tên, ID và capability từ [hợp đồng đầu vào gốc](../configs/families.json). Đặc tả riêng trong [registry Observatory](../configs/observatory-v1.json) định nhóm đo bắt buộc và tùy chọn, mask, điều kiện đầu, continuation, invalidation, warm-up, thang thời gian, các giả thuyết cạnh tranh và giới hạn. Bộ đánh giá kiểm cả capability gốc và số đo có ở neo thực tế. Trường `eligible` phân biệt `NO_CANDIDATE_DETECTED` với đường abstain. Tất cả ứng viên ghi `EMPIRICALLY_UNVALIDATED`. Nhiều họ có thể thỏa tại cùng neo.

| Họ | Quan sát thử nghiệm và ranh giới |
|---|---|
| F01 | Dịch chuyển giá cùng chênh lệch đồng quan sát; tác nhân thông tin chưa xác minh. |
| F02 | Depth deficit hoặc episode phục hồi đã quan sát; giữ các giả thuyết liquidity/flow. |
| F03 | Flow có dấu và persistence trong tape; aggregate không suy parent order. |
| F04 | Flow có dấu, hiệu suất đáp ứng thấp và refill hiển thị; có giải thích cạnh tranh. |
| F05 | Range mở rộng và acceleration từ nến đóng; ngưỡng mang tính thử nghiệm. |
| F06 | Tape quanh tham chiếu đã biết hoặc dịch chuyển ra khỏi vùng. |
| F07 | Flow đổi dấu và độ sâu dịch chuyển. Tồn kho tác nhân là giả thuyết. |
| F08 | Giao diện tình huống khuếch đại. Abstain khi thiếu quote đủ chất lượng và trade cùng strike/thời điểm. |
| F09 | Giao diện tình huống giảm chấn. Giữ điều kiện L2 và yêu cầu dữ liệu quyền chọn của hợp đồng. |
| F10 | Đảo flow hoặc pause trong cửa sổ tape quan sát; giữ giả thuyết phục hồi. |
| F11 | Divergence ở clock nhận; chưa xác định thứ tự sàn và sự kiện ngoại sinh. |
| F12 | Ứng viên tái khởi từ chuỗi online nến đóng. |
| F13 | Co range hoặc bung range từ trạng thái nến đã quan sát. |
| F14 | Pullback hiện tại so nhịp đã biết. |
| F15 | Đổi hướng cục bộ tạo ứng viên pivot. |
| F16 | Dịch chuyển VWAP trong phiên tapes tương thích. |
| F17 | Bất đồng hướng giữa các khung đủ warm-up. |
| F18 | Quan sát độ kéo dài và giảm tốc, có tape và BBO theo yêu cầu gốc. |

Episode bắt đầu khi premise đạt. Các bước observable gồm propagation, pullback, compression, maturity, exhaustion-like và re-initiation. Hai lần mất premise đủ điều kiện gây invalidation. Cửa sổ đầy gây completion; thiếu đầu vào, gián đoạn hoặc kết thúc run gây censor. Nhánh con chỉ nhận parent đã khởi ở khung lớn hơn và đang hoạt động. Mỗi transition có timestamp quan sát. Hồ sơ case ban đầu chỉ giữ định danh outcome; các mốc kết thúc nằm ở transition/outcome khi được quan sát.

Trong V1 số lượng case là sản phẩm bộ điều kiện thử nghiệm. Không dùng số case để chứng minh chất lượng phân loại, alpha, hoặc tác nhân thị trường.
