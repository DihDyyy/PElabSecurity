# PE Insight Lab

**Nghiên cứu và phát triển mô hình phát hiện mã độc PE dựa trên hợp nhất đặc trưng tĩnh kết hợp AI giải thích được.**

Ứng dụng local có React/TypeScript, FastAPI, SQLite, adapter thrember, LightGBM/CatBoost, pipeline Optuna, TreeSHAP, ablation huấn luyện lại và lựa chọn đặc trưng. Giao diện, kiến thức và thông báo nghiệp vụ bằng tiếng Việt. Chưa có dữ liệu/model thì ứng dụng mở ở trạng thái trống; không có điểm, lịch sử hoặc metric tạo sẵn.

**Không có tệp mẫu PE trong sản phẩm**, kể cả lành tính. Không tải dataset, mẫu hệ thống, pretrained model hoặc tự tạo PE cho demo/test. Chỉ phân tích tĩnh, không thực thi hoặc nạp DLL từ mẫu. Dữ liệu và tệp nghiên cứu do người vận hành chuẩn bị **ngoài thư mục phát hành**.

Trạng thái kiểm chứng thực tế nằm trong [docs/validation.md](docs/validation.md). Python **3.11.9 x64** trong `.venv311` đã chạy được với đúng locks: hai bài LightGBM/CatBoost–TreeSHAP, lưu/nạp native trong thư mục tạm, backend/frontend, build và API/SQLite/SPA/proxy đều đã kiểm thử. Schema runtime **2269 chiều**, hash `2866c02970e192c31ca03d8e45a537fb1bd116f1d48ab96648a4d2427b4349b8`. Các báo cáo blocked Python/ML trước đây là lịch sử đã được thay thế; vẫn chưa có PE riêng, model/dataset nghiên cứu hoặc lượt VMware. Không diễn giải kiểm thử phần mềm thành chất lượng phát hiện mã độc.

**Bước tiếp theo khi chưa có dữ liệu/model/VM:** theo [lộ trình bắt đầu nghiên cứu](docs/bat-dau-nghien-cuu.md), kiểm tra VMware, cài môi trường sạch và snapshot trước, sau đó người vận hành nhận dữ liệu từ nguồn chính thức trong VM. Không cần cài lại host đã nghiệm thu. Hướng dẫn nhập đường dẫn thực qua PowerShell, không giả định ổ đĩa/tài khoản hoặc tự tải mẫu.

## Kiến trúc

```text
frontend/          React, TypeScript, Vite, Tailwind, React Router, TanStack Query, Recharts
backend/pelab/     API, contracts, schema, extraction, model registry, prediction,
                   explanation, process workers, jobs, SQLite, reports
research/          audit, chuẩn hóa dữ liệu, split, training, evaluation, CLI
configs/           schema spec, JSON Schemas, cấu hình nghiên cứu
scripts/           cài/chạy/build/đóng gói/kiểm tra tính di chuyển
tests/             ranh giới API, dữ liệu, worker, SHAP, metrics, leakage, report
docs/              phương pháp, VMware, demo, tái lập, ma trận yêu cầu
data/, models/     chỉ README ở gói phát hành; kết quả/model có sau khi người dùng chạy
```

React gọi `/api`; Vite proxy đến `127.0.0.1:8000`. Demo phục vụ frontend build cùng FastAPI, không cần Node chạy. `/api/*` không rơi vào SPA fallback. OpenAPI JSON: `/api/openapi.json`; không dùng Swagger UI/CDN từ xa.

Một backend điều phối; số worker phân tích cấu hình riêng. Mỗi tác vụ có process Windows `spawn`, timeout thực sự terminate/join và cleanup tệp tạm. SQLite chỉ lưu metadata/kết quả/provenance; mặc định không lưu vector và không bao giờ lưu binary PE. Worker process không thay thế VM.

## A. Cài và kiểm tra trên máy thật trước

### 1. Công cụ và thiết kế

