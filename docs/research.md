# Quy trình nghiên cứu và lệnh CLI

Tất cả lệnh chạy từ project root với Python 3.11 trong venv đã chọn. Với môi trường hiện đã nghiệm thu:

```powershell
$env:PELAB_VENV='.venv311'
$py = Join-Path (Resolve-Path $env:PELAB_VENV) 'Scripts\python.exe'
```

Dùng `& $py` trong các lệnh bên dưới; trong VM tạo venv mới và đổi `PELAB_VENV` tương ứng. Mỗi entry point có `--help`. Không tự tải dữ liệu, model hoặc quét tệp hệ thống. Đường dẫn trong ví dụ là **placeholder do người vận hành thay**, không có nội dung được cung cấp ở đó.

Trước khi xử lý PE gốc mã độc/chưa rõ: chuyển cả dự án vào VM; cài đủ dependencies, snapshot sạch và cô lập. Ví dụ PowerShell trong VM:

```powershell
$env:PELAB_ENVIRONMENT='vm-isolated'
$env:PELAB_DATA_DIR='D:\PrivateLab\state'
$env:PELAB_MODEL_DIR='D:\PrivateLab\models'
```

Đối với nghiên cứu trên host, chỉ dùng đặc trưng có provenance hoặc PE đã biết lành tính. Flag môi trường là khai báo của người vận hành, không có cơ chế tự chứng minh máy là VM. Profile runtime đủ suy luận; huấn luyện cần `setup.cmd dev` (hoặc cài requirements-research.lock + thrember đã ghim).

## 1. Kiểm tra cấu hình, implementation và group map

```powershell
& $py -m research.cli show-config
& $py -m research.cli inspect-schema --layout-output .\configs\thrember-default-layout.json
```

Lệnh đầu không cần dữ liệu/model hoặc thư viện ML. Lệnh sau không cần mẫu nhưng cần cài extractor đúng lock. Kết quả `configs/pe_fusion5_v1.json`: tên khối/chiều/range, names, hashing, source/adapter hash, versions và schema hash. Không ghi “tương thích trên PE đã chứng minh” chỉ vì lệnh này đạt.

## 2. Kiểm toán DikeDataset

Đọc các CSV nhãn thực tế có `hash,malice`. Không lấy nhãn từ tên, đường dẫn hay thư mục benign/malware. Chọn `--root` là thư mục **files**, không phải root chứa cả metadata.

```powershell
& $py -m research.cli audit-dike --root "D:\PrivateLab\DikeDataset\files" --labels "D:\PrivateLab\DikeDataset\labels\benign.csv" --labels "D:\PrivateLab\DikeDataset\labels\malware.csv" --environment vm-isolated --output "D:\PrivateLab\derived\audit.json"
```

Kiểm tra MZ, offset, PE signature, Optional Header, section bounds và pefile parser trong process có timeout. Tách valid_pe, corrupt_pe, not_pe, ole, parser_failed, too_large; đếm trước lọc, sau valid PE, sau nhãn rõ và sau khử trùng. SHA-256 tính trên nội dung thực. Cùng hash có nhãn/malice mâu thuẫn bị loại; nhãn lỗi/không rõ/thiếu được liệt kê. Default max 20 MiB; đây là giới hạn phần mềm, có thể loại một phần dữ liệu và phải báo theo manifest, không đoán số lượng từ đề cương.

Chính sách mặc định trong configs/research.json: `malice > 0.4 → 1`, còn lại `0`; optionally loại closed ambiguous_interval. Nhãn mâu thuẫn luôn exclude. Ngưỡng malice này **khác** threshold model score. Host-known-benign từ chối CSV có nhãn mã độc trước khi đọc tập PE.

## 3. Trích xuất bằng cùng adapter với web

```powershell
& $py -m research.cli extract-dike --audit "D:\PrivateLab\derived\audit.json" --environment vm-isolated --output "D:\PrivateLab\derived\dike.npz"
```

Tệp phải giữ nguyên hash sau audit. Lỗi extraction được ghi danh sách và loại; không có vector toàn 0 thay lỗi. Artifact `.npz` chỉ số hữu hạn, nhãn và hash/type; `.meta.json` ghi source audit hash, label policy, số trước/sau extraction, failures, schema và checksum. Đây là dữ liệu **do người dùng tạo sau khi chạy**, không nằm trong phát hành.

## 4. Split cố định trước mọi thực nghiệm

### Nhánh đầu vào chỉ có đặc trưng Dike thật

