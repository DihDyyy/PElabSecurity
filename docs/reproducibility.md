# Tái lập và provenance

## Điều gì được cố định

- Source thrember bằng commit đầy đủ; không dùng main/latest để trích xuất sau khi chốt.
- Exact version pins Python theo các lớp web/inference/research/dev/build; npm package-lock có integrity và dependency tree. Python 3.11 x64 là target. Locks Python cố định phiên bản/nguồn, không chứa wheelhouse offline hoặc hash của mọi wheel theo nền tảng.
- Schema hash gồm source code, adapter/schema builder, library versions, thứ tự khối/names/dtype/hash configuration và missing policy; môi trường/đường dẫn không tham gia vector/schema.
- SHA-256 input và checksum dataset, audit, split, native artifact, training manifest. Không dùng SHA-256 làm feature.
- Seed/folds, train/holdout hash lists, từng fold train/validation, TPE sampler/config/trials/durations, threshold_source, class weights, selection masks/order.

## Chuyển máy và khác biệt còn có thể xảy ra

Không copy venv/node_modules. Cài mới từ locks, chạy pip check, inspect-schema, check-model và readiness trong VM. Giữ model/schema đã chốt; chỉ đổi PELAB_DATA_DIR/MODEL_DIR và khai báo môi trường. Nếu source/versions khác khiến schema hash lệch, dừng suy luận và giải quyết dependency mismatch; không sửa hash thủ công cho qua.

Seed và deterministic LightGBM flag tăng khả năng tái lập nhưng không hứa bit-identical mọi huấn luyện trên mọi CPU/OS/thư viện native. Ghi platform/threads/CPU, artifact hashes và thời gian thực. Benchmark có warm-up và scope; không so sánh median/p95 từ điều kiện khác nhau rồi quy cho feature selection.

## Ranh giới dữ liệu

Audit và dữ liệu PE gốc ngoài project. Dike được khử trùng trước split. EMBER2024 độc lập không đi vào fit, threshold tuning, calibration, background selection hoặc ranking. Cả tập Dike (gồm holdout) được dùng để **loại hash overlap**, không để học từ holdout. Kiểm tra hash overlap không chứng minh hết leakage giữa biến thể/nguồn phân phối.

Feature selection fit trên train của từng fold, sau đó fit mask cuối trên 80% training. Các mức giảm/tiêu chí đánh giá được cấu hình trước; model và threshold chốt trước holdout/EMBER. Kết quả OOF sau tuning được gọi đúng validation có thiên lệch lựa chọn. Nếu lặp lại lựa chọn vì xem kết quả holdout, cần một tập test mới độc lập và công bố thay đổi giao thức.

## Các artifact

| Artifact | Nguồn và ý nghĩa |
|---|---|
| audit.json | Danh sách file/labels/bước lọc và số lượng thực |
| dataset.npz + .meta.json | Vector hữu hạn, nhãn, hash/type, checksum và role/provenance |
| split.json | Holdout/train/folds theo SHA-256 và hash nội dung |
| study.sqlite3 / trials.json | Optuna TPESampler, scores/times/params thực tế |
| model directory | Native model, schema, training_data, manifest; không pickle |
| experiments/RUN/result.json | producer, run ID, dataset, model, schema/time, metrics/SHAP/ablation/reduction/latency đã đo |
| predictions.npz / oof.npz | Scores thật, chỉ tạo sau chạy nghiên cứu; không phát hành mặc định |
| SQLite analysis | Job events, kết quả thực, timings/provenance; không binary |
| report JSON/CSV/HTML | Kết quả analysis đã có, HTML escape/CSV formula guard |
| package-manifest.json / .audit.json | Danh sách/hash file và kiểm toán gói phát hành |

Giao diện chỉ đọc runs có `producer=pe-insight-lab/research-v1` và run_id khớp thư mục. Đây là kiểm tra nguồn pipeline ở phạm vi local, không phải chữ ký chống người có quyền ghi sửa file. Đừng chỉnh result.json để thay kết luận nghiên cứu.

## Kiểm chứng hiện tại và phần người vận hành làm tiếp

Lượt tiếp tục bổ sung [hướng dẫn Python/acceptance/wheelhouse](windows-python.md). Wheelhouse được chuẩn bị riêng trên đúng Windows x64/Python 3.11, có danh sách file/gói/checksum và nguồn thrember; installer offline xác minh trước khi cài. Chưa có lần chuẩn bị/cài wheelhouse thật trong môi trường AI này. `docs/acceptance-status.json` là snapshot trước đóng gói; kết quả audit/relocation của **đúng ZIP cuối cùng** nằm trong `release/delivery-status.json` và các `.audit.json` đi kèm, ghép bằng SHA-256.

[validation.md](validation.md) ghi kiểm tra thực tế. Môi trường của phiên hiện tại chặn network từ shell, chỉ có Python 3.14; đã phục hồi thư viện web từ cache để chạy smoke/test. Do đó chưa khẳng định cài sạch toàn bộ target Python 3.11. Sau khi có mạng/đúng Python, chạy setup dev, pip check, test suite (gồm hai ML tests nhỏ chỉ trong RAM), inspect-schema rồi build/export lại. Không cần PE để làm các bước này.

PE thật, vector nghiên cứu, model đã huấn luyện, chất lượng nội bộ/độc lập và thực thi trong VMware chưa có bằng chứng trong phiên bàn giao. Không ghi chúng là hoàn thành. Toàn bộ script cho các bước đó đã được hiện thực và có --help.
