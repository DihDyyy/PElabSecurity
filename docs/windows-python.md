# Python 3.11, nghiệm thu Windows và wheelhouse

Target giữ nguyên **CPython 3.11 x64 trên Windows**, không nâng hàng loạt pins để ép stack ML vào 3.14. Trạng thái blocked trước đây đã được thay thế: người dùng thiết lập Python **3.11.9 x64** và `.venv311`; lượt mới trong Codex cũng trực tiếp chạy được interpreter này, khớp locks/native imports/pip check và hai bài TreeSHAP. Xem [validation.md](validation.md) để phân biệt bằng chứng người dùng, lượt mới và lịch sử. Lượt mới tái dùng venv, không phải cài sạch lại hoặc VMware.

## Cài/chọn interpreter

Dùng [nguồn Python chính thức cho Windows](https://www.python.org/downloads/windows/) và [hướng dẫn Python 3.11](https://docs.python.org/3.11/using/windows.html). Chọn 3.11 x64 có pip/venv, cài cho tài khoản hiện tại. Không chọn 32-bit/ARM64 cho bộ khóa Windows x64 này. Không cần thêm PATH toàn hệ thống, Administrator hoặc đổi execution policy. Không dùng bản embeddable như một venv phát triển. Giữ interpreter nền tại vị trí đã cài; venv không tự mang toàn bộ interpreter đi máy khác.

Kiểm tra đúng interpreter trước khi cài (đường dẫn ví dụ phải thay bằng vị trí thật):

```powershell
py -0p
py -3.11 -c "import sys,struct; print(sys.version); print(struct.calcsize('P')*8)"
# Hoặc chọn đường dẫn cụ thể nếu launcher không nhận:
$env:PELAB_PYTHON='C:\Tools\Python311\python.exe'
$env:PELAB_VENV='.venv-311'
.\scripts\setup.cmd dev
```

CMD tương ứng:

```bat
set "PELAB_PYTHON=C:\Tools\Python311\python.exe"
set "PELAB_VENV=.venv-311"
scripts\setup.cmd dev
```

`PELAB_PYTHON` là interpreter bootstrap; `PELAB_VENV` là thư mục venv dùng bởi mọi wrapper. Hai biến này phải đặt trong **terminal**, trước khi wrapper chạy; `.cmd` không đọc chúng từ `.env`. `.env` dành cho cấu hình ứng dụng như `PELAB_DATA_DIR`. Mở terminal mới cần đặt lại biến nếu không dùng mặc định `.venv`. Không đưa đường dẫn cá nhân vào gói xuất.

Với repository đã nghiệm thu hiện tại, dùng `$env:PELAB_VENV='.venv311'` trước `start-backend.cmd`, `start-frontend.cmd`, `start-demo.cmd`, preflight/acceptance/export ở mỗi terminal mới. `PELAB_PYTHON` chỉ cần khi chọn/tạo môi trường; venv đã có được wrapper probe trực tiếp. Không cài lại runtime chỉ vì report lịch sử từng bị chặn.

Setup kiểm tra 3.11/64-bit trước khi tạo venv. Venv có sẵn phải chạy được, đúng phiên bản, có `pyvenv.cfg`, `include-system-site-packages = false`. Khi sai, chọn thư mục mới bằng `PELAB_VENV` hoặc `--venv`; script **không xóa môi trường cũ**. Tùy chọn `--venv` chỉ áp dụng lượt setup; đặt `PELAB_VENV` cùng giá trị cho các script sau. `setup.ps1` có `-Venv`, `-Wheelhouse`, `-SkipFrontend`, `-ReplaceSchema`; nếu policy chặn `.ps1`, dùng `.cmd` từ PowerShell.

Profile dev cài build tooling + research/web locks + thrember từ commit đã ghim; `pip check`, inspect-schema và preflight chạy trước npm ci. Profile runtime cài inference/web + extractor, không cần Node hoặc Optuna. Profile web chỉ dùng chức năng trống, không đủ ML. Log riêng nằm trong `artifacts/acceptance/<run>/`; receipt `pelab-install.json` nằm trong venv. `fresh_venv=false` nghĩa tái dùng venv, không được gọi là đã cài sạch.

## Lượt nghiệm thu không cần PE

Nhánh mới dành riêng cho mục tiêu Python/ML: xem [ml-environment.md](ml-environment.md). Nếu đã có Install Manager, `scripts\install-python311.cmd`; đặt `PELAB_VENV=.venv311`, chạy `scripts\setup.cmd dev --ml-only`, rồi `scripts\verify-ml.cmd --regression`. Bootstrap nhận diện manager bằng `pymanager` riêng, không gọi `py install` của launcher cũ; chỉ truy vấn runtime đã cài khi chọn interpreter. Nhánh kiểm tra riêng không yêu cầu source thrember/schema runtime/npm trước hai bài RAM. Các `.cmd` giữ CRLF để CMD đọc đúng UTF-8 và mã thoát; không dùng exit code 0 hoặc 0 bài/skipped làm bằng chứng native đã đạt.

Khi không có manager/winget, dùng `scripts\install-python311.cmd --installer "đường dẫn full CPython 3.11 x64 EXE đã tải từ python.org" --target "thư mục runtime mới ngoài repository"`. Không chạy lại lệnh của công cụ chưa cài. Nhánh này kiểm tra chữ ký PSF, không sửa PATH, giữ môi trường cũ; có thể dùng `--check-only` trước khi cài. Wheelhouse profile `ml` chỉ phục vụ hai bài RAM, không cần thrember; dùng `setup.cmd dev --ml-only --wheelhouse "đường dẫn wheelhouse"`. Chi tiết tham số, MSIX/alias và kiểm tra closure/ABI nằm trong hướng dẫn ML liên kết ở trên. Bộ cài và wheelhouse phải do người vận hành chuẩn bị, nằm ngoài gói source/runtime.

Từ source package, dùng venv đã setup và dừng dịch vụ do bạn đang chạy ở cổng 8000/5173 trước khi smoke:

```powershell
.\scripts\preflight.cmd --profile dev
.\scripts\acceptance.cmd
.\scripts\build.cmd
.\scripts\export-source.cmd
.\scripts\export-runtime.cmd
.\scripts\acceptance.cmd --runtime-package .\release\pe-insight-lab-runtime.zip
```

`preflight` ghi phiên bản thực tế so với pins, pip check, import native libraries trong process riêng, schema/hash/model registry và frontend build. Hai model nhỏ LightGBM/CatBoost được fit **chỉ trong RAM**, kiểm tra mapping lớp, shape/finite/base, raw log-odds additivity, score–margin và năm nhóm/zero denominator. Không save model, đăng ký model test hoặc đo chất lượng phát hiện PE.

`acceptance` chạy non-ML pytest, mỗi test ML có tên dưới đây, frontend tests/build và HTTP/proxy. Nó dùng preflight `--skip-ml` để tránh fit RAM hai lần trong cùng lượt. Gói runtime thiếu frontend source/tests nên dùng `scripts\acceptance.cmd --profile runtime --skip-frontend`; phần backend suite ghi `not_run`, còn RAM ML và API/SPA vẫn kiểm tra khi đủ dependencies.

Chạy riêng hai test nếu cần chẩn đoán (venv mặc định):

```powershell
.\.venv\Scripts\python.exe -m pytest "tests/test_extraction_and_shap.py::test_real_small_tree_shap_in_ram_only[lightgbm]" -q
.\.venv\Scripts\python.exe -m pytest "tests/test_extraction_and_shap.py::test_real_small_tree_shap_in_ram_only[catboost]" -q
```

Nếu chọn `.venv-311`, thay đường dẫn interpreter tương ứng. Test ML không còn tự skip khi thiếu thư viện: thiếu môi trường phải được báo, không tính là đạt. `acceptance --software-only` chỉ dành kiểm tra phần mềm độc lập khi môi trường target bị chặn; hai mục ML ghi **blocked**. Đây không phải nghiệm thu đầy đủ stack. JUnit, frontend JSON, HTTP JSON và log nằm bên cạnh `status.json`. Exit 0 của software-only không có nghĩa nghiên cứu/ML/VM đã đạt; phải đọc từng mục. Tham số `--skip-http`, `--skip-frontend` luôn ghi chưa chạy.

Không có PE, dataset, model hoặc VMware thì các mục tương ứng giữ `PE_INPUT_REQUIRED`, `DATA_REQUIRED`, `MODEL_REQUIRED`, `VMWARE_NOT_RUN`. Lệnh nghiệm thu không tự tìm chúng hoặc tự huấn luyện nghiên cứu. Sau khi chạy các lệnh nghiên cứu riêng, lưu run/artifact gốc làm bằng chứng thay vì chỉnh trạng thái thủ công cho xanh.

## Wheelhouse offline tùy chọn cho VM

Chuẩn bị trên **Windows x64 / Python 3.11**, bằng venv dev đã setup thành công, khi còn mạng và chưa xử lý mẫu nguy hiểm. Wheelhouse để **ngoài repository**; chọn thư mục rỗng mới. Đây là thư viện chính thức có thể chứa DLL native, khác với PE mẫu dùng phân tích. Không đưa wheelhouse/venv/cache vào source hoặc runtime ZIP.

```powershell
.\scripts\wheelhouse.cmd prepare --profile runtime --directory "D:\PELabOffline\wheels-311"
.\scripts\wheelhouse.cmd verify --profile runtime --directory "D:\PELabOffline\wheels-311"
```

Script dùng `pip wheel --only-binary=:all:` cho các pins, build wheel thrember riêng từ archive commit chính thức với build tooling đã khóa. Nó không chạy downloader dataset/model. `wheelhouse-manifest.json` chứa danh sách gói/phiên bản/file/SHA-256, OS/kiến trúc/Python, checksum tất cả locks và provenance/checksum `features.py`. Giữ manifest để đối chiếu, không sửa để cho qua. Không dùng wheel Linux, ARM64 hoặc CPython 3.14 cho VM này. [Tài liệu pip wheel](https://pip.pypa.io/en/stable/cli/pip_wheel/) giải thích định dạng wheel và build.

Chép runtime ZIP, wheelhouse và interpreter cài đặt riêng đã được người vận hành chuẩn bị vào VM sạch. Trong VM, tạo **venv mới** và cài không dùng mạng:

```powershell
$env:PELAB_PYTHON='C:\Tools\Python311\python.exe'
$env:PELAB_VENV='.venv'
.\scripts\setup.cmd runtime --wheelhouse "D:\PELabOffline\wheels-311"
Copy-Item .env.example .env
# Sửa .env: PELAB_MODE=demo, PELAB_ENVIRONMENT=vm-isolated,
# PELAB_DATA_DIR/PELAB_MODEL_DIR là đường dẫn riêng trong VM.
.\scripts\preflight.cmd --profile runtime
.\scripts\acceptance.cmd --profile runtime --skip-frontend
.\scripts\start-demo.cmd
```

Installer xác minh nền tảng/lock/checksum trước, cài `--no-index --no-deps --require-hashes`, rồi pip check, inspect-schema và preflight. Provenance wheel thrember được lưu ở sidecar `pelab-source.json`; không giả `direct_url.json` là đã tải HTTP khi thực tế cài wheel local. Adapter xác minh commit và checksum source trước khi nạp lớp chính thức. Không chuyển thư mục venv của host. Với source muốn npm ci offline còn cần npm cache chuẩn bị riêng; runtime đã có build nên không cần Node/npm cache.

Nếu schema có sẵn khác hash, setup dừng và giữ file. Chỉ dùng `--replace-schema` sau khi kiểm tra thay đổi source/versions và model. Chuyển cùng một release/locks/schema sang VM không thay hash vì đường dẫn không nằm trong schema; đổi mã adapter/schema builder là thay implementation, cần kiểm tra artifact tương thích, không sửa hash thủ công.

Sau cài đặt/kiểm tra offline, tạo snapshot sạch và cô lập như [vmware.md](vmware.md), rồi mới đưa mẫu riêng vào VM. Browser/backend/model/parser cùng ở VM; mở `http://127.0.0.1:8000` trong VM. Lượt bàn giao chưa thực hiện chuẩn bị/cài wheelhouse đầy đủ hoặc chạy VMware, vì target interpreter/mạng/VM không có bằng chứng sẵn sàng.