Nếu đặc trưng đã được chuẩn bị bên ngoài có nguồn gốc rõ ràng, không cần mở lại PE gốc. Tệp JSONL riêng chứa mỗi dòng `sha256` thực, `label` nguyên 0/1, `file_type` Win32/Win64/Dot_Net (hoặc .NET) và `vector` số hữu hạn theo **schema gốc**. Hash, nhãn, tên và đường dẫn không nằm trong vector. Không dùng JSON feature của web thiếu nhãn nghiên cứu để suy nhãn tự động.

Tệp provenance JSON riêng theo `configs/dataset-provenance.schema.json`: `dataset=DikeDataset`, `source_id`, `source`, `prepared_by`, `prepared_at`, `label_source`, `label_policy` bằng đúng configs/research.json, `schema_id/hash` đúng snapshot; `order=schema` hoặc feature_names đúng toàn bộ thứ tự. Người chuẩn bị chịu trách nhiệm nguồn dữ liệu/nhãn; import không chứng minh tương thích bytes PE khi roundtrip chưa chạy. Không có tệp vector/demo có nhãn do sản phẩm cung cấp.

```powershell
& $py -m research.cli import-dike-features --input "D:\PrivateLab\features\dike-provided.jsonl" --provenance "D:\PrivateLab\features\provenance.json" --output "D:\PrivateLab\derived\dike.npz"
```

Importer kiểm kê trước khi vector hóa: nhãn không rõ, loại ngoài PE Windows, hash lặp/mâu thuẫn; không suy nhãn từ filename. Dữ liệu đổi giữa hai lượt đọc bị từ chối. Artifact lưu counts/conflicting hashes, nguồn input/checksums/provenance/label policy. Mọi nhãn được kiểm tra **trước** ép int8; .2, bool hoặc 256 không thể biến thành nhãn nhị phân. Khi load, checksum/schema/row count/dtype/class counts/type counts/provenance đều được đối chiếu. Sau import tiếp tục `split`, `train` và các lệnh dưới như nhánh trích xuất PE.

```powershell
& $py -m research.cli split --dataset "D:\PrivateLab\derived\dike.npz" --output "D:\PrivateLab\derived\split.json"
```

Holdout phân tầng 20%; 80% còn lại tạo Stratified K-Fold, mặc định 5 fold và seed 2025. Kiểm tra mỗi lớp đủ mẫu. Manifests dùng SHA-256 thay cho phụ thuộc thứ tự file; nội dung có hash. Mỗi fold train/validation rời nhau và không chứa holdout, OOF phủ mỗi mẫu train đúng một lần. Không thể tạo split huấn luyện từ role EMBER2024-independent.

## 5. Huấn luyện LightGBM và CatBoost

```powershell
& $py -m research.cli train --dataset "D:\PrivateLab\derived\dike.npz" --split "D:\PrivateLab\derived\split.json" --algorithm both
```

TPE Optuna tối ưu mean fold ROC-AUC, 30 trials mặc định (config cho phép 30–50), n_jobs=1; sampler là **TPESampler**, không gọi là Gaussian Process. N startup trials=10; sau đó mô hình TPE đề xuất tham số. Study SQLite, params, trial duration và fold scores được lưu trong run. LightGBM tối ưu learning_rate/n_estimators/depth/leaves/min_child/regularization/column fraction; CatBoost tối ưu learning_rate/iterations/depth/l2/random_strength/bagging_temperature với bootstrap Bayesian. Hai bộ tham số không bị tráo.

Mỗi fold tính class weights từ y_train của fold: N/(2*N_class). Early stopping chỉ dùng validation của fold. Không có imputation học từ test: toàn pipeline từ chối NaN/Infinity; default thiếu PE tùy chọn do block chính thức quy định. Selection nếu có được fit trên train riêng của fold.

Sau tối ưu, chạy OOF của best params, chọn ngưỡng max F1 (tie ưu tiên threshold cao hơn). Đây là score chưa calibration. Final fit trên **80% training**, số cây lấy median best rounds; không dùng holdout early stopping. Model lưu native `.txt`/`.cbm`, schema, training_data và manifest. Không nạp/sinh pickle/joblib cho phục vụ web. Validation đã dùng tuning nên có thiên lệch lựa chọn; chỉ holdout/EMBER cung cấp kiểm thử độc lập theo phạm vi dữ liệu.

Mỗi manifest ghi ID/version/seed/mapping `[0,1]`, schema/mask, input dimension, params, threshold_source, native checksum, training manifest hash, source run và validation **đã đo**. Artifact được đóng dấu manifest sau khi native/schema/training data đã viết xong.

## 6. Global SHAP

