# Kiểm chứng môi trường Python và nhánh cài offline — 31-10-2026

Run hiện tại: `20261031T143028Z-883789`. **Mục tiêu native ML chưa đạt**: chưa tìm thấy executable CPython 3.11 x64 được xác minh trong phạm vi cấu hình/launcher/registry/gói manager/vị trí chuẩn liên quan, chưa có bộ cài hoặc wheelhouse cục bộ được cung cấp. Không tạo `.venv311`, không cài ML vào 3.14, không fit hai model RAM. Đây không phải kết luận máy Windows của người dùng không có Internet hoặc không có 3.11 ở một vị trí khác.

[acceptance-status.json](acceptance-status.json) là snapshot trước export đã bỏ đường dẫn máy phát triển. `release/delivery-status.json` bổ sung audit/relocation của đúng ZIP cuối theo SHA-256. Log gốc ở `artifacts/acceptance/20261031T143028Z-883789/`; không đóng gói log riêng có đường dẫn môi trường. Report trước được giữ nguyên tại [history/2026-10-31-before-offline-bridge-validation.md](history/2026-10-31-before-offline-bridge-validation.md) và [JSON trước](history/2026-10-31-before-offline-bridge-status.json). Số 53 passed/2 deselected của run trước không được nhận là kết quả của lượt này.

## Khoảng trống thực sự đã sửa

- `install-python311.cmd` trước đây phụ thuộc manager. Nay nhận full installer PSF cục bộ bằng `--installer`/`--target`, xác minh Authenticode, product/version/kiến trúc, SHA-256 tùy chọn và executable sau cài. Cài per-user, `/norestart`, không đổi PATH/launcher, không xóa hoặc merge thư mục cũ. Installer exit 0 chưa đủ để công nhận runtime.
- Hỗ trợ MSIX manager cục bộ có SHA-256, đúng identity/publisher/kiến trúc; Windows `Add-AppxPackage` vẫn phải xác minh chữ ký, không thêm chứng chỉ/policy bypass. Manager chưa phải runtime; máy offline nên dùng full CPython installer hoặc executable có sẵn. Chưa có bộ cài thật để chạy nhánh này ngoài fixture.
- Resolver dùng cùng contract cho bootstrap/setup: ưu tiên executable cấu hình, manager qua alias hoặc đăng ký gói hiện tại, launcher, registry/vị trí chuẩn có giới hạn; probe executable/version/bits/venv/ensurepip. Explicit sai không âm thầm fallback sang 3.14. Python hiện có chỉ được dùng làm control chạy stdlib thiết lập, không được gọi là stack ML.
- Wheelhouse thêm profile `ml` từ locks dev hiện có, không yêu cầu thrember khi chỉ chạy hai bài RAM. Trước pip, kiểm tra checksum, tên/version, wheel ABI/platform tags, Requires-Python và Requires-Dist/marker/extras bắc cầu; liệt kê các pin/dependency còn thiếu. `verify --metadata-only` chỉ kiểm tra metadata target khai báo, không nhận native imports đã đạt.
- Preflight `--profile ml` và `--ml-only` dùng gate ML sẵn có. Giữ nguyên hai bài TreeSHAP và assertion RAM; kiểm tra hash với release trước xác nhận không đổi chúng, UI/mydealz, schema/adapter hoặc locks. Không tạo helper model hoặc model thay thế.
- Thêm 9 bài test điều phối với text/metadata và spy: explicit sai, manager không có alias/winget, không có công cụ/đầu vào, installer chữ ký/checksum/exit code, bảo toàn target, MSIX, wheel dependency thiếu/sai ABI/extras và đường dẫn có dấu cách. Chúng không chứng minh đã cài Python hay chạy TreeSHAP thật.

## Kết quả mới