Cần Windows 11 x64, Python **3.11 x64**, Node.js **>=22.12** và npm để phát triển/build. Không cần GPU hoặc quyền Administrator. Có thể cài Python riêng bằng công cụ quản lý Python vào tài khoản người dùng. Nếu launcher `py -3.11` chưa tìm được Python, đặt `PELAB_PYTHON` đến interpreter 3.11 đã cài trước khi chạy setup. Không dùng Python 3.14 cho bộ khóa ML đã chọn.

### 2. Cài phụ thuộc

Các `.cmd` chạy được từ **CMD hoặc PowerShell**. PowerShell chặn `npm.ps1` thì dùng `npm.cmd`; không đổi execution policy toàn hệ thống. Có wrapper `.ps1` cho máy đã cho phép chạy script, nhưng không bắt buộc.

```powershell
.\scripts\setup.cmd dev
Copy-Item .env.example .env
```

Setup tạo `.venv` nếu chưa có; venv đã có phải đúng **3.11 x64 và không dùng system-site-packages**. Không xóa venv cũ. Setup cài exact version pins và nguồn thrember tại commit đã ghim, chạy `pip check`, `inspect-schema`, preflight/TreeSHAP trong RAM, rồi `npm ci`. Mọi lệnh cài chỉ tải thư viện; không gọi downloader dữ liệu/model. Giữ locks và `frontend/package-lock.json` khi chuyển máy.

Chọn interpreter và một venv khác nếu cần (biến đặt trong terminal, không sửa PATH):

```powershell
$env:PELAB_PYTHON='C:\Tools\Python311\python.exe'
$env:PELAB_VENV='.venv-311'
.\scripts\setup.cmd dev
.\scripts\preflight.cmd --profile dev
.\scripts\acceptance.cmd
```

Đường dẫn interpreter là ví dụ, thay bằng nơi bạn đã cài Python 3.11 x64. Mọi script backend/demo/test/export dùng `PELAB_VENV` này. Repository hiện tại đã có `.venv311` được kiểm chứng; đặt `PELAB_VENV=.venv311` trong **mỗi terminal mới** để sử dụng lại. Có thể dùng `setup.cmd dev --venv "đường dẫn khác"`, sau đó đặt `PELAB_VENV` cùng giá trị trước các lệnh khởi động. Khi thiếu 3.11, setup dừng sớm với `BLOCKED_ENVIRONMENT`, không tự dùng 3.14. Hướng dẫn cài từ nguồn chính thức, log nghiệm thu và wheelhouse offline: [docs/windows-python.md](docs/windows-python.md).

Nếu đã có Python 3.11 x64, đặt `PELAB_PYTHON` như trên và bỏ bước cài runtime. Nếu manager/winget đều chưa có, dùng **full installer chính thức đã tải sẵn**, ngoài repository:

```powershell
.\scripts\install-python311.cmd --installer "D:\PELabSetup\python-3.11.9-amd64.exe" --target "D:\PELabTools\Python311"
if ($LASTEXITCODE -ne 0) { throw 'Chưa cài/xác minh được runtime; xem log.' }
$env:PELAB_PYTHON='D:\PELabTools\Python311\python.exe'
$env:PELAB_VENV='.venv311'
.\scripts\setup.cmd dev --ml-only --wheelhouse "D:\PELabSetup\wheels-311"
.\scripts\verify-ml.cmd --regression
```

Các đường dẫn/tệp là ví dụ do người vận hành chuẩn bị, không được sản phẩm cung cấp. Bộ cài EXE phải có chữ ký Windows **Valid** của Python Software Foundation và product/version 3.11; có thể thêm `--sha256` để đối chiếu checksum chính thức. Cài per-user, không đổi PATH hoặc launcher toàn hệ thống; target đã có không bị xóa. Nếu có mạng và muốn pip tải thư viện, bỏ `--wheelhouse`. Nếu đã có Install Manager, `install-python311.cmd` không cần installer; alias lỗi có thể đặt `PELAB_PYMANAGER` hoặc `--manager` tới executable đã xác minh từ gói đăng ký. MSIX cục bộ được hỗ trợ với SHA-256 và kiểm tra ký của Windows, xem [ml-environment.md](docs/ml-environment.md).

