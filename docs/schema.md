# Đặc tả schema và tương thích

Schema chính `pe_fusion5_v1`: ghép sáu khối vào năm nhóm theo thứ tự dưới. Không thêm GeneralFileInfo vào vector; Shannon entropy toàn tệp chỉ hiển thị metadata.

Phiên chuẩn bị nghiên cứu giữ nguyên encoder/locks/hash đã nghiệm thu; chưa có PE được chỉ định nên roundtrip vẫn **PE_INPUT_REQUIRED**. [Lộ trình nghiên cứu](bat-dau-nghien-cuu.md) bắt đầu bằng VM sạch, không lấy PE hệ thống hoặc model RAM để lấp bước còn thiếu.

| Nhóm | Khối | Chiều runtime 3.11.9 | [start,end) |
|---|---|---:|---|
| PE Header | HeaderFileInfo | 74 | [0,74) |
| Imports | ImportsInfo | 1282 | [74,1356) |
| Sections | SectionInfo | 224 | [1356,1580) |
| Strings | StringExtractor | 177 | [1580,1757) |
| Byte/Entropy | ByteHistogram | 256 | [1757,2013) |
| Byte/Entropy | ByteEntropyHistogram | 256 | [2013,2269) |

**Tổng 2.269 chiều**, khác con số 2.054 trong đề cương. Mặc định toàn bộ thrember tại commit đã ghim có các khai báo tổng **2.568** chiều. Đây là những layout khác nhau; không cắt/chèn chiều để làm chúng giống nhau.

Đã chạy `inspect-schema` bằng **Python 3.11.9 x64 / NumPy 2.2.6 / thrember 0.1.0**, source distribution tại commit `0ef753e81d98bf209f71b03cd331dfc190b5b54d`. Sáu khối được khởi tạo và vector hóa **text không PE với parser=None** để đo shape, tên/thứ tự và group boundaries. Đây là kiểm chứng runtime của schema, chưa phải luồng bytes PE thật. [runtime-schema-summary.json](runtime-schema-summary.json) ghi hash/versions/offset; `configs/pe_fusion5_v1.json` chứa đủ 2269 feature names và tham số hashing. [upstream-source-inspection.json](upstream-source-inspection.json) giữ phạm vi source/text probe cũ. **PE_INPUT_REQUIRED** cho roundtrip PE thật.

`inspect-schema` thực tế trong ứng dụng kiểm tra shape, feature names, group map, dtype, versions, mã nguồn lớp, byte-entropy window/step và hash implementation. Nó dừng nếu dim khai báo/vector/tên không khớp. Hash schema bao phủ nội dung, thứ tự, commit, toàn bộ source file, adapter và schema builder; không chỉ số chiều.

### Cách nạp mã chính thức

Schema hash runtime đã đo: **`2866c02970e192c31ca03d8e45a537fb1bd116f1d48ab96648a4d2427b4349b8`**. Khớp run người dùng `20261031T153729Z-f8453a` và run mới `20261031T155500Z-4b2325`; [acceptance-status.json](acceptance-status.json) ghi nguồn/lệnh riêng. Full layout **2568** đọc từ khai báo AST của source đã cài, không phải cam kết đã trích xuất đủ mọi khối full trên PE thật. Không đổi pins, commit, adapter hoặc schema builder trong lượt này.

Validator kiểm tra partition của cả sáu blocks/năm groups, thứ tự lớp/nhóm, alignment boundaries, tên chiều duy nhất và dtype. `inspect-schema` giữ file cũ khi khác hash, yêu cầu `--replace` có chủ đích. Lượt củng cố schema/adapter trước đây có thay implementation fingerprint; lượt môi trường/offline hiện tại không sửa những module đó. Kiểm tra artifact trước khi thay snapshot; không sửa hash manifest để ép tương thích. **Chỉ đổi đường dẫn/máy với cùng release và locks không thay schema**, không bắt buộc retrain khi chuyển host sang VM.

thrember ghim import `SignedPEFile` ở top-level. signify 0.9.2 đã đổi API này; nó không còn export từ `signify.authenticode`. Năm nhóm nghiên cứu không dùng Authenticode. Adapter đọc **AST nguyên vẹn** của sáu lớp chính thức + FeatureType từ distribution đã cài ở commit tin cậy, cùng imports cần thiết, bỏ imports signify không dùng. Không sửa method, encoder, FeatureHasher, chuẩn hóa, regex strings hay default của các lớp. Không import `thrember.__init__` để tránh nạp helpers download/model không cần thiết. Đây là compile **mã thư viện tin cậy**, không phải compile/eval bytes, JSON hay strings của người dùng. Nguồn/adapter và quyết định này nằm trong hash schema. signify 0.9.2 vẫn được ghim để đáp ứng dependency metadata, nhưng không phân tích chữ ký Authenticode trong schema này.

