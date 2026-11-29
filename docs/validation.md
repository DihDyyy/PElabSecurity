# Chuẩn bị VMware/nghiên cứu — run 20261101T015624Z-559ff8

Người dùng xác nhận chưa có PE được chỉ định, DikeDataset/nhãn, EMBER2024/provenance, model nghiên cứu hoặc VM có thể truy cập. Theo chỉ dẫn tiếp theo, giữ nguyên phần mềm đã nghiệm thu và bắt đầu bằng [lộ trình chuẩn bị VMware](bat-dau-nghien-cuu.md). Không tải/clone dữ liệu nhị phân hoặc tạo model thay thế.

| Kiểm tra ở lượt chuẩn bị này | Kết quả/phạm vi |
|---|---|
| VMware trên host | **passed**: thấy Workstation 17.6.4 build 24832109, vmrun list **0 VM đang chạy**. Không chứng minh có/không có VM đang tắt. Log vmware-presence/vmrun-list. |
| Hardware CIM | **blocked / HARDWARE_QUERY_DENIED**, Access denied 0x80041003 trong môi trường Codex; không kết luận VT-x/AMD-V tắt hoặc host thiếu RAM. Không nâng quyền/đổi policy. |
| Mã đang hoạt động | **passed**: so hash 105 file source/config/lock/DESIGN với ZIP trước, không đổi nghiệp vụ/UI/encoder/tests. Git chưa khởi tạo, không có AGENTS.md tại các vị trí liên quan được kiểm tra. |
| Runtime schema | **passed**, đo lại cùng hash 2866c02970e192c31ca03d8e45a537fb1bd116f1d48ab96648a4d2427b4349b8, 2269 chiều. Không PE thật. |
| Hướng dẫn PowerShell | **passed**: parser kiểm tra 9 block và chạy hàm Invoke-PeLabResearch với train --help qua runner thật; chưa cài guest hay chạy dataset. |
| Backend/ML/frontend/build | **Giữ bằng chứng run 20261031T155500Z-4b2325**, không chạy lại/count lại để tăng số. Xem bảng lịch sử phía dưới và retained_prior_evidence trong JSON mới. |
| PE/model/dataset/VM | **not_run** với PE_INPUT_REQUIRED, MODEL_REQUIRED, DATA_REQUIRED, VMWARE_NOT_RUN; chưa có metrics/model nghiên cứu/PE E2E hoặc cài sạch VM. |

Chỉ tài liệu/bằng chứng thay đổi. Hướng dẫn mới dùng đường dẫn nhập thực, VM nhận dữ liệu riêng còn mạng và VM phân tích cô lập, setup dev --skip-frontend cho Python research trên runtime build, cùng CLI audit/extract/split/train/global SHAP/ablation/reduce/prepare-ember/evaluate sẵn có. Liên kết chính thức chỉ dùng tài liệu/điểm tải thủ công trong VM; không có downloader mẫu trong ứng dụng. Các công việc dài qua runner đã có, có heartbeat.

Log mới ở artifacts/acceptance/20261101T015624Z-559ff8/. [acceptance-status.json](acceptance-status.json) là snapshot trước export; release/delivery-status.json bổ sung audit/hash/portable smoke của đúng ZIP cuối. Source/runtime được xuất lại sau sửa docs, không build/test lại source không đổi. Audit và kiểm tra runtime mới tái dùng dependencies 3.11 hiện có; không là VMware/cài sạch. Report trước giữ nguyên tại [history](history/before-vm-preparation-validation.md), JSON trước tại [history JSON](history/before-vm-preparation-status.json).

---

Nội dung dưới thuộc lượt nghiệm thu phần mềm trước, chưa phải kết quả mới của phiên chuẩn bị VM.

# Nghiệm thu Python 3.11, TreeSHAP và runtime — 31-10-2026