| Mục | Kết quả, môi trường và bằng chứng |
|---|---|
| Runtime discovery/setup | **blocked**. `py -0p` chỉ liệt kê 3.14 trong môi trường thực thi; resolver ghi launcher exit 103. Không có manager package/alias/winget được quan sát. Các biến đầu vào installer/interpreter chưa cấu hình. `registered-interpreters.log`, `tools-and-appx-observation.log`, `runtime-check.json`, `bootstrap-setup-guard.log`. Guard trả exit 3, không tạo venv sai phiên bản. |
| Mạng tải runtime | Không tải lại trong lượt này: cùng rào cản trước chưa có thay đổi liên quan. Bằng chứng **lịch sử**, run `20261031T110244Z-c662c7`: curl python.org exit 7/Bad access; Node connect EACCES. Không trình bày lỗi cũ là một lần tải/cài mới. |
| Python 3.11 clean install/dependencies | **blocked**. Chưa có target runtime/venv/dependencies. Observer thực tế: `scratch/venv-check/Scripts/python.exe`, Python **3.14.0**, venv có system-site-packages, Windows x64. NumPy **2.4.4**, pefile **2024.8.26**, pandas **3.0.6**; LightGBM/CatBoost/SHAP chưa cài. Không dùng đây làm nghiệm thu locks. |
| LightGBM–TreeSHAP | **blocked**, `tests_executed=false`; chưa fit, chưa có stdout/JUnit của bài native vì gate chặn trước khi chạy. `native-ml-attempt/status.json` ghi chính xác node ID/lệnh cần chạy và pin mismatch. |
| CatBoost–TreeSHAP | **blocked**, tách riêng LightGBM, `tests_executed=false`. Không skipped/passed thay thế và không tạo SHAP giả. |
| Backend độc lập cuối | **62 passed, 2 deselected**, 0 failed/error/skipped. Python **3.14.0** observer, `pytest -m "not ml"`; hai bài deselected chính là native ML, không tính vào passed. `backend-controls-final.log`, `backend-controls-final.xml`. |
| Frontend | **8 passed**, 0 failed/pending; `software-regression/frontend-tests.json`. Source giao diện không thay đổi. |
| TypeScript/Vite build | **passed**, `software-regression/frontend_build.log`. Asset local, không thay DESIGN.md hoặc thư viện frontend. |
| API/SPA/assets/proxy/SQLite | **passed**, `software-regression/http-smoke.json`. Backend thật 127.0.0.1:8000, Vite 127.0.0.1:5173; service_ready=true, inference_ready=false, extractor/schema chưa ready; models=[], analyses.total=0, experiment_count=0. Không coi HTTP 200 là model ready. |
| CLI/CMD/compile | 5 module `--help` và wrapper installer có tham số thật; đường dẫn thiếu có dấu cách trả exit 3 rõ ràng, không gọi lệnh không tồn tại. Compileall bằng observer đạt. Các log `help-*`, `installer-wrapper-*`, `compileall.log`. |
| Bảo toàn schema/locks/ML tests | **passed** so hash với source ZIP trước khi export: frontend/src, DESIGN.md, schema builder/adapter/spec, mọi .lock, ML RAM checks và test TreeSHAP không đổi. Selected layout **2269**, full declared **2568**, commit `0ef753e81d98bf209f71b03cd331dfc190b5b54d`. Đây không phải runtime inspect-schema/hash/PE extraction mới. |

Pins target vẫn giữ NumPy 2.2.6, pefile 2024.8.26, LightGBM 4.6.0, CatBoost 1.2.8, SHAP 0.48.0 và closure trong locks. JSON ghi expected/observed tách biệt; không sửa pins để ép ML vào 3.14.

## Phần chưa chạy và cách tiếp tục

Python 3.11/venv/native dependencies, hai bài ML, cài full EXE/MSIX thật, wheelhouse thật và runtime schema hash vẫn **blocked** do chưa có đầu vào thiết lập/môi trường phù hợp. PE roundtrip thật, suy luận model native nghiên cứu, DikeDataset training/Optuna/global SHAP/ablation/reduction/latency, EMBER2024 độc lập và VMware đều **not_run** với `PE_INPUT_REQUIRED`, `MODEL_REQUIRED`, `DATA_REQUIRED`, `VMWARE_NOT_RUN` tương ứng. Không cần PE/dataset mã độc cho mục tiêu hai bài RAM.

Luồng ngắn đã hiện thực trong [ml-environment.md](ml-environment.md): chọn executable full **3.11 x64** qua `PELAB_PYTHON`; hoặc chuẩn bị full CPython EXE chính thức ngoài repo và gọi `install-python311.cmd --installer ... --target ...`. Đặt `PELAB_VENV=.venv311`, chạy `setup.cmd dev --ml-only` (thêm `--wheelhouse` nếu offline), rồi `verify-ml.cmd --regression`. Không yêu cầu manager/winget khi chúng chưa được cài. Không dùng bộ cài/wheelhouse ví dụ như thể sản phẩm đã cung cấp chúng.

## Hai gói bàn giao

Xuất lại `release/pe-insight-lab-source.zip` và `release/pe-insight-lab-runtime.zip` bằng exporter hiện có sau khi cập nhật docs/status. Kết quả kiểm toán của ZIP cuối nằm trong `release/*.audit.json`, checksum trong `release/SHA256SUMS.txt`, trạng thái đầy đủ ở `release/delivery-status.json`. Snapshot trong ZIP cố ý ở thời điểm trước export để không tạo vòng lặp tự tham chiếu SHA.

Audit kiểm tra content/chữ ký/entry/manifest, không chỉ đuôi file. Không đóng gói PE mẫu, dataset, model test/model thay thế, upload, `.env` cá nhân, venv, node_modules, cache hoặc bộ cài/wheelhouse. Kiểm tra di chuyển dùng đúng runtime ZIP cuối, giải nén sang đường dẫn mới có dấu cách, API/SPA/assets qua TestClient/HTTP bằng dependencies observer hiện có; **không phải** cài sạch Python 3.11 hoặc chạy VMware. Chỉ dừng tiến trình smoke do công cụ tạo.