```powershell
& $py -m research.cli global-shap --dataset "D:\PrivateLab\derived\dike.npz" --split "D:\PrivateLab\derived\split.json" --model "D:\PrivateLab\models\MODEL_ID" --partition training --samples 256
```

Uniform without replacement từ partition chỉ định, seed lưu lại. TreeExplainer raw, tree_path_dependent; background là training leaf counts trong model, không mượn holdout/EMBER để selection. Local/base/sum và global đều kiểm tra additivity đúng lớp mã độc và đơn vị log-odds. Có thể `--partition evaluation` để **phân tích** một tập kiểm thử đã chốt; kết quả này không được quay lại tuning/selection.

Định nghĩa: A_g(x)=sum(abs(phi_j)), S_g(x)=sum(phi_j). Local tỷ trọng=100*A_g/sum(A_h). Global C_g=mean_x A_g(x), tỷ trọng=100*C_g/sum(C_h). Mẫu số 0 trả no_nonzero_contribution. Đây là tỷ trọng độ lớn, không là xác suất hay nhân quả. Source run/dataset/n/seed/sampling được lưu cùng chart.

## 7. Ablation huấn luyện lại

```powershell
& $py -m research.cli ablation --dataset "D:\PrivateLab\derived\dike.npz" --split "D:\PrivateLab\derived\split.json" --reference "D:\PrivateLab\models\FULL_MODEL_ID" --policy fixed
```

Chạy lại full rồi năm biến thể bỏ từng nhóm. `fixed`: mọi hàng kế thừa cùng params/cap số cây của reference, cùng split/seed/weights/early stopping; không gọi Optuna thêm. `retune`: cả full và từng biến thể cùng ngân sách trials cấu hình. Không trộn chính sách giữa hàng. Ngưỡng mỗi biến thể chọn riêng trên OOF, ghi threshold. Bảng F1/ROC-AUC/FPR và Δ là **OOF validation** rõ nguồn; không giả lập zero-input ablation. Muốn báo test metrics, chốt các artifacts trước và chạy evaluate riêng từng model; không chọn lại cấu hình sau khi nhìn holdout.

## 8. SHAP/Pearson giảm chiều

```powershell
& $py -m research.cli reduce --dataset "D:\PrivateLab\derived\dike.npz" --split "D:\PrivateLab\derived\split.json" --reference "D:\PrivateLab\models\FULL_MODEL_ID"
```

Default giữ các mức 50/60/70%. Trong mỗi fold, train model xếp hạng trên train của fold, tính mean absolute SHAP trên tối đa 256 mẫu train, loại cột hằng/undefined và greedy loại |Pearson|>=0.95 với các chiều đã giữ. Không học selection từ validation/holdout/EMBER. Fold masks và thứ tự được lưu. Params kế thừa cố định từ reference; không tuyên bố tái tối ưu TPE.

Chọn ứng viên dựa validation: giảm 30–50% chiều, F1 giảm <=0.01 tuyệt đối, FPR<0.01. Nếu nhiều ứng viên đạt: ít chiều nhất, tie F1 cao hơn. Nếu không đạt: `achieved=false`, `chosen_model_id=null`, vẫn giữ các trade-offs thực đo. Sau đó final mask học trên toàn 80% training và được đóng băng; artifacts lưu mask/effective hash. Các model ứng viên có validation/provenance riêng; không gọi ứng viên vi phạm là đạt mục tiêu.

## 9. Chuẩn hóa EMBER2024 độc lập

Đối chứng giảm chiều được **huấn luyện/CV lại** với cùng fixed parameters và ngân sách của ứng viên, lưu tại `baseline` của reduction run. F1 drop so với đối chứng này, không dùng OOF cũ có thể được chạy với cap số cây khác. Giao diện đọc tiêu chí từ run và thêm điểm đối chứng khi artifact có nó; không tạo hàng đối chứng nếu chưa đo.

Không cần PE gốc của EMBER. Đọc raw JSONL hoặc vector JSONL do người vận hành chuẩn bị ngoài dự án. Metadata cần `sha256,file_type,label`; raw có các block keys, vector có `vector` và layout.

```powershell
& $py -m research.cli prepare-ember --input "D:\PrivateLab\EMBER2024\provided-raw.jsonl" --dike "D:\PrivateLab\derived\dike.npz" --output "D:\PrivateLab\derived\ember-pe.npz" --per-stratum 1000 --seed 2025
```

Với vector hóa sẵn:

```powershell
& $py -m research.cli prepare-ember --input "D:\PrivateLab\EMBER2024\provided-vectors.jsonl" --source-layout .\configs\thrember-default-layout.json --dike "D:\PrivateLab\derived\dike.npz" --output "D:\PrivateLab\derived\ember-pe.npz"
```