**Python/ML đã gỡ chặn.** Run hiện tại `20261031T155500Z-4b2325` chạy trực tiếp trong Codex bằng `.venv311/Scripts/python.exe`, Python **3.11.9 x64**, venv cô lập. NumPy **2.2.6**, pefile **2024.8.26**, LightGBM **4.6.0**, CatBoost **1.2.8**, SHAP **0.48.0**, scikit-learn **1.6.1**, thrember **0.1.0** đúng locks. Native imports và `pip check` đạt. Không tải/cài lại runtime hoặc nâng pins; tái dùng môi trường người dùng đã chuẩn bị, không nhận là cài sạch mới.

Log/JUnit/JSON nội bộ: `artifacts/acceptance/20261031T155500Z-4b2325/`. [acceptance-status.json](acceptance-status.json) là snapshot trước export đã bỏ đường dẫn cá nhân. `release/delivery-status.json` bổ sung audit/relocation của đúng ZIP cuối theo SHA, tránh vòng lặp tự tham chiếu. Không đưa log chứa đường dẫn cá nhân vào ZIP.

## Bằng chứng người dùng và lịch sử

Đã đọc status, log và JUnit/JSON các run người dùng cung cấp, không sửa chúng:

| Run | Bằng chứng xác minh được |
|---|---|
| `20261031T153147Z-75f65a` | Setup dev ML-only thành công trên 3.11.9; không có JUnit trực tiếp ở root run setup. |
| `20261031T153521Z-e61d52` | Mỗi bài LightGBM/CatBoost 1 passed; `backend-full.xml` ghi **64 tests, 0 failure/error/skipped**. Đây là số đọc từ XML, không cộng số report cũ. |
| `20261031T153617Z-27ed28` | Setup dev đầy đủ thành công, extractor/schema đã kiểm tra; receipt cuối tái dùng venv. |
| `20261031T153729Z-f8453a` | Backend **62 passed, 2 deselected**, mỗi bài ML riêng **1 passed**, frontend **8 passed**, build/API/SPA/proxy đạt; schema hash khớp run mới. |

Các report thiếu 3.11/ML blocked trước đó **đã được thay thế**, không bị sửa ngược. Giữ nguyên [report trước](history/2026-10-31-before-runtime311-validation.md), [JSON trước](history/2026-10-31-before-runtime311-status.json) và artifacts lịch sử. JSON mới ghi `verified_user_runs` cùng hash các status/log nguồn, tách khỏi các lệnh Codex chạy ở lượt này. Thư mục hiện không có Git repository; không tìm thấy AGENTS.md tại các vị trí liên quan đã kiểm tra, không reset/checkout hoặc thay công việc người dùng.

## Các thay đổi đã kiểm chứng

- `scripts/evidence.py`: tên bước/thời điểm bắt đầu/kết thúc, output stream UTF-8 theo chunk ra console và log cùng lúc; gộp stdout/stderr vào một pipe với reader thread tránh deadlock, chuẩn hóa newline khi runner lồng nhau. Khi im lặng có heartbeat 12 giây với tên bước/thời gian, không phần trăm giả.
- Giữ `exit_code` và định dạng evidence cũ; thêm `*.command.json` ghi `outcome`, `timed_out`, `cancelled`, `process_exit_code`. Timeout đóng đúng Windows Job Object, chờ child dừng; Ctrl+C ghi hủy rồi truyền KeyboardInterrupt. Chỉ dọn cây process thuộc command, không kill theo tên Python/Node. Test hủy tiêm KeyboardInterrupt vào vòng đợi với child/descendant thật, không nhận đã kiểm tra phím vật lý trên mọi terminal Windows.
- Acceptance không công nhận thiếu JUnit, 0 tests, skipped hoặc số bài ML khác 1 là passed; bỏ biến filter/optimization không chủ ý ở process con.
- Hai test mới cho native LightGBM/CatBoost: fit ma trận số xác định, save/load `.txt`/`.cbm` trong tmp, manifest/checksum/version/schema/mask không sắp lại, prediction/raw margin trước-sau, TreeSHAP/raw additivity và năm nhóm. Giữ tolerance SHAP `rtol=1e-4, atol=1e-5`; so native trước/sau `1e-12`. Provenance **SOFTWARE_TEST_ONLY** buộc artifact bị từ chối làm model nghiên cứu, không đưa fixture vào registry ứng dụng/release.
- Trang phân tích giữ layout mydealz, thêm `MODEL_REQUIRED` và hướng dẫn `PELAB_MODEL_DIR` khi không có model hợp lệ; không dựng prediction/SHAP/chart. Không sửa DESIGN.md, encoder/schema builder, pins hoặc hai bài RAM gốc.
- Relocation bổ sung khởi động thật `scripts/start-demo.cmd` từ root giải nén có dấu cách trên Windows/Python 3.11; dùng venv hiện có qua đường dẫn tuyệt đối, không sao chép venv. Kết quả ZIP cuối xem sidecar/delivery-status.

