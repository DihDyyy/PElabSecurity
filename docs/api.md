# API và trạng thái

Base `/api`. React là UI chính; OpenAPI JSON tại `/api/openapi.json`. Không dùng remote Swagger assets.

| Method/path | Kết quả |
|---|---|
| GET /health | Tiến trình đang sống, không khẳng định model sẵn sàng |
| GET /readiness | service_ready, extractor/schema/model reasons, inference_ready, counters, frontend built |
| GET /schema | Schema đầy đủ; 503 khi chưa có |
| GET /models | Native artifacts ready/invalid và lý do kiểm tra |
| POST /analyses | PE upload octet-stream hoặc multipart `file`; query model_id tùy chọn, known_benign bắt buộc true ở host |
| POST /analyses/features | JSON đúng configs/feature-input.schema.json; model_id và provenance |
| GET /analyses | page>=1, page_size<=100, q/model_id/status/label/since/until |
| GET /analyses/{id} | Chi tiết, events, prediction/explanation/status/timings/provenance |
| GET /analyses/{id}/explanation | Trạng thái thật hoặc TreeSHAP kết quả |
| DELETE /analyses/{id} | 204 sau xóa metadata/events/results; 409 nếu job đang chạy |
| GET /analyses/{id}/report?format=json\|csv\|html | File báo cáo actual; không binary/vector lưu tùy chọn |
| GET /experiments | Chỉ run do producer pipeline ghi đúng ID/thư mục |
| GET /experiments/{run_id} | Kết quả thực nghiệm local có provenance |

POST trả **202 Accepted** khi nhận vào hàng đợi, có `id`, `job_id`, `status=queued`. Đây không phải tuyên bố PE hợp lệ/dự đoán thành công. React polling khoảng 900ms; GET detail trả states/events và error. Chuỗi trạng thái: queued→validating→extracting (PE)→predicting (nếu có model)→explaining→completed; lỗi terminal failed hoặc interrupted. Metadata-only kết thúc không có prediction/nhãn. JSON vector không đi qua extraction PE.

Một stage có thể kết thúc rất nhanh; events được lưu thật trong SQLite. Không có phần trăm tiến độ giả. Prediction được lưu trước explaining; SHAP lỗi/timeout sau prediction giữ score/label, explanation.status=failed và không có chart giả. Sau restart jobs chưa terminal thành interrupted, không tự chạy lại file.

Lỗi trước khi nhận job có HTTP status phù hợp: 422 input/PE request không hợp lệ, 413 quá lớn, 409 schema/artifact conflict, 429 queue full, 503 dependency/model/schema chưa sẵn sàng, 408 timeout đọc request. Lỗi trong job asynchronous nằm trong detail.error với code ổn định; GET detail HTTP 200 có nghĩa đọc được record, không biến job failed thành thành công.

Lỗi dạng `{"error":{"code":"MODEL_NOT_READY","message":"... tiếng Việt ..."}}`. Không echo JSON/vector/filename/strings/raw bytes vào lỗi/log. Các mã gồm INVALID_PE, FILE_TOO_LARGE, SCHEMA_MISMATCH, EXTRACTION_FAILED, ANALYSIS_TIMEOUT, EXPLANATION_FAILED, MODEL_NOT_READY và các mã cấu hình/job được định nghĩa trong code.

Giới hạn request được đếm cả khi streaming, không chỉ Content-Length. Multipart được giới hạn số file/field, đóng spools ở finally ngay cả body guard/timeout. File tiếp nhận có random name .upload ngoài static/repo; worker xử lý tĩnh rồi coordinator dọn. Không route đọc arbitrary server path, URL model/download, command hoặc raw PE.
