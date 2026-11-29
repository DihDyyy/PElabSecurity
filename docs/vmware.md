# Máy thật và VMware: hai giai đoạn rõ ràng

Để làm lần đầu, đi theo [hướng dẫn từng bước](bat-dau-nghien-cuu.md). Phiên kiểm tra host đã thấy Workstation **17.6.4 build 24832109** và `vmrun list` trả **0 VM đang chạy**; chưa biết có VM tắt hay chưa, không nhận đây là đã thử guest/VMware. Người dùng xác nhận chưa cung cấp VM/dữ liệu/model; **VMWARE_NOT_RUN** còn giữ nguyên.

Nếu cần cả nghiên cứu và demo từ runtime đã build, trong VM sạch dùng `setup.cmd dev --skip-frontend` để cài đủ Optuna/research dependencies mà không cần Node. `setup.cmd runtime` chỉ đủ inference/demo. Dùng venv mới của guest; host `.venv311` không đi theo gói.

Việc tải DikeDataset có mẫu cần được người vận hành làm trong VM nhận dữ liệu riêng còn mạng. VM phân tích phải được snapshot/cô lập trước khi nhận mẫu; xem chặng 5–6 của lộ trình. Không dùng shared folder host làm kho mẫu. Nếu chưa có quy trình chuyển dữ liệu phù hợp, giữ VM sạch và dừng trước bước nhận mẫu.

## Máy thật

Máy thật dùng viết code, lấy DESIGN.md, cài thư viện, chạy Vite/FastAPI/SQLite, unit/component tests và build demo. Không cần VMware để làm các việc này. Chỉ dùng PE đã biết lành tính do người vận hành chủ động cung cấp, hoặc dữ liệu đặc trưng riêng có provenance. Không tìm/tải PE và không lấy binary Windows làm mẫu.

Xuất source/runtime sạch bằng scripts. Mặc định không có dữ liệu, uploads, history, model, `.env`, venv hoặc node_modules. Kiểm tra `.audit.json`; file locks và DESIGN.md đi cùng gói.

## VM thiết lập trước khi có mẫu

Nếu VM không có mạng, chuẩn bị wheelhouse **thư viện** Windows x64/CPython 3.11 riêng theo [windows-python.md](windows-python.md), rồi `scripts\setup.cmd runtime --wheelhouse "D:\PELabOffline\wheels-311"`. Không mang wheelhouse vào hai ZIP phát hành và không nhầm DLL thư viện với PE mẫu. Chạy `scripts\preflight.cmd --profile runtime` và `scripts\acceptance.cmd --profile runtime --skip-frontend` trước snapshot. Các script dùng `PELAB_VENV` đã chọn, không sao chép venv host.

Gợi ý ban đầu: Windows 11 x64, 4 vCPU, RAM 8–12 GB, đĩa trống 50 GB trở lên. Điều chỉnh theo máy host, số mẫu, model và dataset feature matrices; nghiên cứu lớn cần RAM/đĩa cao hơn, không phải cam kết benchmark. Giảm PELAB_WORKERS xuống 1 nếu hạn chế tài nguyên. Không bắt buộc GPU.

1. Tạo VM mới bằng nguồn Windows hợp lệ của người vận hành. Cài Python 3.11 x64 trong VM; không dùng lại venv host.
2. Chép runtime sạch vào thư mục có quyền ghi. Khi còn mạng và **chưa có mẫu nguy hiểm**, chạy `scripts\setup.cmd runtime`, cài đủ wheel/source library và `pip check`.
3. Chép model native/schema **đã huấn luyện thật** nếu có, qua lựa chọn chủ động. Không cần huấn luyện lại chỉ vì đổi máy. Giữ nguyên bytes model/schema và kiểm tra checksums, class order, feature count, source versions/mask.
4. Tạo `.env` riêng VM: PELAB_ENVIRONMENT=vm-isolated, PELAB_MODE=demo, data/model paths của VM. Các paths mẫu/dataset ngoài thư mục phát hành. Không tái dùng `.env` host.
5. `scripts\start-demo.cmd`; trong VM chạy `scripts\check-readiness.cmd`. Thiếu model vẫn mở web; dùng `--require-model` khi chuẩn bị suy luận. Kiểm tra frontend built và schema ID/hash.
6. Kiểm tra tất cả trang và phương pháp offline; không cần Node, CDN, remote font hay AI API. Sau đó tắt dịch vụ nếu đang cấu hình snapshot.
7. Tạo snapshot sạch sau khi thiết lập/kiểm tra. Lưu trạng thái chưa có mẫu nguy hiểm làm mốc phục hồi.

## Cô lập trước khi người dùng đưa mẫu riêng vào

Người vận hành cấu hình network isolation phù hợp với chính sách lab: ngắt adapter mạng hoặc mạng riêng cô lập không route ra Internet/host khi xử lý mẫu. Không coi Host-only networking tự động bảo đảm mọi cấu hình an toàn. Không mở port dịch vụ/tunnel/public bind. Tắt shared folders, drag/drop, clipboard sharing và không gắn thư mục host chứa công việc cá nhân cho giai đoạn xử lý mẫu. Thực hiện chuyển gói sạch trước; chuyển dữ liệu nguy hiểm bằng quy trình lab do người vận hành kiểm soát, không qua ứng dụng này.

Không yêu cầu tắt antivirus, chạy Administrator hoặc đổi policy toàn hệ thống. Giữ hệ điều hành/VMware cập nhật theo chính sách phòng lab. Snapshot là công cụ phục hồi trạng thái, không chứng minh không có VM escape. Process separation/timeout cũng không phải sandbox mạnh. VM không bảo đảm an toàn tuyệt đối.

## Localhost và quay video

```text
HOST: IDE + công cụ ghi hình → ghi hình cửa sổ VMware
VM:   browser 127.0.0.1:8000 → FastAPI + frontend build + model + SQLite + workers
VM:   mẫu PE/dataset riêng ngoài thư mục phát hành
```

Mở URL trong **browser VM**. Browser VM không gửi mẫu về backend ở host. Host không cần giữ backend đang chạy trong lúc demo mẫu chưa rõ/mã độc. Không dùng IP host thay localhost để “tiện nối mạng”. Không mở mẫu bằng double-click, shell, rundll32 hoặc LoadLibrary để quay video; ứng dụng chỉ đọc bytes tĩnh.

History/report cũ nếu chuyển thủ công vẫn mang provenance gốc; không đổi thời điểm/môi trường để gọi là kết quả mới VM. Gói xuất mặc định không chuyển chúng.

## Checklist do người vận hành xác nhận trong VM

| Mục | Bằng chứng cần lưu |
|---|---|
| Cài môi trường mới từ locks | Python version, pip check, inspect-schema output |
| Runtime giữ frontend build | readiness frontend.built=true, mở SPA routes |
| Model nếu có | check-model, schema hash/class order/native checksum |
| Chạy offline | Các trang/kiến thức/biểu đồ local không yêu cầu tài nguyên mạng |
| Cô lập và snapshot | Ghi cấu hình VM/snapshot trước mẫu |
| Phân tích thực tế | Job events, metadata, prediction/SHAP/time/report có provenance |

Phiên bàn giao này **chưa chạy VMware**. Checklist trên chưa được đánh dấu đã đạt trong VM.
