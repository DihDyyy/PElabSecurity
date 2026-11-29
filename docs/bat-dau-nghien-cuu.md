# Bắt đầu từ VMware, sau đó chuẩn bị dữ liệu và chạy nghiên cứu

Hướng dẫn này dùng các script/CLI đã có. Không tải dữ liệu tự động, không thay model RAM vào ứng dụng. Thực hiện theo từng chặng; dừng tại bước chưa đủ đầu vào, không đổi trạng thái thành passed bằng tay.

## 1. Trạng thái hiện tại và việc làm đầu tiên

Trong phạm vi kiểm tra trên host, đã tìm được VMware Workstation **17.6.4 build 24832109**; `vmrun list` trả **Total running VMs: 0**. Không quét ổ đĩa để tìm file `.vmx`, nên chưa biết đã có VM tắt hay chưa. Truy vấn CPU/RAM qua CIM trong Codex bị Access denied; chưa xác nhận VT-x/AMD-V, tổng RAM hoặc tài nguyên có thể cấp cho VM. Đây không phải bằng chứng máy không hỗ trợ ảo hóa.

1. Mở VMware Workstation đang cài. Trong Library, kiểm tra có VM **Windows 11 x64** hay chưa. Nếu có, ghi tên VM, trạng thái tắt/đang chạy và phiên bản Windows bên trong; chưa đưa mẫu vào.
2. Mở Task Manager của host → Performance → CPU để xem Virtualization. Xem Memory để biết RAM tổng/còn trống. Nếu không rõ hoặc VMware báo lỗi, giữ nguyên thông báo; không tự tắt Hyper-V/VBS/antivirus hoặc đổi BIOS chỉ để thử.
3. Nếu chưa có VM, lấy ISO Windows 11 x64 từ [Microsoft](https://www.microsoft.com/software-download/windows11), dùng giấy phép phù hợp, tạo VM tại vị trí do bạn chọn **ngoài repository**. Chọn ISO cho guest, không chạy Installation Assistant để thay Windows của host.
4. Với Workstation Pro, dùng UEFI/Secure Boot và vTPM theo [Broadcom KB 315650](https://knowledge.broadcom.com/external/article/315650). Khi wizard yêu cầu encryption phục vụ TPM, giữ mật khẩu theo chính sách của bạn. Không áp dụng nhánh bypass registry của bài KB trong quy trình này.
5. Tài nguyên khởi đầu có thể cân nhắc 4 vCPU và 8 GB RAM **nếu host còn đủ tài nguyên**; tăng RAM/đĩa theo lượng dữ liệu thực tế. Đây là gợi ý vận hành, chưa phải cấu hình đo trên máy của bạn. Không bật nested virtualization chỉ vì pipeline này dùng ML; nghiên cứu ưu tiên CPU, không cần GPU.

Kết quả cần có ở chặng này: mở được Windows x64 trong VM, biết RAM/vCPU/đĩa đã cấp và chụp lại cấu hình không có dữ liệu riêng. Hiện chưa có bằng chứng này: **VMWARE_NOT_RUN**.

## 2. Chuyển gói sạch trước khi có mẫu

Gói **runtime** có frontend build và cả module nghiên cứu; dùng được cho demo và nghiên cứu Python. Gói **source** dùng khi cần sửa code/kiểm thử đầy đủ trong VM. Giữ cùng release/locks/schema. Không chép `.venv311`, node_modules, `.env`, history/SQLite hoặc mẫu từ host.

- Chép ZIP sạch vào VM khi chưa có mẫu; đối chiếu SHA-256 với `release/SHA256SUMS.txt` của đúng lần xuất gói. Không dùng checksum trong report cũ cho ZIP mới.
- Giải nén vào thư mục có quyền ghi trong VM. Thư mục VM, dữ liệu và model đều do bạn chọn; không dùng đường dẫn tài khoản AD của host làm mặc định trong guest.
- Cài Python **3.11 x64** đầy đủ có pip/venv trong VM bằng nguồn chính thức. Không cần cài lại Python trên host đã nghiệm thu. Cài thư viện khi VM sạch còn được phép có mạng, trước khi đưa mẫu vào.

## 3. Tạo môi trường nghiên cứu mới trong VM

Các đường dẫn sau được nhập từ thứ đã có, không phải đường dẫn do ứng dụng tự giả định. Chạy **trong PowerShell của VM**:

```powershell
$project = (Resolve-Path -LiteralPath (Read-Host 'Thư mục dự án đã giải nén trong VM')).Path
Set-Location -LiteralPath $project
if (-not (Test-Path -LiteralPath '.\scripts\setup.cmd')) { throw 'Sai thư mục dự án' }
$env:PELAB_PYTHON = (Resolve-Path -LiteralPath (Read-Host 'Đường dẫn python.exe 3.11 x64 đã cài trong VM')).Path
& $env:PELAB_PYTHON -I -c "import sys,struct; assert sys.version_info[:2]==(3,11); assert struct.calcsize('P')*8==64; print(sys.executable,sys.version)"
if ($LASTEXITCODE -ne 0) { throw 'Interpreter VM chưa đúng 3.11 x64' }
$env:PELAB_VENV = '.venv-research'
$env:PELAB_ENVIRONMENT = 'vm-isolated'
.\scripts\setup.cmd dev --skip-frontend
if ($LASTEXITCODE -ne 0) { throw 'Setup chưa đạt; đọc log được in trực tiếp' }
$py = (Resolve-Path -LiteralPath (Join-Path $env:PELAB_VENV 'Scripts\python.exe')).Path
.\scripts\preflight.cmd --profile dev
if ($LASTEXITCODE -ne 0) { throw 'Preflight chưa đạt' }
```

`dev --skip-frontend` cài đủ dependencies nghiên cứu/Optuna từ locks và thrember đã ghim, không chạy npm; hợp với runtime đã có frontend build. Profile `runtime` chỉ dành suy luận/demo, không cài toàn bộ phụ thuộc nghiên cứu. Không đổi pins khi gặp lỗi; lưu nguyên log/mã thoát để chẩn đoán. Runtime không có tests nên một số bước chạy hợp đồng RAM bằng function; không gọi đó là lượt pytest đầy đủ.

`PELAB_ENVIRONMENT=vm-isolated` là **khai báo**, không chứng minh đã cô lập VMware. Ở chặng cài sạch chưa có mẫu, có thể còn mạng để cài phụ thuộc.

### Nếu VM phải cài offline

Chuẩn bị wheelhouse **ngoài hai ZIP** bằng Windows x64/Python 3.11 có mạng được phép, từ venv đúng locks. Không thực hiện tải mẫu trong bước này:

```powershell
# Trên máy chuẩn bị thư viện có mạng; đứng ở root dự án đã setup.
$env:PELAB_VENV='.venv311'
$py = (Resolve-Path -LiteralPath (Join-Path $env:PELAB_VENV 'Scripts\python.exe')).Path
$wheelhouse = Read-Host 'Thư mục wheelhouse rỗng ngoài dự án do bạn chọn'
& $py -m scripts.wheelhouse prepare --directory $wheelhouse --profile dev
if ($LASTEXITCODE -ne 0) { throw 'Wheelhouse chưa hoàn tất' }
```

Chuyển wheelhouse và manifest riêng vào VM sạch. Thay lệnh setup ở trên bằng:

```powershell
$wheelhouse = (Resolve-Path -LiteralPath (Read-Host 'Wheelhouse đã chép vào VM')).Path
.\scripts\setup.cmd dev --skip-frontend --wheelhouse $wheelhouse
if ($LASTEXITCODE -ne 0) { throw 'Cài offline chưa đạt' }
```

Verifier hiện có kiểm tra locks, checksum, wheel tags Windows x64/CPython 3.11, Requires-Python và dependency closure trước pip; sau đó vẫn cần native imports/pip check/ML. Chuẩn bị/cài wheelhouse thật trong VM hiện **chưa thực thi**.

## 4. Tạo vùng nghiên cứu trống và mở demo sạch

Trong cùng terminal VM, chọn một đường dẫn **tuyệt đối ngoài project**. Lệnh chỉ tạo thư mục trống; không tạo dữ liệu hay model:

```powershell
$labRoot = Read-Host 'Thư mục nghiên cứu tuyệt đối ngoài dự án trong VM'
if (-not [IO.Path]::IsPathRooted($labRoot)) { throw 'Cần đường dẫn tuyệt đối' }
$labRoot = [IO.Path]::GetFullPath($labRoot).TrimEnd('\')
if ($labRoot -eq [IO.Path]::GetPathRoot($labRoot).TrimEnd('\')) { throw 'Chọn thư mục riêng, không dùng gốc ổ đĩa' }
if ($labRoot -eq $project -or $labRoot.StartsWith($project.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Dữ liệu phải ngoài dự án' }
if (Test-Path -LiteralPath $labRoot) {
    if (-not (Test-Path -LiteralPath $labRoot -PathType Container)) { throw 'Đường dẫn này là tệp' }
    if (Get-ChildItem -LiteralPath $labRoot -Force | Select-Object -First 1) { throw 'Chặng thiết lập sạch cần thư mục mới/rỗng; không xóa nội dung cũ' }
}
foreach ($name in @('state','models','derived','evidence','incoming')) {
    New-Item -ItemType Directory -Path (Join-Path $labRoot $name) -Force | Out-Null
}
$env:PELAB_DATA_DIR = Join-Path $labRoot 'state'
$env:PELAB_MODEL_DIR = Join-Path $labRoot 'models'
$evidence = Join-Path $labRoot 'evidence'
$derived = Join-Path $labRoot 'derived'
& $py -m research.cli inspect-schema --output '.\configs\pe_fusion5_v1.json' --layout-output (Join-Path $evidence 'thrember-default-layout.json')
if ($LASTEXITCODE -ne 0) { throw 'Schema không khớp; không tự dùng --replace' }
.\scripts\start-demo.cmd
```

Mở **http://127.0.0.1:8000 trong browser VM**. Trong terminal khác ở root VM, đặt lại `PELAB_VENV=.venv-research`, `PELAB_ENVIRONMENT=vm-isolated` và các data/model paths đã chọn; chạy `scripts\check-readiness.cmd`. Schema phải là `pe_fusion5_v1`, **2269 chiều**, hash **2866c02970e192c31ca03d8e45a537fb1bd116f1d48ab96648a4d2427b4349b8**. Model trống → inference_ready=false/MODEL_REQUIRED là đúng; không có nhãn mặc định. `--require-model` chưa thể đạt ở chặng này.

Nếu cần giữ cấu hình qua terminal mới, nhập các giá trị VM thực vào `.env` riêng theo `.env.example`; không chép cấu hình host. `PELAB_VENV`/`PELAB_PYTHON` vẫn là biến terminal. Dừng demo bằng Ctrl+C ở đúng terminal trước khi tạo snapshot. Lưu bằng chứng cài/preflight/readiness với thời điểm VM, che đường dẫn tài khoản trước khi chia sẻ.

## 5. Snapshot sạch, VM nhận dữ liệu và VM phân tích

1. Khi Windows/dependencies/web sạch đã kiểm tra, tạo snapshot sạch bằng VMware. Đây chưa phải snapshot nghiên cứu có mẫu.
2. Trước khi đưa dữ liệu nhị phân vào VM phân tích, tắt Shared Folders, Guest Isolation clipboard copy/paste và drag-and-drop. Ngắt adapter mạng của VM phân tích, kiểm tra không có route ra host/Internet. Không suy ra “đã cô lập” chỉ từ biến môi trường hoặc Host-only.
3. Để tải dữ liệu cần mạng, dùng **một VM nhận dữ liệu riêng**, không dùng host để tải mẫu. Trong VM nhận, thao tác browser thủ công trên nguồn chính thức, không mở/chạy file mẫu hoặc chạy các script thu mẫu kèm dataset. VM nhận dữ liệu có mạng không được mô tả là VM phân tích đã cô lập hoàn toàn.
4. Chuyển dataset từ VM nhận sang VM phân tích theo phương tiện/quy trình lab được bạn chấp thuận, ví dụ ổ dữ liệu ảo chỉ gắn vào từng VM một. Không tạo shared folder tới thư mục host để chứa mẫu. Không tự mount/copy/di chuyển mẫu bằng agent khi chưa có đường dẫn/quy trình được chỉ định.
5. Nếu hiện chỉ có một VM và chưa có cách nhận/chuyển dữ liệu phù hợp, dừng tại môi trường sạch. Có thể hoàn tất phần UI/schema trước; chưa cần mẫu để tiếp tục chặng này.

Không tắt antivirus hoặc chạy mẫu để “kiểm tra”. Nếu công cụ bảo vệ chặn/quarantine mẫu, ghi nhận số lượng thiếu thực tế hoặc chọn nguồn đặc trưng có provenance; không né chặn. VM/snapshot/process separation không bảo đảm an toàn tuyệt đối.

## 6. Người vận hành lấy dữ liệu từ nguồn chính thức trong VM nhận

Chưa có dữ liệu nào được tải bởi phiên chuẩn bị này. Các liên kết sau là tài liệu/điểm truy cập thủ công, không phải downloader của ứng dụng.

**DikeDataset:** mở [repository chính thức iosifache/DikeDataset](https://github.com/iosifache/DikeDataset) bằng browser VM nhận, đọc license/README, chọn revision và lấy bản dữ liệu do nhà cung cấp phát hành. Repo có mẫu PE/OLE lành tính và mã độc; bản tải phải ở ngoài project, trong VM. Không chạy `others/scripts/get_files.sh`. Ghi URL/revision thực tế, ngày nhận và SHA-256 archive bằng `Get-FileHash`. Sau khi chuyển sang VM phân tích đã cô lập, chỉ giải nén trong vùng nghiên cứu riêng. [Thư mục nhãn chính thức](https://github.com/iosifache/DikeDataset/tree/main/labels) có `benign.csv`, `malware.csv`; vẫn kiểm tra header hash/malice của bản thực nhận, không gán nhãn từ tên/thư mục.

**EMBER2024:** theo [README của bộ công cụ đã ghim](https://github.com/FutureComputing4AI/EMBER2024/blob/0ef753e81d98bf209f71b03cd331dfc190b5b54d/README.md), features/labels ở [joyce8/EMBER2024](https://huggingface.co/datasets/joyce8/EMBER2024/tree/main). Có các archive feature `Win32_test.zip`, `Win64_test.zip`, `Dot_Net_test.zip`; chọn PE test theo đề cương và tài nguyên, ghi revision/file/checksum thực tế. Không lấy pretrained benchmark models, APK/ELF/PDF hoặc tập Capa functions chứa bytes/disassembly. Kiểm tra danh sách thành viên rồi chỉ đưa raw JSONL/vector có provenance vào pipeline. Tên archive không chứng minh nội dung đã tương thích; không nạp pickle. Xem [dataset card chính thức](https://huggingface.co/datasets/joyce8/EMBER2024).

Không ghi con số mẫu đề cương vào kết quả. Nếu chỉ dùng một phần EMBER, ghi rõ subset/sampling/seed/class/type counts, không gọi là toàn bộ EMBER2024. Không dùng tập này để tuning/selection/calibration/threshold/background.

## 7. Kiểm tra nhãn, schema và chạy Dike trên VM phân tích

Chỉ chạy sau các chặng trên. Cùng terminal đã có `$py`, `$derived`, `$evidence`, các PELAB paths của VM. Các Read-Host yêu cầu đường dẫn thực đã chuẩn bị:

Đặt một hàm PowerShell mỏng để các công việc dài đi qua **runner hiện có**, có output/heartbeat 12 giây và timeout 24 giờ cho mỗi lệnh. Hàm không tự chạy nghiên cứu khi định nghĩa; không tải mẫu:

```powershell
function Invoke-PeLabResearch {
    param([Parameter(Mandatory=$true)][string[]]$CliArgs)
    $code = @'
import sys
from scripts.evidence import Run
run = Run()
print('Evidence: ' + str(run.directory), flush=True)
try:
    result = run.command('research-' + sys.argv[1], [sys.executable, '-m', 'research.cli', *sys.argv[1:]], timeout=86400)
except KeyboardInterrupt:
    raise SystemExit(130)
raise SystemExit(result['exit_code'] if result['exit_code'] is not None else 3)
'@
    & $py -c $code @CliArgs
    if ($LASTEXITCODE -ne 0) { throw 'Lệnh nghiên cứu chưa đạt; dừng và đọc evidence vừa in' }
}
```

```powershell
$dikeFiles = (Resolve-Path -LiteralPath (Read-Host 'Thư mục files thực tế của DikeDataset trong VM')).Path
$benignLabels = (Resolve-Path -LiteralPath (Read-Host 'CSV nhãn benign thực tế')).Path
$malwareLabels = (Resolve-Path -LiteralPath (Read-Host 'CSV nhãn malware thực tế')).Path
Get-Content -LiteralPath $benignLabels -TotalCount 1
Get-Content -LiteralPath $malwareLabels -TotalCount 1
& $py -m research.cli show-config
$audit = Join-Path $derived 'dike-audit.json'
$dike = Join-Path $derived 'dike.npz'
$split = Join-Path $derived 'dike-split.json'
foreach ($p in @($audit,$dike,$split)) { if (Test-Path -LiteralPath $p) { throw 'Đã có artifact; chọn vùng derived mới để không ghi đè' } }
Invoke-PeLabResearch -CliArgs @('audit-dike','--root',$dikeFiles,'--labels',$benignLabels,'--labels',$malwareLabels,'--environment','vm-isolated','--output',$audit)
if ($LASTEXITCODE -ne 0) { throw 'Audit chưa đạt' }
```

Đọc audit trước khi trích xuất: các số valid_pe/not_pe/ole/corrupt/missing-label/invalid-label/conflicts/duplicate và accepted là số đo thực tế. Cấu hình hiện tại: malice **>0.4 → 1**, còn lại 0, exclude nhãn mâu thuẫn; ngưỡng nhãn khác ngưỡng model. Chọn `--root` là **files**, không gồm CSV/README. Audit trích đọc bytes bằng worker, không chạy mẫu.

```powershell
Invoke-PeLabResearch -CliArgs @('extract-dike','--audit',$audit,'--environment','vm-isolated','--output',$dike)
if ($LASTEXITCODE -ne 0) { throw 'Trích xuất chưa đạt' }
Invoke-PeLabResearch -CliArgs @('split','--dataset',$dike,'--output',$split)
if ($LASTEXITCODE -ne 0) { throw 'Split chưa đạt hoặc thiếu mẫu mỗi lớp cho 5-fold' }
Invoke-PeLabResearch -CliArgs @('train','--dataset',$dike,'--split',$split,'--algorithm','both','--model-dir',$env:PELAB_MODEL_DIR,'--data-dir',$env:PELAB_DATA_DIR)
if ($LASTEXITCODE -ne 0) { throw 'Huấn luyện chưa hoàn tất; đọc result.json/log thực' }
```

Mặc định CPU threads=2, seed=2025, holdout 20%, Stratified 5-fold trên 80%, **30 trials TPE cho mỗi thuật toán**; xem config trước khi chạy. Chưa có thời gian chạy/CPU/RAM đo trên VM của bạn. Model cuối chỉ fit phần training; threshold chọn từ OOF. Source code/pipeline được giữ nguyên; chưa có model/metrics nghiên cứu được tạo ở phiên chuẩn bị này. Nếu chỉ có Dike features thật, dùng nhánh `import-dike-features` trong [research.md](research.md), không suy nhãn hoặc tự tạo vector.

## 8. Chốt phương pháp, đánh giá độc lập và đưa model vào app

Sau train, nhập **thư mục artifact full thực tế** được pipeline trả về, không gõ model ID giả:

```powershell
$full = (Resolve-Path -LiteralPath (Read-Host 'Artifact full LightGBM hoặc CatBoost vừa huấn luyện')).Path
& $py -m research.cli check-model --model $full
if ($LASTEXITCODE -ne 0) { throw 'Artifact/model/schema chưa hợp lệ' }
Invoke-PeLabResearch -CliArgs @('global-shap','--dataset',$dike,'--split',$split,'--model',$full,'--partition','training','--samples','256')
Invoke-PeLabResearch -CliArgs @('ablation','--dataset',$dike,'--split',$split,'--reference',$full,'--policy','fixed')
Invoke-PeLabResearch -CliArgs @('reduce','--dataset',$dike,'--split',$split,'--reference',$full)
```

Kiểm tra mã thoát và result.json sau từng lệnh; không chạy tiếp khi lệnh trước lỗi. Lặp theo model full thực tế của thuật toán còn lại. Các biến thể ablation được huấn luyện lại. Reduction có thể `achieved=false`; không chọn cấu hình vi phạm rồi gọi đạt mục tiêu. Chốt mask/threshold/phương pháp từ train/validation trước khi xem holdout hoặc EMBER. Các lệnh này không tự sinh latency; xem `latency --help` và [research.md](research.md).

Chọn raw JSONL PE thực tế từ EMBER đã nhận. Nếu nhiều file, lặp `--input` với từng đường dẫn; không truyền ZIP hoặc wildcard chưa được parser hỗ trợ:

```powershell
$emberRaw = (Resolve-Path -LiteralPath (Read-Host 'Raw JSONL EMBER PE đã giải nén, có nguồn/revision')).Path
$ember = Join-Path $derived 'ember-pe.npz'
if (Test-Path -LiteralPath $ember) { throw 'Artifact EMBER đã có; chọn tên/vùng mới' }
Invoke-PeLabResearch -CliArgs @('prepare-ember','--input',$emberRaw,'--dike',$dike,'--output',$ember,'--per-stratum','1000','--seed','2025')
if ($LASTEXITCODE -ne 0) { throw 'EMBER chưa đúng labels/schema hoặc chưa vector hóa được' }
$frozen = (Resolve-Path -LiteralPath (Read-Host 'Artifact model đã chốt trước khi xem test')).Path
Invoke-PeLabResearch -CliArgs @('evaluate','--dataset',$dike,'--split',$split,'--model',$frozen)
if ($LASTEXITCODE -ne 0) { throw 'Đánh giá holdout chưa đạt' }
Invoke-PeLabResearch -CliArgs @('evaluate','--dataset',$ember,'--model',$frozen)
```

`per-stratum=1000` là giới hạn lấy mẫu theo lớp × loại PE sau lọc hash; đây là **subset được cung cấp**, chưa phải toàn bộ EMBER. Nếu đầu vào vector full layout, dùng `--source-layout` đã xác minh provenance tương ứng; không tự cắt 2568 xuống 2269. Raw JSONL được vector hóa cùng adapter. Chỉ số không xác định trả null/reason; FPR=FP/(FP+TN), ROC-AUC dùng điểm liên tục. Xem overlap count trong meta và giữ cả số bị loại.

Khi model native/schema/manifest/training_data hợp lệ đã nằm trong `PELAB_MODEL_DIR`, khởi động lại backend/demo; `check-readiness.cmd --require-model` phải đạt trước demo suy luận. Giữ model/dataset ngoài hai ZIP. Model test RAM không được chuyển vào registry.

## 9. PE roundtrip, phân tích UI và quay video khi đã có đầu vào

Chưa có PE lành tính được chỉ định nên **PE_INPUT_REQUIRED**. Khi bạn cung cấp đường dẫn ngoài project và nguồn đã xác nhận, dùng `verify-equivalence --help`/lệnh trong [schema.md](schema.md), lưu SHA-256/size/runtime/schema/so sánh. Không dùng text probe hoặc chọn EXE Windows để thay PE đầu vào.

Trong VM phân tích đã cô lập, browser VM mở localhost → chọn model hợp lệ → chọn mẫu do bạn chỉ định → quan sát job events → score/threshold/SHAP → lịch sử → xuất JSON/CSV/HTML. Ghi kết quả thật kể cả phân loại sai; không suy nhãn từ filename hoặc sửa để khớp kịch bản. Model/schema/threshold của lần phân tích phải giữ trong bằng chứng, không đổi artifact giữa lúc quay. Đối chiếu inference trực tiếp/API/UI trước khi nhận end-to-end đạt; phần này hiện chưa chạy do thiếu PE/model/VM.

Làm theo [demo-video.md](demo-video.md) trong 7–10 phút. Nếu chưa có dữ liệu/model, chỉ quay UI trạng thái trống/schema/phương pháp và nói rõ chưa đánh giá chất lượng. Host chỉ ghi cửa sổ VMware; mọi frontend/backend/parser/model/sample chạy trong VM. History cũ không tự thành một kết quả VM mới.