### Biểu diễn

Khi cài từ wheelhouse đã xác minh, sidecar `pelab-source.json` ghi commit, URL source archive, checksum features.py/wheel/manifest wheelhouse. Adapter kiểm tra sidecar này khi `direct_url.json` phản ánh wheel local. Không thay URL cài local thành HTTP giả. Xem [windows-python.md](windows-python.md).

Header có timestamp, các số định lượng, mã categorical machine/subsystem và cờ. Mã categorical chính thức giữ nguyên, được hai model xử lý như số; không tự thêm encoder. Cần xem ảnh hưởng thời gian/compiler/phân phối khi diễn giải.

Imports: 2 số đếm, 256 library bins và 1024 function bins; alternate_sign=False theo nguồn. Sections: thống kê và các bins size/vsize/entropy/characteristics/entry-name cùng overlay theo nguồn; các FeatureHasher giữ nguyên tham số. Một bin có thể va chạm; không suy ngược chắc chắn DLL/API từ SHAP bin. Entropy section/overlay chỉ thuộc Sections.

Strings giữ thống kê printable, histogram, entropy và regex counts của thrember. Không thay bằng một vector strings băm tự viết. Histogram byte và byte-entropy được chuẩn hóa đúng method nguồn; window=2048/step=1024 được đọc từ instance. Input thất bại không được biến thành toàn bộ vector 0.

### Raw/vector EMBER2024

Raw JSONL có `sha256`, `file_type`, `label` và raw keys của các block; chỉ labels int 0/1 và PE Windows. Hỗ trợ `Win32`, `Win64`, `Dot_Net`; alias `.NET` được ghi/canonical hóa thành Dot_Net, không đoán theo filename. APK/ELF/PDF bị loại.

Vector JSONL cần `vector` **và** `--source-layout` do `inspect-schema --layout-output` tạo, đúng nguồn/versions/source hash/default block order. Layout mặc định đọc từ AST OrderedDict và dim nguồn; các selected blocks được kiểm tra shape runtime. Không có provenance/layout thì từ chối thí nghiệm chính. Mỗi dimension chọn đúng block, rồi ghép lại theo schema v1. Metadata hash/tên/nhãn không được vector hóa.

### Reduced model và JSON nhập web

Artifact reduced giữ `selected_indices` duy nhất, trong miền hợp lệ và **đúng thứ tự**, cùng effective hash của base schema + indices. Web luôn nhận vector **schema gốc**, sau đó áp dụng mask của model. Không yêu cầu browser tự cắt vector. JSON Schema đầu vào: `configs/feature-input.schema.json`; server kiểm tra schema ID/hash, finite numbers, số chiều, thứ tự/provenance, size và model.

Lệnh:

```powershell
.\.venv\Scripts\python.exe -m research.cli inspect-schema --layout-output .\configs\thrember-default-layout.json
.\.venv\Scripts\python.exe -m research.cli verify-equivalence --file "D:\PrivateLab\known-benign\your-file" --environment host-known-benign --output "D:\PrivateLab\results\equivalence.json"
```

Đường dẫn ví dụ do người vận hành thay; sản phẩm không cung cấp tệp đó. Với tệp chưa rõ/mã độc, lệnh đối chiếu chỉ chạy trong VM và dùng `--environment vm-isolated`.

### Roundtrip với PE người vận hành cung cấp

```powershell
.\.venv\Scripts\python.exe -m research.cli verify-equivalence --file "D:\PrivateLab\known-benign\your-file" --environment host-known-benign --repeats 3 --atol 0 --rtol 0 --timeout 120 --output "D:\PrivateLab\results\equivalence.json"
```

Worker riêng kiểm tra PE/giới hạn 20 MiB, vector raw chính thức, `block.feature_vector` và **production `extract` dùng chung backend/research**. Mỗi lần production parse mới từ cùng bytes đã đọc, không dùng lại raw của đường tham chiếu. Kiểm tra float32, finite, shape, boundaries từng nhóm, sai lệch và ổn định giữa 2–10 lần. Tolerance mặc định bằng 0 vì cùng encoder/phiên bản và cùng phép cast float32 phải cho kết quả chính xác; không dùng tolerance để che sai layout. Nếu thay tolerance, giá trị hữu hạn/không âm và công thức được ghi trong JSON.

JSON chỉ có SHA-256/kích thước mẫu, schema/commit/versions, parser status, dtype, sai lệch, group boundaries và kết quả từng so sánh; không lưu PE, raw features hoặc full vector. Timeout terminate/join worker. Lỗi/thiếu input có JSON trạng thái và exit code khác 0. Khi chưa có tệp riêng: **PE_INPUT_REQUIRED**; text probe không thay thế bước này. Phiên bàn giao hiện tại chưa chạy roundtrip trên PE thật.
