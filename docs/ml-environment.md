# Thiết lập Python 3.11 và nghiệm thu TreeSHAP trong RAM

Mục tiêu của nhánh này là chạy thật hai backend LightGBM/CatBoost + TreeSHAP bằng số xác định trong RAM. Hai bài RAM gốc không cần PE, dataset, schema runtime, model registry hoặc VMware và không lưu model. Kiểm tra native bổ sung chỉ lưu fixture trong vùng tạm; không dùng các kết quả này làm bằng chứng chất lượng phát hiện mã độc.

**Đã gỡ chặn môi trường**: người dùng chạy thành công setup/verify/acceptance trên Python **3.11.9 x64**, `.venv311`; lượt Codex mới cũng probe và chạy trực tiếp venv này. NumPy 2.2.6, pefile 2024.8.26, LightGBM 4.6.0, CatBoost 1.2.8, SHAP 0.48.0 khớp locks. Hai bài TreeSHAP đều passed với JUnit thực, không skipped; chi tiết tại [validation.md](validation.md). Các mô tả blocked bên dưới chỉ là lịch sử hoặc nhánh xử lý khi thiết lập trên máy mới. Không cần tải/cài lại Python trên máy đang có venv hợp lệ.

## Chọn hoặc cài interpreter

Chạy từ root bằng CMD/PowerShell:

```powershell
py -0p
py -3.11 --version
```

Nếu đã có executable 3.11 x64, dùng trực tiếp:

```powershell
$env:PELAB_PYTHON='C:\Tools\Python311\python.exe'
$env:PELAB_VENV='.venv311'
.\scripts\setup.cmd dev --ml-only
```

Đường dẫn là ví dụ cần thay bằng máy thực. Không ghi đè/xóa venv 3.14. Wrapper kiểm tra version/bits/cấu hình venv trước cài. `.venv311` là môi trường riêng; các wrapper còn lại đọc cùng biến `PELAB_VENV`. Hai biến bootstrap đặt trong terminal, không trong `.env` ứng dụng.

