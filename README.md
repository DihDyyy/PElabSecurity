# PE Insight Lab

**Hệ thống phát hiện mã độc tệp PE bằng phân tích tĩnh, kết hợp hợp nhất đặc trưng và AI giải thích được (Explainable AI).**

PE Insight Lab là ứng dụng web chạy cục bộ (local) giúp phân tích tệp thực thi Windows PE (`.exe`, `.dll`, ...) mà **không cần thực thi tệp**. Hệ thống trích xuất **2.269 đặc trưng tĩnh** từ cấu trúc PE, dự đoán xác suất mã độc bằng hai mô hình học máy **LightGBM** và **CatBoost**, đồng thời giải thích trực quan nguyên nhân dự đoán bằng **TreeSHAP**.

> **An toàn trước tiên:** Hệ thống chỉ thực hiện **phân tích tĩnh** (đọc byte/header), tuyệt đối không chạy file hay nạp DLL từ mẫu đầu vào. Repository này **không chứa bất kỳ mẫu mã độc hay tệp PE nào**.

---

## Mục lục

- [Tính năng chính](#tính-năng-chính)
- [Cách hệ thống hoạt động](#cách-hệ-thống-hoạt-động)
- [5 nhóm đặc trưng tĩnh (`pe_fusion5_v1`)](#5-nhóm-đặc-trưng-tĩnh-pe_fusion5_v1)
- [Mô hình huấn luyện sẵn đi kèm](#mô-hình-huấn-luyện-sẵn-đi-kèm)
- [Cấu trúc dự án](#cấu-trúc-dự-án)
- [Cài đặt & Chạy nhanh](#cài-đặt--chạy-nhanh)
- [Cấu hình môi trường](#cấu-hình-môi-trường)
- [API chính & Kiểm thử](#api-chính--kiểm-thử)
- [Huấn luyện lại & Nghiên cứu](#huấn-luyện-lại--nghiên-cứu)
- [Lưu ý an toàn khi kiểm thử mã độc](#lưu-ý-an-toàn-khi-kiểm-thử-mã-độc)
- [Tài liệu kỹ thuật chi tiết](#tài-liệu-kỹ-thuật-chi-tiết)

---

## Tính năng chính

- **Phân tích tĩnh an toàn:** Nhận tệp PE (`.exe`, `.dll`, ...) hoặc tệp JSON chứa vector đặc trưng; xác thực cấu trúc `MZ`/PE trước khi trích xuất.
- **Hai mô hình ML huấn luyện sẵn:** Tích hợp sẵn **CatBoost** và **LightGBM** trong thư mục `models/` — tải lên là chạy được ngay, không cần huấn luyện lại từ đầu.
- **AI giải thích được (TreeSHAP):** Hiển thị rõ những đặc trưng và nhóm đặc trưng nào đẩy kết quả về phía **Mã độc** hay **Lành tính** (theo đơn vị *log-odds*), giúp người phân tích hiểu được lý do thay vì "hộp đen".
- **Giao diện web tiếng Việt trực quan:** Xây dựng bằng React + TypeScript + Vite với đầy đủ các màn hình:
  - *Tổng quan (Overview)* — Trạng thái hệ thống, số liệu phân tích và danh sách mô hình.
  - *Phân tích (Analyze)* — Tải tệp PE hoặc JSON đặc trưng để kiểm tra ngay.
  - *Chi tiết phân tích (Analysis Detail)* — Xem điểm dự đoán, nhãn phân loại, biểu đồ đóng góp TreeSHAP và xuất báo cáo.
  - *Lịch sử (History)* — Tra cứu, lọc, phân trang và quản lý các lượt phân tích lưu trong SQLite.
  - *Thử nghiệm & Đánh giá (Experiments / Evaluation)* — Theo dõi kết quả huấn luyện, ROC/F1/FPR và ablation.
  - *Kiến thức (Knowledge)* — Giải thích cấu trúc tệp PE, entropy và phương pháp phát hiện mã độc tĩnh.
- **Cô lập tiến trình & bảo vệ tài nguyên:** Backend FastAPI chỉ lắng nghe trên `127.0.0.1`; mỗi lượt phân tích chạy trong worker process riêng biệt có giới hạn dung lượng, thời gian chạy (timeout) và tự động dọn tệp tạm. SQLite không bao giờ lưu nội dung nhị phân của tệp PE.

---

## Cách hệ thống hoạt động

```text
┌───────────────────┐     ┌────────────────────────────────┐     ┌─────────────────────────┐     ┌──────────────────────────────┐
│  Tệp PE (.exe/dll)│ ──▶ │  Xác thực PE & Trích xuất tĩnh │ ──▶ │  Dự đoán ML (Native)    │ ──▶ │  Giải thích TreeSHAP         │
│  hoặc JSON vector │     │  2.269 đặc trưng (5 nhóm)      │     │  LightGBM / CatBoost    │     │  Biểu đồ đóng góp + Báo cáo  │
└───────────────────┘     └────────────────────────────────┘     └─────────────────────────┘     └──────────────────────────────┘
```

1. **Tiếp nhận & kiểm tra:** Frontend gửi tệp đến Backend (`/api/analyses`). Worker kiểm tra giới hạn kích thước và chữ ký cấu trúc PE hợp lệ.
2. **Trích xuất đặc trưng:** Bộ trích xuất dựa trên `pefile` + `thrember` (EMBER2024) tạo ra vector **2.269 chiều** theo đúng schema `configs/pe_fusion5_v1.json`.
3. **Suy luận mô hình:** Backend nạp mô hình native (`model.cbm` cho CatBoost hoặc `model.txt` cho LightGBM), đối chiếu hash toàn vẹn của `manifest.json`, `schema.json` và `training_data.json`, sau đó tính điểm dự đoán và so với ngưỡng phân loại.
4. **Giải thích & lưu trữ:** Tính giá trị **TreeSHAP** cục bộ theo từng đặc trưng và tổng hợp theo 5 nhóm, trả kết quả về giao diện và chỉ lưu metadata/kết quả vào SQLite.

---

## 5 nhóm đặc trưng tĩnh (`pe_fusion5_v1`)

Hệ thống hợp nhất (concatenation) **2.269 đặc trưng tĩnh** chia thành 5 nhóm chính (xem chi tiết tại [docs/schema.md](docs/schema.md)):

| Nhóm đặc trưng | Mã nhóm | Ý nghĩa dễ hiểu |
|---|---|---|
| **PE Header** | `header` | Thông tin tiêu đề tệp: kiến trúc CPU, thời điểm biên dịch, cờ đặc tính, hệ điều hành mục tiêu. |
| **Imports** | `imports` | Danh sách thư viện DLL và hàm API Windows mà chương trình gọi tới (ví dụ: thao tác tiến trình, mạng, registry). |
| **Sections** | `sections` | Cấu trúc các phân vùng mã/dữ liệu (`.text`, `.rdata`, `.rsrc`, ...), kích thước ảo/thực và quyền đọc/ghi/thực thi. |
| **Strings** | `strings` | Thống kê chuỗi ký tự in được bên trong tệp (độ dài, mật độ, URL, đường dẫn, dấu hiệu bị làm rối/nén). |
| **Byte / Entropy** | `byte_entropy` | Phân bố tần suất byte (0–255) và độ hỗn loạn (entropy) giúp nhận diện tệp bị đóng gói (packer) hoặc mã hóa. |

---

## Mô hình huấn luyện sẵn đi kèm

Repository bao gồm sẵn **2 mô hình native** đã được huấn luyện trên tập **DikeDataset** (5-Fold Stratified Cross-Validation, tối ưu siêu tham số bằng Optuna TPE, tổng dung lượng thư mục `models/` chỉ ~3.5 MB):

| Model ID | Thuật toán | Số chiều | Ngưỡng (Threshold) | Accuracy | Precision | Recall | F1-Score | FPR | ROC-AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `catboost-full-44008a8f8f` | CatBoost `1.2.8` | 2.269 | `0.3371` | 99.84% | 99.91% | 99.91% | 99.91% | 0.78% | 0.99993 |
| `lightgbm-full-63b3435e11` | LightGBM `4.6.0` | 2.269 | `0.0626` | 99.88% | 99.87% | 100.00% | 99.94% | 1.17% | 0.99996 |

> *Ghi chú:* Các chỉ số trên là kết quả **Out-of-Fold (OOF) validation** trên 7.738 mẫu DikeDataset dùng để chọn siêu tham số và ngưỡng phân loại (lưu đầy đủ trong từng `models/<model_id>/manifest.json`). Không nên diễn giải trực tiếp thành hiệu năng trên tập kiểm thử độc lập mới.

---

## Cấu trúc dự án

```text
PElabSecurity/
├── backend/pelab/          # Backend FastAPI: API, trích xuất PE, suy luận, TreeSHAP, worker, SQLite
├── frontend/               # Giao diện web React + TypeScript + Vite + Tailwind CSS + Recharts
├── models/                 # Các mô hình CatBoost & LightGBM đã huấn luyện sẵn (manifest, schema, model)
├── research/               # Pipeline nghiên cứu: audit dữ liệu, chia tập, huấn luyện Optuna, đánh giá, CLI
├── configs/                # Schema đặc trưng (pe_fusion5_v1.json), JSON Schemas và cấu hình thực nghiệm
├── scripts/                # Các script cài đặt, khởi chạy backend/frontend/demo, kiểm thử và đóng gói
├── tests/                  # Bộ kiểm thử tự động pytest (API, contracts, extraction, SHAP, worker, metrics)
├── docs/                   # Tài liệu kỹ thuật (API, schema, nghiên cứu, bảo mật, VMware, Python Windows)
├── data/                   # Thư mục lưu SQLite và kết quả thực nghiệm cục bộ (được ignore khỏi Git)
├── artifacts/              # Thư mục lưu log kiểm chứng cục bộ (được ignore khỏi Git)
├── run_training.ps1        # Script PowerShell hỗ trợ tự động hóa quy trình huấn luyện & đánh giá
├── requirements-*.lock     # Các tệp khóa phiên bản thư viện Python (web, inference, research, dev)
├── pyproject.toml          # Khai báo dự án Python và cấu hình pytest
└── .env.example            # Mẫu file cấu hình biến môi trường
```

---

## Cài đặt & Chạy nhanh

### Yêu cầu hệ thống

- **Hệ điều hành:** Windows 11 x64 (hoặc Windows 10 x64)
- **Python:** **3.11 x64** *(khuyến nghị đúng nhánh 3.11 để tương thích hoàn toàn với các khóa thư viện ML/SHAP/thrember)*
- **Node.js:** `>= 22.12` (kèm `npm`, dùng để phát triển hoặc build giao diện)
- Không yêu cầu GPU hay quyền Administrator.

### Bước 1: Tải mã nguồn và cài đặt môi trường

Mở **PowerShell** hoặc **CMD** tại thư mục gốc dự án:

```powershell
git clone https://github.com/DihDyyy/PElabSecurity.git
cd PElabSecurity

# Cài đặt môi trường ảo Python (.venv) và thư viện frontend
.\scripts\setup.cmd dev

# Tạo tệp cấu hình môi trường từ mẫu
Copy-Item .env.example .env
```

> Nếu máy bạn cài Python 3.11 ở đường dẫn riêng hoặc dùng tên venv khác (ví dụ `.venv311`), hãy khai báo trước khi chạy:
> ```powershell
> $env:PELAB_PYTHON = "C:\Path\To\Python311\python.exe"
> $env:PELAB_VENV   = ".venv311"
> ```

### Bước 2: Chạy ứng dụng

**Cách 1 — Chạy chế độ Demo (1 lệnh duy nhất, gọn nhất):**

```powershell
.\scripts\build.cmd
.\scripts\start-demo.cmd
```

Sau đó mở trình duyệt tại: **http://127.0.0.1:8000**

**Cách 2 — Chạy chế độ Phát triển (Development, hỗ trợ hot-reload giao diện):**

Mở **2 cửa sổ terminal** tại thư mục gốc dự án:

```powershell
# Terminal 1 — Backend FastAPI (http://127.0.0.1:8000)
.\scripts\start-backend.cmd
```

```powershell
# Terminal 2 — Frontend Vite (http://127.0.0.1:5173)
.\scripts\start-frontend.cmd
```

Mở trình duyệt tại: **http://127.0.0.1:5173** *(nhấn `Ctrl+C` trong từng cửa sổ để dừng).*

### Bước 3: Kiểm tra trạng thái sẵn sàng & Chạy kiểm thử

```powershell
# Kiểm tra backend, extractor, schema và model đã sẵn sàng chưa
.\scripts\check-readiness.cmd --require-model

# Chạy toàn bộ bộ kiểm thử tự động (backend pytest + frontend tests)
.\scripts\test.cmd
```

---

## Cấu hình môi trường

Sao chép `.env.example` thành `.env` và tùy chỉnh nếu cần (đường dẫn tương đối được tính từ thư mục gốc dự án):

| Biến môi trường | Mặc định | Mô tả |
|---|---|---|
| `PELAB_MODE` | `development` | Chế độ chạy: `development` hoặc `demo` (phục vụ luôn frontend đã build) |
| `PELAB_ENVIRONMENT` | `host-known-benign` | Khai báo môi trường vận hành: `host-known-benign` hoặc `vm-isolated` |
| `PELAB_MODEL_DIR` | `./models` | Thư mục chứa các mô hình native đã huấn luyện |
| `PELAB_DATA_DIR` | `./data` | Thư mục lưu cơ sở dữ liệu SQLite và kết quả thực nghiệm |
| `PELAB_SCHEMA_FILE` | `./configs/pe_fusion5_v1.json` | Tệp đặc tả schema 2.269 đặc trưng tĩnh |
| `UPLOAD_TMP_DIR` | `E:\PEInsightData\tmp` | Thư mục tạm chứa tệp upload trong quá trình phân tích *(nên đặt phù hợp với ổ đĩa máy bạn, ví dụ `./data/tmp`)* |
| `PELAB_MAX_UPLOAD_MIB` | `20` | Giới hạn kích thước tệp PE tối đa (MiB) |
| `PELAB_TIMEOUT_SECONDS` | `120` | Thời gian tối đa (giây) cho mỗi lượt phân tích trong worker |
| `PELAB_WORKERS` | `2` | Số worker process chạy song song |
| `PELAB_MAX_QUEUED` | `8` | Số tác vụ tối đa chờ trong hàng đợi |
| `PELAB_STORE_VECTOR` | `false` | Bật `true` nếu muốn lưu thêm vector đặc trưng vào SQLite |

---

## API chính & Kiểm thử

Backend cung cấp REST API cục bộ tại `http://127.0.0.1:8000/api` (OpenAPI JSON tại `/api/openapi.json`; chi tiết xem [docs/api.md](docs/api.md)):

| Method & Endpoint | Chức năng |
|---|---|
| `GET /api/health` | Kiểm tra tiến trình backend đang hoạt động |
| `GET /api/readiness` | Kiểm tra trạng thái sẵn sàng của extractor, schema và model |
| `GET /api/schema` | Trả về thông tin schema `pe_fusion5_v1` (2.269 đặc trưng, 5 nhóm) |
| `GET /api/models` | Liệt kê các mô hình hợp lệ trong `PELAB_MODEL_DIR` |
| `POST /api/analyses` | Tải tệp PE lên để phân tích bất đồng bộ |
| `POST /api/analyses/features` | Gửi vector đặc trưng dạng JSON để dự đoán |
| `GET /api/analyses` | Lấy danh sách lịch sử phân tích (có lọc và phân trang) |
| `GET /api/analyses/{id}` | Xem chi tiết một kết quả phân tích |
| `GET /api/analyses/{id}/explanation` | Lấy dữ liệu giải thích TreeSHAP của lượt phân tích |
| `GET /api/analyses/{id}/report` | Xuất báo cáo kết quả phân tích |
| `DELETE /api/analyses/{id}` | Xóa bản ghi phân tích khỏi lịch sử |
| `GET /api/experiments` | Liệt kê các lượt chạy thử nghiệm / đánh giá |

---

## Huấn luyện lại & Nghiên cứu

Toàn bộ pipeline nghiên cứu (audit dữ liệu, trích xuất `.npz`, chia tập chống rò rỉ dữ liệu, huấn luyện Optuna, tính Global SHAP, ablation và đánh giá trên tập độc lập) được đóng gói trong `research.cli`:

```powershell
# Xem danh sách đầy đủ các lệnh nghiên cứu
.\.venv\Scripts\python.exe -m research.cli --help

# Xem cấu hình thực nghiệm hiện tại (configs/research.json)
.\.venv\Scripts\python.exe -m research.cli show-config

# Kiểm tra tính toàn vẹn của một thư mục model
.\.venv\Scripts\python.exe -m research.cli check-model --model .\models\catboost-full-44008a8f8f
```

Ngoài ra, bạn có thể tham khảo kịch bản tự động hóa trong `run_training.ps1` và tài liệu chi tiết tại [docs/research.md](docs/research.md).

---

## Lưu ý an toàn khi kiểm thử mã độc

- **Trên máy thật (Host):** Chỉ sử dụng các tệp PE **đã biết chắc chắn lành tính** hoặc tệp JSON đặc trưng để kiểm thử phần mềm.
- **Khi phân tích mẫu nghi ngờ / mã độc thực tế:** Bắt buộc chạy toàn bộ ứng dụng (backend, frontend, trình duyệt và bộ mẫu) bên trong **máy ảo cô lập mạng** (ví dụ VMware Workstation đã tạo snapshot sạch trước đó, đặt `PELAB_ENVIRONMENT=vm-isolated`). Xem thêm hướng dẫn tại [docs/vmware.md](docs/vmware.md) và [docs/threat-model.md](docs/threat-model.md).

---

## Tài liệu kỹ thuật chi tiết

| Tài liệu | Nội dung |
|---|---|
| [docs/api.md](docs/api.md) | Mô tả chi tiết các endpoint REST API và mã lỗi |
| [docs/schema.md](docs/schema.md) | Chi tiết schema đặc trưng `pe_fusion5_v1` (2.269 chiều) |
| [docs/research.md](docs/research.md) | Phương pháp nghiên cứu, huấn luyện, Optuna, SHAP và ablation |
| [docs/reproducibility.md](docs/reproducibility.md) | Hướng dẫn tái lập kết quả thực nghiệm |
| [docs/threat-model.md](docs/threat-model.md) | Mô hình đe dọa và nguyên tắc cô lập an toàn |
| [docs/vmware.md](docs/vmware.md) | Quy trình thiết lập và vận hành an toàn trong VMware |
| [docs/windows-python.md](docs/windows-python.md) | Cài đặt Python 3.11 x64 trên Windows |
| [docs/ml-environment.md](docs/ml-environment.md) | Môi trường ML và cài đặt offline qua wheelhouse |
| [docs/references.md](docs/references.md) | Tài liệu tham khảo học thuật và nguồn công cụ |
| [docs/third-party.md](docs/third-party.md) | Danh sách thư viện bên thứ ba và giấy phép |