Bootstrap dùng Python hiện có chỉ để chạy công cụ stdlib chọn/cài runtime; nó không dùng 3.14 làm stack ML. Ưu tiên executable cấu hình, sau đó manager qua alias/đăng ký gói, launcher, registry 3.11 và vị trí chuẩn có giới hạn; không tự tải khi chỉ tìm. Nhánh `--ml-only` dùng pins dev hiện có, pip check và hai node pytest thật, chưa inspect-schema/npm/thrember. Wheelhouse profile `ml` không yêu cầu thrember; kiểm tra checksum, wheel tags Windows x64/CPython 3.11 và toàn bộ dependency closure trước pip. Sau đó chạy `setup.cmd dev` cùng venv khi cần toàn bộ extractor/web.

`verify-ml.cmd` (hoặc `preflight.cmd --ml-only`) ghi phiên bản distribution/module, native import và JUnit riêng từng backend; không bị chặn bởi việc chưa có model/schema runtime. Test 0 bài hoặc skipped không được tính passed. `--regression` chỉ chạy toàn bộ backend sau khi cả hai bài ML đạt. Log ở `artifacts/acceptance/<run>`; thiếu môi trường trả exit 3 và ghi blocked. Xem [hướng dẫn ML riêng](docs/ml-environment.md).

Nếu chỉ cần mở web/API trống với ít thư viện:

```powershell
.\scripts\setup.cmd web
```

Profile `web` cố ý không có extractor/model stack; readiness ghi đúng thiếu tính năng. Chuyển sang `dev` hoặc `runtime` để cài trích xuất, suy luận và SHAP.

Các lớp khóa:

| File | Vai trò |
|---|---|
| requirements-web.lock | FastAPI/Pydantic/Uvicorn/SQLite trong stdlib, NumPy, pefile |
| requirements-inference.lock | Web + thrember dependencies, LightGBM/CatBoost/SHAP |
| requirements-research.lock | Inference + Optuna/study dependencies |
| requirements-dev.lock | Research + pytest/httpx |
| requirements-thrember.lock | Nguồn thư viện chính thức tại commit cụ thể |
| requirements-build.lock | Build tooling được ghim cho nguồn thrember |

Python pins: FastAPI 0.128.0, Pydantic 2.13.4, pefile 2024.8.26, NumPy 2.2.6, scikit-learn 1.6.1, LightGBM 4.6.0, CatBoost 1.2.8, Optuna 4.3.0, SHAP 0.48.0. Nguồn EMBER2024: `0ef753e81d98bf209f71b03cd331dfc190b5b54d`. Phiên bản cài thực tế, native imports và `pip check` trên 3.11.9 đã khớp; lượt mới tái dùng venv người dùng đã thiết lập, không nhận là một lần cài sạch mới. Không đổi locks/schema để làm test đạt.

### 3. Development tại localhost

Mở hai terminal tại gốc dự án:

```powershell
$env:PELAB_VENV='.venv311'
.\scripts\start-backend.cmd
```

```powershell
$env:PELAB_VENV='.venv311'
.\scripts\start-frontend.cmd
```

Mở **http://127.0.0.1:5173** bằng trình duyệt trên máy thật. Backend ở **http://127.0.0.1:8000**. Chỉ bind `127.0.0.1`, CORS development chỉ cho origin `http://127.0.0.1:5173`. Không tunnel, public host hoặc cloud.

Nếu dùng venv đã nghiệm thu, thêm `$env:PELAB_VENV='.venv311'` trước lệnh start ở **cả hai terminal**, đứng tại root dự án. Dừng bằng `Ctrl+C` trong đúng terminal của dịch vụ. Trước demo, dừng backend development để giải phóng cổng 8000; không kill toàn bộ Python/Node trên máy.

