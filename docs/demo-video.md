# Kịch bản quay 7–10 phút

Ghi cửa sổ VMware từ host. Mọi thành phần ứng dụng demo mẫu nguy hiểm phải chạy trong VM. Không thực thi mẫu để tạo hiệu ứng. Chuẩn bị snapshot/cô lập trước, che đường dẫn/strings nếu có dữ liệu riêng nhạy cảm. Không đưa PE vào gói phát hành hoặc video-download asset.

Hiện người dùng chưa cung cấp PE/dataset/model hoặc VM sẵn sàng: đây là **kịch bản chuẩn bị**, chưa có video suy luận/thực nghiệm đạt. Bắt đầu từ [lộ trình VMware/nghiên cứu](bat-dau-nghien-cuu.md), giữ nhánh quay trạng thái trống cho tới khi có artifact và mẫu được phép. Trước quay suy luận, lưu model ID/schema hash/threshold, SHA-256 mẫu và report; không đổi model giữa lần đối chiếu API/UI và lần ghi hình.

| Thời lượng | Nội dung | Bằng chứng/hành vi thật |
|---|---|---|
| 0:00–0:50 | Giới thiệu đề tài và năm nhóm | Sơ đồ phương pháp, phân tích tĩnh, phân biệt host/VM |
| 0:50–1:50 | Tổng quan trạng thái trống | Counter/history/registry thực tế; không có model thì đúng “chưa có” |
| 1:50–2:40 | Kiến thức/schema | PE structure, entropy, source commit, chiều/hash nếu extractor đã cài |
| 2:40–3:30 | Pipeline nghiên cứu | CLI --help, manifests/split thực đã tạo nếu có; không báo huấn luyện hoàn tất khi chưa chạy |
| 3:30–5:20 | Nhánh demo có dữ liệu/model riêng | Chọn PE riêng trong VM hoặc vector JSON provenance; model hợp lệ; job states thật |
| 5:20–6:40 | Prediction và local SHAP | Score/threshold, raw log-odds, base+sum, các thanh có hướng và tỷ trọng độ lớn nhóm |
| 6:40–7:40 | Kết quả đánh giá/thực nghiệm | Chỉ runs pipeline thật; tách Dike holdout/EMBER; ablation retrained, giảm chiều/latency nếu đã đo |
| 7:40–8:40 | History/report | Tìm/filter/phân trang, mở JSON/CSV/HTML, giữ provenance VM/host chính xác |
| 8:40–9:30 | Giới hạn và tái lập | Nhãn/packing/distribution shift, score chưa calibration, locks/schema và tiêu chí chưa đạt nếu có |

**Nếu chưa có model/dữ liệu**: phần 3:30–6:40 thay bằng minh họa **thao tác UI không suy luận**: nút vô hiệu hóa có giải thích, hợp đồng vector JSON Schema, --help và cách cung cấp dữ liệu riêng, lịch sử/chart trống. Nói rõ “chưa thực hiện đánh giá chất lượng mô hình”. Có thể dành thêm thời gian đọc các tab kiến thức để video đạt 7 phút. Không tạo vector/model/metric giả cho video.

**Nếu có model thật nhưng SHAP thất bại**: giữ prediction, quay thông báo explanation chưa có, kiểm tra môi trường sau. Không dựng biểu đồ thay thế. Nếu latency chưa đo, nói chưa đo; không dùng timer tăng phần trăm. Nếu chỉ có một phần EMBER, gọi đúng tập con và seed/counts từ meta.