## Lượt kiểm thử mới trên Python 3.11.9

| Mục | Kết quả và bằng chứng |
|---|---|
| Runner cuối | **3 passed**, `runner-final.xml/log`: output từng phần/Unicode trước exit, stderr lớn không deadlock, exit **7** giữ nguyên, heartbeat, timeout và hủy dọn descendant. |
| Native save/load + runner | **5 passed**, `runner-and-native.xml`: 3 runner + mỗi backend native 1 test. Hai native fixture dùng schema runtime thật; không là model phát hiện mã độc đã huấn luyện. |
| Backend độc lập | **65 passed, 4 deselected**, 0 failure/error/skipped, `acceptance-final/backend-tests.xml/log`. Bốn deselected là 2 bài RAM gốc + 2 bài native mới; chúng đã có lượt chạy ML riêng, không cộng vào số này. |
| LightGBM RAM–TreeSHAP | **1 passed**, 0 skipped/failure/error, `acceptance-final/ml-lightgbm.xml`, `ml_lightgbm.log`; class mapping, shape/finite/base, raw log-odds additivity, sigmoid và tổng nhóm/zero denominator giữ nguyên. SHAP có warning shape API LightGBM, assertions vẫn đạt. |
| CatBoost RAM–TreeSHAP | **1 passed**, 0 skipped/failure/error, `acceptance-final/ml-catboost.xml`, `ml_catboost.log`; cùng phạm vi hợp đồng phần mềm. |
| Frontend | **8 passed**, 0 pending/failed, `acceptance-final/frontend-tests.json`; bổ sung assertion MODEL_REQUIRED trong test trạng thái thiếu model hiện có. |
| TypeScript/Vite | **passed**, `acceptance-final/frontend_build.log`; warning bundle lớn vẫn được ghi, không tắt warning để làm xanh. |
| API/SPA/assets/proxy/SQLite | **passed**, `acceptance-final/http-smoke.json`; backend 127.0.0.1:8000, Vite 127.0.0.1:5173. Extractor/schema ready, metadata_ready=true, models=[], inference_ready=false, history/runs=0 trong state tạm. SQLite/upload/report/worker boundaries ở pytest. |
| Wrapper acceptance.cmd | **passed**, `acceptance-final.log/command.json`; dùng PELAB_VENV=.venv311, console UTF-8 đúng và log hiện trực tiếp. |
| Schema runtime | **passed**, `runtime-schema.json`, `runtime-layout.json`, `inspect-schema.log`; 2269 selected, 2568 full declared, đủ tên/offset/hash/versions. |
| CLI/compile | **13 --help thực**, compileall Python 3.11 đạt; chưa chạy nghiên cứu cần dữ liệu. |

Lượt targeted đầu có **3 failed, 2 passed** do fixture đọc JSON thiếu encoding UTF-8 và threshold_source không đúng literal contract; giữ `before-fixture-fixes.xml`. Đã sửa fixture, không nới assertion/tolerance hoặc đổi business contract. Lượt acceptance đầu đạt nhưng phát hiện console cha dùng cp1252 và CRLF nhân lên khi lồng runner; sửa UTF-8/newline, chạy lại runner và acceptance cuối như bảng. Log cũ không bị đổi thành passed.