```powershell
.\scripts\check-readiness.cmd
.\scripts\test.cmd
.\scripts\acceptance.cmd
```

Kiểm tra tổng quan: lịch sử và experiment runs bằng 0, registry trống, không có nhãn mặc định. Không có model thì metadata vẫn dùng được **khi extractor đã cài đúng**. Nếu extractor cũng thiếu, UI giữ chức năng kiến thức/lịch sử trống và giải thích lý do nút phân tích chưa sẵn sàng.

Không cần chuẩn bị PE để thực hiện cài, đọc cấu hình, kiểm thử phần mềm và build. Trên máy thật chỉ chọn tệp **đã biết lành tính do bạn chủ động cung cấp**, hoặc JSON đặc trưng có provenance. Không lấy tệp Windows làm mẫu tự động. Chuyển sang VM trước khi tiếp nhận tệp chưa rõ an toàn.

### 4. Build và chạy demo trên máy thật

```powershell
$env:PELAB_VENV='.venv311'
.\scripts\build.cmd
.\scripts\start-demo.cmd
```

Dừng backend development bằng `Ctrl+C` trước khi chạy demo cùng cổng. Mở **http://127.0.0.1:8000**. Frontend build, kiến thức, icons và system font dùng được offline. Node không cần chạy trong chế độ này. Không có model vẫn mở được web.

Setup/acceptance nay in tên bước, thời điểm, output UTF-8 trực tiếp và kết quả/mã thoát. Khi process im lặng, có heartbeat mỗi 12 giây với tên bước/thời gian; không có phần trăm giả. Log vẫn lưu cùng run, thêm `*.command.json` cho exit/timeout/hủy. `Ctrl+C` ghi cancelled và truyền KeyboardInterrupt; chỉ cây process của command được dọn bằng Windows Job Object.

## Cấu hình môi trường

Đọc `.env.example`; đường dẫn tương đối được tính từ **project root**, không theo thư mục terminal. Các biến môi trường đã đặt có ưu tiên hơn `.env`.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| PELAB_MODE | development | development hoặc demo |
| PELAB_DATA_DIR | ./data | SQLite và experiments do người dùng chạy tạo |
| PELAB_MODEL_DIR | ./models | Chỉ model native tin cậy |
| PELAB_SCHEMA_FILE | ./configs/pe_fusion5_v1.json | Snapshot schema sau inspect-schema |
| PELAB_ENVIRONMENT | host-known-benign | host-known-benign hoặc vm-isolated; khai báo của người vận hành, không tự phát hiện VM |
| PELAB_MAX_UPLOAD_MIB | 20 | Giới hạn file; JSON đặc trưng tối đa thêm 2 MiB |
| PELAB_TIMEOUT_SECONDS | 120 | Timeout process phân tích |
| PELAB_WORKERS | 2 | Số process tác vụ đồng thời |
| PELAB_MAX_QUEUED | 8 | Số chỗ chờ ngoài workers |
| PELAB_STORE_VECTOR | false | Có lưu vector kết quả vào SQLite không |

Seed, folds, số trials, label policy và tiêu chí giảm chiều: `configs/research.json`. Không đặt đường dẫn dataset trong browser. Dataset paths chỉ qua CLI local.

## B. Xuất gói và chuyển vào VMware

### 1. Xuất ở máy thật

```powershell
.\scripts\export-source.cmd
.\scripts\export-runtime.cmd
```

Kết quả: `release/pe-insight-lab-source.zip`, `release/pe-insight-lab-runtime.zip` và báo cáo `.audit.json` tương ứng. Cả hai dùng allowlist, quét chữ ký/nội dung PE/OLE, archive lồng, chuỗi mã hóa dài và cấu hình/đường dẫn riêng. Không mang `.venv`, node_modules, dữ liệu, uploads, DB/history hoặc `.env`.