Chỉ Win32/Win64/Dot_Net (.NET alias), int labels 0/1. Loại trùng hash với **toàn bộ Dike** gồm train+holdout, duplicate trong EMBER, hash có nhãn mâu thuẫn, invalid/missing blocks. Có báo cáo số bị loại. Reservoir sampling theo lớp × loại PE nếu cấu hình per-stratum; bỏ cờ này để dùng toàn bộ **input được cung cấp**, không đồng nghĩa toàn bộ dataset gốc. Sampling/seed/counts theo lớp/type và hash file nguồn ở meta. Không có layout/provenance thì từ chối vector thí nghiệm chính. Không mượn EMBER để tuning/calibration/threshold/background selection.

## 10. Đánh giá mô hình đã chốt

Chuẩn hóa EMBER hiện kiểm kê SHA/nhãn/type bằng lượt đọc thứ nhất, loại toàn bộ hash mâu thuẫn rồi mới vector hóa và reservoir ở lượt thứ hai. Mâu thuẫn ở cuối input không làm thiếu/lệch reservoir đã chốt. Mỗi dòng đọc tối đa 4 MiB trước parse, lưu số lượng/loại trừ và kiểm tra input checksum không đổi giữa hai lượt. Đây vẫn chỉ kiểm soát hash overlap, không chứng minh mọi quan hệ giữa biến thể đã biến mất.

```powershell
& $py -m research.cli evaluate --dataset "D:\PrivateLab\derived\dike.npz" --split "D:\PrivateLab\derived\split.json" --model "D:\PrivateLab\models\MODEL_ID_DA_CHOT"
& $py -m research.cli evaluate --dataset "D:\PrivateLab\derived\ember-pe.npz" --model "D:\PrivateLab\models\MODEL_ID_DA_CHOT"
```

Kiểm tra lại schema/manifest/class order và overlap. Không fit hoặc chọn lại threshold. Xuất Accuracy/Precision/Recall/F1/ROC-AUC/FPR, CM, class counts, Wilson 95% CI của FPR, ROC dùng score liên tục, source run/schema/time/split. Metric mẫu số 0 hoặc ROC chỉ một lớp trả null và lý do. ROC-AUC tính trên curve đầy đủ; dữ liệu vẽ ROC giữ tối đa 2000 điểm có ghi chính sách downsample, không dùng nhãn cứng để tính AUC.

## 11. Benchmark độ trễ

```powershell
& $py -m research.cli latency --dataset "D:\PrivateLab\derived\dike.npz" --split "D:\PrivateLab\derived\split.json" --model "D:\PrivateLab\models\MODEL_ID" --samples 30 --repeats 5 --warmup 3
```

Mặc định vector-only: không đo extraction, ghi null có lý do; đo mask/inference/SHAP/tổng, median/p95, số phép đo, CPU/platform/Python, model ID và warmup. SHAP explainer creation được tính; model load không tính trong benchmark. Muốn extraction, `--pe-path` lặp theo **đúng hash/thứ tự samples đã chọn** và `--environment` rõ ràng. Mỗi PE được hash-match và kiểm tra vector bằng nhau. Extraction scope gồm spawn/read/validate/full extraction/IPC; không so nó với inference-only rồi kết luận sai. Tệp chưa rõ/mã độc chỉ benchmark trong VM. Model reduced vẫn extract toàn vector trước mask; không tự tạo kết luận extraction nhanh hơn.

Mặc định lấy 80% train Dike và yêu cầu split đúng model; result lưu sample_hashes để chọn PE paths sau một lần đo vector-only. `--partition evaluation` chỉ dùng sau khi chốt model để benchmark holdout/EMBER, không lấy các số đo đó quay lại selection.

## 12. Kết nối ứng dụng và xuất gói

```powershell
& $py -m research.cli check-model --model "D:\PrivateLab\models\MODEL_ID"
& $py -m research.cli readiness --require-model
& $py -m research.cli export-source
& $py -m research.cli export-runtime
& $py -m research.cli scan-package --file .\release\pe-insight-lab-runtime.zip
```

Model registry chỉ đọc model local tin cậy, không có upload model/URL. Backend cần khởi động lại nếu thay schema/implementation. Khi không có dữ liệu/model, dừng ở trạng thái thiếu tài nguyên, không tạo artifact thay thế. CLI exit 0=thành công, 2=input/cấu hình không hợp lệ, 3=thiếu dependency/path/chưa sẵn sàng, 1=lỗi xử lý khác. `--help` exit 0.