Nếu Python Install Manager đã có, dùng [CLI chính thức](https://docs.python.org/3/using/windows.html#python-install-manager):

```powershell
pymanager install 3.11
pymanager exec -V:3.11 --version
pymanager exec -V:3.11 -c "import sys; print(sys.executable)"
```

Hoặc `scripts\install-python311.cmd` chạy install và kiểm tra 3.11/64-bit. Nếu manager chưa có, lấy từ [python.org](https://www.python.org/downloads/), hoặc chọn interpreter đã cài. `py.exe` cũ không có subcommand install; không giả định `py install` là manager. Bootstrap mới dùng `pymanager list --format=exe --one 3.11` để chỉ đọc runtime đã cài; không dùng exec tự tải khi chỉ kiểm tra. Không gỡ 3.14, thay PATH toàn hệ thống, dùng Administrator, đổi execution policy hoặc tắt antivirus.

## Cài đúng locks, tách ML khỏi extractor

### Không có manager/winget: dùng installer cục bộ

`install-python311.cmd` nay nhận các tham số thực: `--python`, `--manager`, `--installer`, `--sha256`, `--target`, `--check-only`, `--output`. Script có thể dùng Python 3.14 hiện có để chạy **stdlib thiết lập**, rồi xác minh executable 3.11 riêng; phần cài venv/pip/ML vẫn chỉ chạy bằng 3.11. Nếu không có bất kỳ Python nào để chạy công cụ, dùng full installer trực tiếp từ [python.org](https://www.python.org/downloads/windows/) cho tài khoản hiện tại; không yêu cầu cài một công cụ quản lý chưa tồn tại.

```powershell
# Tệp ngoài repository, do bạn tải từ python.org; tên/path dưới đây chỉ là ví dụ.
.\scripts\install-python311.cmd --installer "D:\PELabSetup\python-3.11.9-amd64.exe" --target "D:\PELabTools\Python311"
if ($LASTEXITCODE -ne 0) { throw 'Runtime chưa được xác minh; dừng trước setup.' }
$env:PELAB_PYTHON='D:\PELabTools\Python311\python.exe'
$env:PELAB_VENV='.venv311'
.\scripts\setup.cmd dev --ml-only --wheelhouse "D:\PELabSetup\wheels-311"
.\scripts\verify-ml.cmd --regression
```

EXE phải là **full installer 3.11 x64**, không phải embeddable. Kiểm tra chữ ký Authenticode Windows `Valid`, chủ thể Python Software Foundation, product/version 3.11 và checksum nếu cung cấp `--sha256`. Nếu chữ ký không xác minh được thì dừng, không bỏ qua để cài. Installer chạy per-user, không thêm PATH, không sửa launcher/associations/shortcuts; target cũ không bị merge/xóa. Sau mã thoát installer, script **probe executable thật**: version, bits/platform, sys.executable, venv/ensurepip. Exit 0 từ installer mà thiếu executable vẫn bị chặn. Log cài đặt ở run; đây không phải chứng minh ML ready.

Script truyền `/norestart`, không tự khởi động lại Windows. Nếu installer yêu cầu restart (3010), JSON ghi `installer_reboot_requested=true` và executable vẫn phải qua probe. Tham số này được đối chiếu với [WiX Burn parser](https://github.com/wixtoolset/wix3/blob/develop/src/burn/engine/core.cpp) và cách xử lý restart của [CPython 3.11.9 installer](https://github.com/python/cpython/blob/v3.11.9/Tools/msi/bundle/bootstrap/PythonBootstrapperApplication.cpp); chưa có bộ cài được cung cấp để kiểm thử cài runtime thật trong lượt này.

`--check-only` chỉ kiểm tra, không cài/tải: nếu chỉ có installer hợp lệ thì `installer_input=passed`, `python311_runtime=blocked` và `ml_ready=false`. Có thể thêm `--output` lưu JSON. Không cung cấp bộ cài cục bộ giả hoặc đưa bộ cài vào source/runtime ZIP.

### MSIX và alias manager bị lỗi

MSIX đơn từ python.org phải có `AppxManifest.xml` nhận diện `PythonSoftwareFoundation.PythonManager`, publisher PSF, x64/neutral và **`--sha256` đối chiếu nguồn chính thức**. Script dùng `Add-AppxPackage -Path` với kiểm tra chữ ký của Windows; không thêm chứng chỉ tự ký, không `AllowUnsigned`, không đổi execution policy. `--check-only` chưa xác minh việc cài Windows thành công.

```powershell
.\scripts\install-python311.cmd --installer "D:\PELabSetup\python-manager.msix" --sha256 "THAY_BANG_64_KY_TU_SHA256_DA_DOI_CHIEU"
```

Manager MSIX **không phải runtime 3.11**: sau cài manager còn cần cài runtime qua mạng/cache được phép. Muốn hoàn toàn offline, ưu tiên full CPython EXE hoặc executable full 3.11 đã được chuẩn bị. Nếu máy không có Python control, có thể dùng trực tiếp `Add-AppxPackage -Path "đường dẫn MSIX chính thức"` trong PowerShell, rồi kiểm tra gói/executable trước khi gọi manager. Nếu chính sách chặn, giữ nguyên blocked, không vượt chặn.

Resolver không chỉ tìm alias PATH: nó đọc riêng đăng ký gói manager của tài khoản hiện tại, chỉ dùng `pymanager.exe` **thực sự tồn tại** trong InstallLocation; gọi list để tìm runtime rồi probe runtime. Có thể cấu hình executable rõ ràng bằng `--manager` hoặc `PELAB_PYMANAGER`. Không hardcode thư mục WindowsApps. `PELAB_PYTHON` sai hoặc khác 3.11 là lỗi, không âm thầm chuyển sang interpreter khác.

### Cấu hình đầu vào thiết lập

| Biến | Tương đương/ý nghĩa |
|---|---|
| PELAB_PYTHON | `--python`, full executable 3.11 x64 đã có |
| PELAB_PYMANAGER | `--manager`, manager executable cài/đăng ký đã được xác minh |
| PELAB_PYTHON_INSTALLER | `--installer`, tệp EXE/MSIX cục bộ ngoài repository |
| PELAB_INSTALLER_SHA256 | `--sha256`, digest 64 hex từ nguồn chính thức; bắt buộc với MSIX |
| PELAB_PYTHON_TARGET | `--target`, thư mục runtime mới ngoài repository, không phải venv |
| PELAB_SETUP_PYTHON | Python có sẵn chỉ chạy công cụ stdlib khi launcher/alias control không hoạt động |
| PELAB_VENV | Thư mục venv ứng dụng, ví dụ `.venv311`; các wrapper dùng cùng biến |

Các biến này đặt trong terminal, không dùng `.env` ứng dụng để bootstrap. Không đặt đường dẫn riêng vào source phát hành. Một interpreter hiện có hợp lệ được dùng ngay, bỏ bước cài mới. Hiện chưa có các đầu vào offline được cung cấp/cấu hình cho lượt thực thi này.

### Wheelhouse cho ML, kiểm tra trước khi cài

Trên Windows x64/Python 3.11 đã setup ML thành công và được phép có mạng:

```powershell
.\scripts\wheelhouse.cmd prepare --profile ml --directory "D:\PELabSetup\wheels-311"
```

Profile `ml` dùng **requirements-dev.lock hiện có**, không đổi pin và không yêu cầu wheel thrember. Thư mục gồm `wheelhouse-manifest.json` + mọi `.whl` theo manifest; không mang cache, dataset/model hoặc venv. Wheelhouse `runtime/dev` có thrember/provenance vẫn dành cho extractor/demo đầy đủ; không gọi wheelhouse ML là đã đủ extractor.

Có thể kiểm tra tĩnh khi chưa có 3.11 bằng Python hiện có:

```powershell
python -m scripts.wheelhouse verify --profile ml --directory "D:\PELabSetup\wheels-311" --metadata-only
```

Đây chỉ kiểm tra metadata/checksum/closure/tags cho target khai báo Windows x64/3.11, **không import native và không chứng minh cài xong**. Verifier đối chiếu tất cả locks/checksums, filename/version, CPython ABI/platform tags, Requires-Python, Requires-Dist cùng marker/extras bắc cầu. Nó liệt kê toàn bộ pin/dependency thiếu hoặc không tương thích trước khi pip chạy. Setup offline dùng pip trong venv với `--no-index --no-deps --require-hashes`; native imports và hai bài TreeSHAP vẫn phải chạy sau đó.

```powershell
$env:PELAB_VENV='.venv311'
.\scripts\setup.cmd dev --ml-only
.\scripts\verify-ml.cmd --regression
```

Setup dùng executable 3.11 đã chọn, tạo venv với `include-system-site-packages=false`, cài requirements-build.lock + requirements-dev.lock và closure hiện có, chạy pip check. Không sửa pins. Nhánh này bỏ source thrember, inspect-schema và npm vì không cần chúng cho số trong RAM. Thành công ML-only không có nghĩa extractor/schema/frontend đã cài đầy đủ; receipt ghi `ml_only=true`, `extractor_schema_verified=false`. Muốn web/extractor đầy đủ, chạy `setup.cmd dev` cùng venv sau đó.

Native gate kiểm tra phiên bản thực so với pins hiện có, gồm NumPy 2.2.6, pefile 2024.8.26, LightGBM 4.6.0, CatBoost 1.2.8, SHAP 0.48.0, sklearn/SciPy/pandas/Numba/LLVM và các thư viện ảnh hưởng kiểm thử. Import trong process riêng ghi executable, phiên bản module và vị trí module đã nạp. Chưa có 3.11 hoặc mới cài một phần thì ghi blocked, không báo ML ready. `pip check` lỗi không được bỏ qua.

Hai node ID thật được chạy riêng, không dùng bộ lọc loại ML:

```powershell
.\.venv311\Scripts\python.exe -m pytest "tests/test_extraction_and_shap.py::test_real_small_tree_shap_in_ram_only[lightgbm]" -q
.\.venv311\Scripts\python.exe -m pytest "tests/test_extraction_and_shap.py::test_real_small_tree_shap_in_ram_only[catboost]" -q
```

`verify-ml.cmd` tự chạy đúng các node này, yêu cầu JUnit mỗi bài thực sự có 1 test, 0 failure/error/skipped. Không cố định tổng số bài backend. Nó bỏ PYTEST_ADDOPTS/PYTHONOPTIMIZE của process con và tắt autoload plugin ngoài để tránh filter vô tình hoặc tắt assertion. Không thay assertion/model/explainer để cho qua. Một backend sai version không tự biến bài còn lại thành passed; kết quả được ghi riêng. `preflight.cmd --ml-only` cũng gọi nhánh này.

Nội dung kiểm tra có sẵn ở `research/ml_checks.py`: fit CPU seed cố định, lớp 0/1 và lớp mã độc 1, shape/finite, base value, raw log-odds additivity, sigmoid(raw) so với score, tổng nhóm có hướng, tổng trị tuyệt đối local/global, tỷ trọng và mẫu số 0. Group map 10 chiều trong RAM là hợp đồng kiểm thử, không thay schema nghiên cứu **2269 chiều**. Không có model test trong models/ hoặc gói release.

`--regression` chỉ sau khi hai bài đạt mới chạy `pytest` toàn bộ backend, không `-m "not ml"`. Khi ML bị chặn, lượt hồi quy độc lập bằng interpreter hiện có phải ghi riêng môi trường và các bài deselected, không gọi là nghiệm thu đầy đủ stack.

## Bằng chứng và mã thoát

`artifacts/acceptance/<run>/status.json`, `native-<backend>.log`, `ml_<backend>.log`, JUnit và `backend-full.xml` khi thực sự đã chạy. Có `--output` để xuất bản JSON khác; log vẫn giữ run riêng. Exit 0=hai backend đạt (và regression nếu yêu cầu), 2=kiểm tra thực thất bại, 3=chưa đủ môi trường. Runtime package không có tests có thể gọi function RAM với dev dependencies; trạng thái ghi ML_RAM_FUNCTION, không bịa số pytest.

Run trước `20261031T110244Z-c662c7` ngày 31-10-2026: môi trường thực thi chỉ tìm thấy 3.14 trong launcher/phạm vi cấu hình được kiểm tra. Manager không có trên PATH/alias liên quan; py -3.11 trả 103, uv offline không tìm 3.11. Tải một lần installer runtime chính thức từ python.org thất bại curl 7 “Bad access”; kênh Node trả connect EACCES. Đây là bằng chứng lịch sử, không phải một lần tải mới.

Run lịch sử `20261031T143028Z-883789` khi đó chưa có 3.11, chỉ đạt hồi quy độc lập 62 passed/2 deselected bằng observer 3.14. **Trạng thái này đã được thay thế**, giữ nguyên log cũ. Người dùng chạy setup ML `20261031T153147Z-75f65a`, verify/regression `20261031T153521Z-e61d52` (JUnit backend đầy đủ 64 tests, 0 fail/error/skip), setup đầy đủ `20261031T153617Z-27ed28`, acceptance `20261031T153729Z-f8453a` (backend 62, mỗi bài ML 1, frontend 8). Đây là số đọc từ JUnit/JSON, không cộng số của report cũ để suy ra kết quả.

Lượt Codex mới `20261031T155500Z-4b2325` tái dùng venv người dùng, có log/JUnit riêng: acceptance cuối, schema runtime, runner và native roundtrip. Thêm test `tests/test_native_roundtrip.py` cho mỗi backend: save/load native trong tmp, checksum/version/schema/mask, dự đoán trước/sau và TreeSHAP raw additivity với cùng tolerance. Provenance `SOFTWARE_TEST_ONLY` bị registry từ chối; model fixture không vào thư mục ứng dụng/release. Hai test RAM gốc vẫn không lưu model.

Runner chung nay stream stdout/stderr qua một pipe gộp và reader thread, decode UTF-8/newline từng chunk, đồng thời flush log/console; thông báo bắt đầu/kết thúc và heartbeat **12 giây** khi im lặng. `*.command.json` phân biệt exit code, timed_out, cancelled và process_exit_code. Timeout/hủy dọn đúng Windows Job Object của command; Ctrl+C truyền KeyboardInterrupt sau ghi bằng chứng. Test cancellation tiêm KeyboardInterrupt vào vòng đợi với process/descendant thật, không nhận là đã thử phím vật lý trong mọi terminal Windows. Không có phần trăm tiến độ giả hoặc kill theo tên Python/Node.

Nếu mạng lab bị chặn, chuẩn bị interpreter qua [offline index của Install Manager](https://docs.python.org/3/using/windows.html#offline-installs) và wheelhouse đúng Windows x64/3.11 trên máy được phép có mạng. Chỉ chuyển thư viện/runtime, không chuyển venv host. Hướng dẫn wheelhouse ở [windows-python.md](windows-python.md). PE thật, DikeDataset training, EMBER2024 và VMware giữ trạng thái chưa kiểm chứng cho tới khi có bằng chứng riêng.