Audit mới ghi SHA-256/kích thước ZIP, kiểm tra đường dẫn/entry trùng trên Windows và đối chiếu checksum mọi entry với `package-manifest.json`. Sau export, thử chuyển đường dẫn bằng `scripts\acceptance.cmd --runtime-package .\release\pe-insight-lab-runtime.zip`; có thể dùng `python -m scripts.portable_check --help` để chỉ chạy relocation. Bằng chứng đầy đủ có trong `artifacts/acceptance/<run>/status.json`; [docs/acceptance-status.json](docs/acceptance-status.json) là bản bàn giao đã loại đường dẫn máy phát triển. Relocation dùng dependencies hiện có, không phải cài sạch hay VMware.

Gói source để phát triển/build lại, không mang `frontend/dist`. Gói runtime có `frontend/dist`, backend, contracts/research code, locks, configs, scripts, docs; không cần Node khi demo. Runtime không chứa frontend source/tests; muốn phát triển dùng gói source.

Mặc định không mang model. Sau khi huấn luyện và kiểm tra thật, có thể chuyển riêng thư mục model + schema hoặc **chủ động** đưa model ID vào runtime:

```powershell
.\scripts\export-runtime.cmd --include-model MODEL_ID_DA_HUAN_LUYEN
```

Lựa chọn này kiểm tra native file, manifest, schema, class mapping, feature count và training manifest trước khi copy. Không nạp pickle/joblib hoặc model từ URL. Khi không có model, không dùng model thay thế để đóng gói.

### 2. Cài mới trong VM

Chép gói sạch khi VM còn ở giai đoạn thiết lập. Giải nén đến thư mục bất kỳ có quyền ghi. Cài Python 3.11 x64 riêng trong VM. **Không sao chép `.venv`/node_modules từ host.** Cài đủ phụ thuộc khi còn mạng:

```powershell
.\scripts\setup.cmd runtime
Copy-Item .env.example .env
```

Chỉnh `.env` trong VM: `PELAB_MODE=demo`, `PELAB_ENVIRONMENT=vm-isolated`, và đường dẫn data/model **của VM**. Giữ mẫu/dữ liệu nghiên cứu ngoài thư mục phát hành. Model native riêng nếu có đặt vào thư mục tin cậy đã cấu hình. Nếu schema/model được chuyển từ host, giữ nguyên và đối chiếu với kết quả inspect-schema; **không bắt buộc huấn luyện lại chỉ vì chuyển môi trường**.

```powershell
.\scripts\start-demo.cmd
```

Trong terminal khác của VM:

```powershell
.\scripts\check-readiness.cmd
.\scripts\check-readiness.cmd --require-model
.\.venv\Scripts\python.exe -m research.cli check-model --model .\models\MODEL_ID_DA_HUAN_LUYEN
```

`--require-model` trả exit code khác 0 nếu chưa có model; đó là trạng thái đúng. Kiểm tra frontend built, schema ID/hash, version, class order [0,1], mask và provenance. Chỉ tiếp tục demo suy luận sau khi các điều kiện này đạt.

### 3. Snapshot, cô lập và ghi hình

Theo [docs/vmware.md](docs/vmware.md), tạo snapshot sạch sau cài/kiểm tra; cấu hình cô lập trước khi người vận hành đưa mẫu mã độc riêng vào. Cả frontend/backend/model/tệp đầu vào và worker phải ở trong VM. Mở **http://127.0.0.1:8000 trong trình duyệt VM**. Browser trong VM không gửi mẫu về backend còn ở host. Localhost luôn trỏ về môi trường của browser.

Host có thể ghi hình **cửa sổ VMware** theo [docs/demo-video.md](docs/demo-video.md), không cần thực thi mẫu. VM không bảo đảm an toàn tuyệt đối. Không tự tắt antivirus hoặc yêu cầu thay đổi execution policy/quyền Administrator.

History ở host không thành kết quả mới của VM. Nếu chuyển báo cáo cũ để trình bày, giữ provenance và ghi rõ nơi/thời điểm đã phân tích. Các gói mặc định không chuyển history.

