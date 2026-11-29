# Threat model ngắn

Đối tượng đầu vào không tin cậy: file bytes, filename, raw PE structures/strings, JSON vector và provenance browser. Model/schema do quản trị viên local cung cấp ở thư mục tin cậy; đây không phải dịch vụ multi-tenant hoặc nơi nhận model từ Internet.

| Ranh giới | Biện pháp hiện thực | Giới hạn |
|---|---|---|
| Browser → API | Loopback, origin allowlist, request streaming limit, JSON finite/count/schema, queue cap | Không có tài khoản; tiến trình local cùng người dùng vẫn có thể gọi API |
| Bytes → parser | Kiểm tra MZ/offset/PE/headers/sections, pefile trong process spawn | Parser có thể có lỗ hổng; timeout không bảo đảm ngăn mọi khai thác/OOM |
| Worker | Timeout terminate/join/kill, event-based progress, không thực thi sample | Không gọi là sandbox đủ mạnh thay VM; chưa áp OS memory JobObject limit |
| Upload lưu tạm | Random neutral `.upload` ngoài static/repo, close/finally/startup cleanup, multipart spools được đóng cả timeout | Khi process/máy bị ngắt, startup dọn lại cùng data-dir; người vận hành quản lý temp filesystem |
| Model | Chỉ local native .txt/.cbm, manifest/class count/schema/hash/mask/native checksum và library version | Thư mục tin cậy phải do người vận hành kiểm soát; không ký số artifact |
| SQLite/report | SQL tham số/transaction/connection riêng, HTML escaping/React text, CSV formula prefix, không lưu binary | Metadata/provenance/report vẫn có thể nhạy cảm, cần quyền filesystem phù hợp |
| Mạng | 127.0.0.1, không downloader mẫu/model, không CDN/telemetry/AI API | Cài dependencies cần mạng trước khi cô lập; không bảo đảm cấu hình VMware tự động an toàn |

Không shell-open, LoadLibrary, eval user content, thực thi strings/URLs hoặc replay mẫu. Compile trong schema adapter chỉ dùng AST mã thư viện thrember **tin cậy đã cài**, không nhận input người dùng. Không có endpoint đọc path server, command execution, model upload/URL, raw PE download hoặc training on page-open.

Log ứng dụng chỉ job ID/state/code/type, không raw bytes/base64/nội dung strings. Access log mặc định tắt trong CLI serve. Database jobs dang dở chuyển interrupted sau restart; không tự chạy lại sample. History delete xóa metadata/events/results, không có PE gốc để tải/xóa trong DB.

Máy thật: chỉ PE đã biết lành tính hoặc vectors riêng. Tệp chưa rõ/mã độc: tất cả quá trình trong VM cô lập do người vận hành thiết lập. VM/snapshot không bảo đảm an toàn tuyệt đối.