## Schema, nghiên cứu và phạm vi còn thiếu

`pe_fusion5_v1`, hash **2866c02970e192c31ca03d8e45a537fb1bd116f1d48ab96648a4d2427b4349b8**. Sáu khối: HeaderFileInfo 74, ImportsInfo 1282, SectionInfo 224, StringExtractor 177, ByteHistogram 256, ByteEntropyHistogram 256. Xem [schema.md](schema.md), [runtime-schema-summary.json](runtime-schema-summary.json); tên đầy đủ và biểu diễn/hashing ở `configs/pe_fusion5_v1.json`. Phiên bản/commit giữ nguyên. Runtime schema đo vector trên text không PE/default parser=None, **không chứng minh PE thật tương đương**.

Đã đối chiếu code Dike audit/label-before-cast/hash conflicts, role/split/holdout guards, weights theo training fold, Optuna TPESampler, SHAP/Pearson selection trong fold, threshold OOF, retrained ablation và đánh giá EMBER độc lập. CLI thật trong [research.md](research.md); `--help` đã chạy, guards/leakage boundaries có unit tests. Không có dữ liệu được cung cấp để chạy những thí nghiệm này.

PE roundtrip: **not_run / PE_INPUT_REQUIRED**. Model nghiên cứu/native inference: **MODEL_REQUIRED**. DikeDataset training/Optuna/global SHAP/ablation/reduction/latency và EMBER2024: **DATA_REQUIRED/MODEL_REQUIRED**, chưa chạy. VMware: **not_run / VMWARE_NOT_RUN**. Không dùng model test, không tải/tạo/chọn PE hệ thống và không dùng số liệu minh họa làm kết quả nghiên cứu. Không có lượt cài sạch mới hoặc chuẩn bị/cài wheelhouse trong lượt này.

## Gói chuyển môi trường và chạy lại

Hai ZIP mới: `release/pe-insight-lab-source.zip`, `release/pe-insight-lab-runtime.zip`. Audit của đúng bytes ZIP nằm trong `release/*.audit.json`, SHA tại `release/SHA256SUMS.txt`, trạng thái sau export trong `release/delivery-status.json`. Content/signature/manifest scanner kiểm tra PE/OLE kể cả offset nhúng, archive lồng, encoded strings dài, private paths/config và checksum mọi entry; có giới hạn với encoding tùy ý. Không đóng gói PE/dataset, model fixture/thay thế, uploads/SQLite, .env riêng, venv/node_modules, wheelhouse hoặc installer.

Portable smoke giải nén ZIP cuối sang đường dẫn có dấu cách: TestClient, HTTP demo CLI, SPA/assets và **start-demo.cmd thật** với 3.11.9/pins hiện có. Đây là tái sử dụng dependencies, không là VM hoặc cài sạch. Chỉ tiến trình do smoke tạo được dừng; kiểm tra cổng 8000/5173 giải phóng sau đó.

Mở dev từ hai terminal ở root, mỗi terminal đặt `$env:PELAB_VENV='.venv311'`, gọi `scripts/start-backend.cmd` và `scripts/start-frontend.cmd`, URL http://127.0.0.1:5173. Dừng Ctrl+C tại đúng terminal. Demo: cùng biến venv, `scripts/start-demo.cmd`, URL http://127.0.0.1:8000. [README](../README.md) có lệnh sao chép được; [vmware.md](vmware.md) và [demo-video.md](demo-video.md) có quy trình VM/cô lập/snapshot và kịch bản 7–10 phút. Trên VM tạo venv mới từ locks, đặt PELAB_ENVIRONMENT=vm-isolated, toàn bộ frontend/backend/model/parser trong VM; không dùng backend host để nhận mẫu VM.