## Bắt đầu nghiên cứu khi đã có dữ liệu riêng

Toàn bộ CLI có `--help`, xem [docs/research.md](docs/research.md). Không có đường dẫn tải mẫu trong script. Ví dụ dưới đây là đường dẫn do bạn **tự thay thế**, không phải thư mục/mẫu được sản phẩm cung cấp.

1. Trong VM, khai báo `vm-isolated`, audit Dike bằng CSV `hash,malice`, lọc PE hợp lệ và khử trùng.
2. Extract ra `.npz` ngoài dự án, tạo split; train `--algorithm both`.
   Nếu đã có đặc trưng Dike thật, dùng `import-dike-features` với JSONL và provenance/schema/label policy để tạo artifact, không cần PE gốc; xem [quy trình nghiên cứu](docs/research.md).
3. Đọc validation/TPE, chạy global SHAP, ablation, reduce. Chốt model/mask/threshold.
4. Chuẩn hóa raw/vector EMBER2024 riêng, khử hash với toàn bộ Dike; đánh giá holdout và EMBER độc lập bằng model đã chốt.
5. `check-model`, đặt artifact/schema đúng `PELAB_MODEL_DIR`, khởi động lại backend để làm mới schema/extractor; registry quét model khi đọc API.

```powershell
.\.venv\Scripts\python.exe -m research.cli show-config
.\.venv\Scripts\python.exe -m research.cli inspect-schema --layout-output .\configs\thrember-default-layout.json
.\.venv\Scripts\python.exe -m research.cli audit-dike --help
.\.venv\Scripts\python.exe -m research.cli train --help
```

Không đưa SHA-256/tên/đường dẫn/nhãn vào vector. Không dùng EMBER để chọn đặc trưng, background selection, Optuna, calibration hoặc chọn threshold. Điểm chưa calibration được hiển thị đúng là score.

## Lỗi thường gặp

| Mã/tình huống | Cách xử lý |
|---|---|
| MODEL_NOT_READY | Chưa có model hoặc artifact không hợp lệ; xem registry và `check-model` |
| EXTRACTOR_NOT_READY | Cài profile dev/runtime theo locks; chạy inspect-schema; backend vẫn mở web |
| SCHEMA_MISMATCH | So sánh commit, versions, schema hash và mask; không chèn/cắt vector |
| INVALID_PE | MZ/offset/chữ ký/headers/sections không hợp lệ; không thử chạy tệp |
| FILE_TOO_LARGE | Chọn tệp trong giới hạn hoặc quản trị cấu hình có chủ đích |
| ANALYSIS_TIMEOUT | Worker đã bị kết thúc; tệp tạm dọn; tăng timeout có cân nhắc trong VM |
| EXPLANATION_FAILED | Prediction có thể còn; không có chart SHAP thay thế |
| QUEUE_FULL | Chờ tác vụ đang chạy; số slot có giới hạn |
| Cổng 8000/5173 bận | Dừng dịch vụ của phiên trước bằng Ctrl+C; không mở bind Internet |
| VM không thấy web | Chạy backend và browser **cùng VM**; không dùng localhost host |
| numpy/shap wheel không khớp | Tạo Python 3.11 x64 mới, dùng locks; không copy venv |
| BLOCKED_ENVIRONMENT | Đặt PELAB_PYTHON đúng 3.11 x64; giữ venv cũ và chọn PELAB_VENV mới; xem windows-python.md |
| Schema đã tồn tại khác hash | Không ghi đè tự động. Kiểm tra source/versions/model rồi mới chủ động inspect-schema --replace |
| npm.ps1 bị chặn | Dùng npm.cmd hoặc các script .cmd từ PowerShell |

Tham khảo thêm [schema](docs/schema.md), [threat model](docs/threat-model.md), [tái lập](docs/reproducibility.md), [ma trận nghiệm thu](docs/requirements-matrix.md), [kế hoạch 10 tuần](docs/ten-weeks.md) và [nguồn](docs/references.md).
