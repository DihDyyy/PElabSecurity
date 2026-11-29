# Kiểm chứng bàn giao — 31-10-2026

Tài liệu này phân biệt phần mềm đã chạy với nghiên cứu chưa có dữ liệu. Không có mẫu PE do người dùng cung cấp, model đã huấn luyện hoặc VMware trong phiên này.

## Đã chạy

| Kiểm tra | Kết quả thực tế |
|---|---|
| DESIGN.md | getdesign 0.6.26 từ cache chạy add mydealz, tạo file thật ở root; latest network bị EACCES |
| Frontend npm install | 220 gói cài offline từ tarballs thư viện đã có trong cache; package-lock được tạo |
| TypeScript + Vite build | Thành công, 2401 modules ở lần build đầu; frontend/dist có HTML/JS/CSS local |
| Vitest | 7 passed: empty/no model, disabled upload, size validation, backend error, empty evaluation, polling/result/export, stable API error |
| pytest | Vòng kiểm tra cuối: **34 passed, 2 skipped**; ML tests thiếu LightGBM/CatBoost. Có artifacts/pytest.xml, artifacts/verification.json và [bản tổng hợp trong gói](verification-summary.json) |
| FastAPI import/TestClient/SQLite | API thật khởi động không model/schema; không seed lịch sử/score; report/filters/recovery/timeout được test |
| HTTP smoke máy thật | 200 ở :8000/api/health, /api/readiness, /, /lich-su; :5173/ và :5173/api/health proxy 200 |
| Runtime readiness thực tế | service_ready=true, inference_ready=false, extractor.ready=false, schema.ready=false, models=[], analyses.total=0, frontend.built=true |
| Nguồn thrember | Ghim commit thật; AST + original methods trên text không PE với parser=None xác nhận 74+1282+224+177+256+256=2269; không chạy hashing path hoặc PE parser trên mẫu |

Các kiểm thử backend chạy bằng Python **3.14.0** có sẵn, venv kiểm tra riêng dùng thư viện web từ cache: FastAPI 0.128.0, Starlette 0.50.0, Pydantic 2.13.4/Core 2.46.4, Uvicorn 0.40.0, multipart 0.0.32. NumPy kiểm thử 2.4.4, pefile 2024.8.26. Đây **không** là xác nhận cài sạch toàn bộ khóa Python 3.11/NumPy 2.2.6. Bộ khóa target vẫn Python 3.11 để hỗ trợ SHAP 0.48/Numba 0.61.2 và CatBoost đã chọn.

## Chưa thực hiện / không khẳng định đã đạt

- Cài mới toàn bộ dependency locks trên Python 3.11: shell bị chặn outbound sockets, uv tải interpreter thất bại; cached scientific stack chưa có. Không sửa sandbox/quyền/antivirus để vượt chặn.
- Hai tests model nhỏ LightGBM/CatBoost + SHAP trong RAM: hiện skip vì thiếu thư viện; tests không ghi model vào registry.
- inspect-schema runtime bằng stack khóa và equivalence trên PE thật. Source/probe inspection không được gọi là PE E2E.
- Audit/trích xuất Dike thật, chuẩn hóa EMBER thật, TPE 30–50 trials, huấn luyện, ablation, reduction, global SHAP và latency thực nghiệm: chưa có dữ liệu người dùng; không tạo artifact thay thế.
- Accuracy/F1/AUC/FPR hoặc chất lượng tổng quát hóa: chưa đo; web không có các biểu đồ này khi trống.
- Visual browser/screenshot QA: tool inventory không có browser surface; đã dùng component tests/build/HTTP smoke, không giả nhận xem giao diện trong browser.
- Cài/chạy trong VMware và ghi video: người vận hành còn cần thực hiện theo hướng dẫn.

## Kiểm tra gói/tính di chuyển

Đã xuất và quét cả hai gói: source 103 entries, runtime 83 entries ở vòng kiểm toán cuối, không phát hiện mẫu PE/OLE, archive lồng hoặc cấu hình riêng theo các phép quét đã hiện thực. Runtime relocation/SPA/API smoke tại đường dẫn mới có dấu cách đạt, lịch sử vẫn rỗng và frontend build đầy đủ. Số entry có thể thay đổi khi người vận hành chủ động thêm model/tài liệu sau này; xem audit của đúng gói.

Sau khi xuất gói, xem `release/*.audit.json` và `artifacts/portable-check.json`. Những báo cáo này chỉ được tạo bởi lệnh đã chạy. Relocation check giải nén vào đường dẫn mới có dấu cách, dùng **interpreter/dependencies hiện có** để smoke API/SPA; không phải fresh dependency installation hoặc kiểm thử VMware.

Gói dùng allowlist; loại cache/công cụ, venv, node_modules, uploads, history/SQLite, .env, nghiên cứu .npz và model mặc định. Quét bytes và PE/OLE/embedded signatures, nested archives, long encoded strings và private paths. Kết quả “passed” chỉ được công bố sau bước scan thật, không phải vì lọc extension. Mọi kiểm toán chữ ký đều có giới hạn với encoding tùy ý; sản phẩm không có cơ chế tạo/tải mẫu.
