# Lượt xử lý Python 3.11 / ML — 31-10-2026

Run mới: `20261031T110244Z-c662c7`. **Chưa đạt nghiệm thu native ML** vì runtime 3.11 chưa có trong phạm vi kiểm tra và kênh tải bị chặn. Không tạo `.venv311`, không cài ML vào 3.14 và không nhận hai bài deselected là passed. [acceptance-status.json](acceptance-status.json) ghi snapshot trước export; `release/delivery-status.json` ghi thêm audit/relocation của đúng ZIP mới theo hash.

| Mục mới | Bằng chứng và kết quả |
|---|---|
| Interpreter | `py -0p` chỉ liệt kê interpreter 3.14; `py -3.11 --version` exit **103**. Kiểm tra cấu hình PELAB, thư mục cài chuẩn/manager, registry 3.11, app package liên quan và uv offline không tìm thấy 3.11. Không suy ra toàn bộ máy người dùng không có 3.11. |
| Install Manager | `pymanager` không tìm được trong PATH/alias đã kiểm tra; không giả gọi py install với launcher cũ. |
| Tải runtime chính thức | Một lượt curl đến installer x64 python.org, retry 0, timeout hữu hạn: exit **7**, “Failed to connect ... Bad access”. Kênh Node HEAD trả **connect EACCES**. Không có runtime tải/cài thành công, không retry vô hạn. |
| Phiên bản target thực tế | **Chưa có** Python 3.11 hoặc dependencies 3.11 đã cài. Observer phần mềm: Python 3.14.0, NumPy 2.4.4, pefile 2024.8.26; không có LightGBM/CatBoost/SHAP. Đây không phải stack khóa. Bảng expected/observed đầy đủ nằm trong JSON. |
| LightGBM–TreeSHAP | **blocked**, tests_executed=false. Node ID và lệnh cần chạy đã ghi, chưa fit hoặc đo additivity native. |
| CatBoost–TreeSHAP | **blocked**, tách riêng LightGBM; không có model/SHAP giả. |
| Hồi quy backend độc lập | **53 passed, 2 deselected**, bằng Python 3.14 hiện có, `backend-regression-after-fix.xml`. Hai bài deselected là native ML, không được cộng vào số passed. |
| Frontend/build/HTTP | **8 passed**, TypeScript/Vite build và API/SPA/assets/proxy đạt trong child run software-regression. Không đổi frontend source hoặc DESIGN.md. |
| Bảo toàn schema/locks | Đối chiếu source ZIP trước: schema builder, extraction adapter, schema-spec, UI/mydealz và locks giữ nguyên. Không đổi 2269 chiều hoặc commit; runtime schema hash vẫn chưa kiểm chứng bằng 3.11. |

Các phần thực sự sửa trong lượt này:

- Bootstrap ưu tiên PELAB_PYTHON, truy vấn Install Manager bằng pymanager list rồi mới launcher cũ; không tự tải khi chỉ tìm runtime. Script install-python311 dùng manager khi có, trả blocked rõ ràng khi thiếu.
- Setup có `--ml-only`: vẫn dùng các pins dev hiện có và pip check, nhưng tách source thrember/schema/npm ra khỏi mục tiêu unit ML. Receipt phân biệt ML-only và extractor readiness.
- verify-ml / preflight --ml-only kiểm tra venv 3.11 x64 cô lập, metadata, native imports và chạy riêng hai node pytest thật, có JUnit/lệnh/versions theo backend. Không công nhận 0 bài hoặc skipped là passed; yêu cầu regression bị blocked không được trả exit 0.
- Sửa batch UTF-8/LF bị CMD đọc sai; chuẩn hóa CRLF. Sửa trường hợp đường dẫn PELAB_PYTHON không tồn tại mà block CMD lồng nhau trả sai exit code, chuyển sang labels rõ ràng. Kiểm thử thực trên CMD với đường dẫn có dấu cách vẫn giữ assertion và bảo toàn môi trường cũ.
- Thêm **7 bài kiểm tra điều phối môi trường/CLI** (spy/JUnit metadata và CMD thật), không phải bảy mô hình ML. Lượt đầu có 1 failure, 51 passed; đã lưu `backend-before-bootstrap-return-fix.*`, sửa lỗi và chạy lại toàn bộ phần backend độc lập đạt 53 passed. Các kết quả trước giữ nguyên mốc.

PE thật, DikeDataset training, EMBER2024, global SHAP/ablation/reduction theo dữ liệu thật và VMware tiếp tục chưa kiểm chứng. Các lệnh tối thiểu để làm tiếp trên Windows được phép có Internet nằm trong [ml-environment.md](ml-environment.md). Sau thay đổi scripts/docs, source/runtime được xuất và quét lại; kết quả chính xác đọc sidecars và delivery-status theo SHA, không dùng hash report trước cho ZIP mới.

Report trước giữ ở [history/2026-10-31-before-python311-validation.md](history/2026-10-31-before-python311-validation.md), [JSON trước](history/2026-10-31-before-python311-status.json). Nội dung dưới đây thuộc run trước, không phải nghiệm thu ML mới.

---

# Kiểm chứng lượt tiếp tục — 31-10-2026

Run mới: `20261031T091335Z-6ca766`. Bằng chứng đầy đủ ở `artifacts/acceptance/20261031T091335Z-6ca766/status.json` và các log/JUnit/JSON cùng thư mục. [acceptance-status.json](acceptance-status.json) là snapshot trước export, đã bỏ đường dẫn máy phát triển; `release/delivery-status.json` bổ sung audit và relocation của ZIP cuối cùng theo SHA-256. Các log không được đưa vào ZIP vì có thể chứa đường dẫn môi trường; không chứa bytes PE.

Report trước được giữ nguyên ở [history/2026-10-31-prior-validation.md](history/2026-10-31-prior-validation.md), [JSON trước](history/2026-10-31-prior-verification-summary.json) và snapshots `prior-*` trong run. Các số **34 passed/2 skipped và 7 frontend** là lịch sử, không phải số mới. `verification-summary.json` cũ giữ mốc của report trước.

## Những thiếu sót đã sửa

- Setup cũ chưa kiểm tra phiên bản/cách cô lập của venv đã có. Thêm chọn `PELAB_PYTHON`/`PELAB_VENV`, guard 3.11 x64, giữ môi trường cũ, logs/receipt, preflight và wheelhouse có nền tảng/checksums/provenance. Script runtime/dev/export/readiness dùng cùng venv đã chọn.
- Nhãn dataset bị ép int8 trước validation có thể đổi .2 thành 0 hoặc làm tràn số. Kiểm tra trước cast và đối chiếu dtype/rows/class/type counts/provenance khi load. Thêm đường nhập **Dike feature-only** có schema và nguồn nhãn rõ ràng.
- Sampling EMBER trước khi biết hết hash mâu thuẫn có thể bị thiếu/lệch. Đổi thành kiểm kê/lọc trước, vector hóa/reservoir sau; giới hạn từng dòng từ stream, kiểm tra checksum input không đổi.
- Giảm chiều so với OOF reference có thể khác cap số cây. Huấn luyện/CV lại full đối chứng cùng fixed budget; UI hiển thị đối chứng khi có và đọc tiêu chí từ run, không dùng số cố định thay cấu hình.
- Roundtrip trước đây chỉ so hai cách vector hóa của cùng block. Thêm đối chiếu adapter production parse mới nhiều lần, dtype/finite/group boundaries/tolerance/stability, JSON chỉ thống kê; thiếu PE trả `PE_INPUT_REQUIRED`.
- Củng cố schema/manifest/group partition và native binary objective; hỗ trợ provenance thrember wheel offline mà không giả direct_url. inspect-schema không tự ghi đè hash khác.
- Worker/IPC lỗi lúc giải thích vẫn giữ prediction; lỗi ghi cleanup không làm mất slot hoặc chết coordinator. Cleanup multipart luôn được đi tới kể cả close lỗi.
- Công cụ HTTP smoke cũ có thể dừng venv redirector trước Python con trên Windows, giữ service.lock. Chuyển sang process spawn có PID quản lý đúng và terminate/join. jsdom thiếu ResizeObserver được bổ sung trong test setup; Recharts vẫn render thật trong test.
- Audit ZIP thêm drive paths/entry trùng trên Windows, kiểm tra manifest từng entry và SHA-256/kích thước chính ZIP.

## Kiểm tra mới đã chạy

| Mục | Kết quả và phạm vi thực tế |
|---|---|
| Python tìm kiếm/cài sạch | **blocked — BLOCKED_ENVIRONMENT**. Launcher chỉ đăng ký 3.14 trong phạm vi kiểm tra; uv offline không tìm 3.11. Một lượt tải giới hạn, không retry vô hạn, thất bại WinError 10013. Không suy ra toàn bộ máy người dùng chỉ có 3.14. |
| Guard setup | **passed**: setup.cmd dev dừng exit 3 khi thiếu 3.11, không dùng 3.14 thay thế. Unit tests bảo toàn thư mục môi trường cũ. |
| Backend | **46 passed, 2 deselected**, không skipped trong lượt `-m "not ml"`. `backend-tests.xml`, `backend_tests.log`. Kiểm tra API/SQLite, worker timeout/cleanup, schema/vector, class/mask, metrics/leakage, report và các regression mới. |
| Frontend | **8 passed**, không pending/failed: `frontend-tests.json`. Thêm kiểm tra tiêu chí giảm chiều/đối chứng từ contract RAM; không seed kết quả trong app. |
| TypeScript/Vite | **passed**: `frontend_build.log`, frontend/dist gồm asset local. Không đổi DESIGN.md hoặc bộ thư viện frontend. |
| API/SPA/proxy HTTP | **passed**: backend thật ở 127.0.0.1:8000, Vite 127.0.0.1:5173, health/readiness, assets JS/CSS thực, SPA /lich-su, API lạ 404, proxy /api/health, SQLite/history/experiments thực sự trống. `http-smoke.json`. |
| Trạng thái thiếu model | service_ready=true; inference_ready=false; models=[]; analyses.total=0; experiment_count=0. Extractor/schema chưa ready trong môi trường này. Không có nhãn mặc định hoặc số liệu thay thế. |
| CLI/compile | **27 lệnh --help exit 0**, gồm mọi subcommand nghiên cứu và bảy module script; compileall passed. `cli-help-commands.json`, `compileall.log`. |
| Source/schema probe | **passed trong phạm vi source/text không PE**: sáu khối = 2269, full declared=2568. Chạy trên source chính thức đã lưu cache, không nhận byte-identical với distribution cài mới và không chạy hashing path/PE thật. `source-probe.json`. |
| Visual browser | **not_run — BROWSER_UNAVAILABLE**. `cua.getState()` trả apps=[], browsers=[]; không nhận đã mở browser/screenshot QA. |

Các kiểm tra phần mềm độc lập chạy bằng **Python 3.14.0** trong venv kiểm tra có `include-system-site-packages=true`, thư viện web từ cache, NumPy 2.4.4, pefile 2024.8.26. Đây **không** là venv target cô lập hoặc nghiệm thu ML. Các pins target giữ nguyên: Python 3.11 x64, NumPy 2.2.6, pefile 2024.8.26, sklearn 1.6.1, LightGBM 4.6.0, CatBoost 1.2.8, SHAP 0.48.0, Optuna 4.3.0 và commit thrember đã ghi trong schema.md/locks.

Trong quá trình sửa đã có lượt test lỗi do contract schema cũ, thư mục tmp pytest bị chặn, jsdom thiếu ResizeObserver và công cụ smoke giữ khóa Windows. Đã chẩn đoán/sửa, chạy lại phần bị ảnh hưởng. `before-final-fixes-status.json`, `frontend-before-resize-fix.json`, `http-before-process-fix.log` lưu các lần lỗi gần nhất; không trình bày chúng là kết quả passed. Lượt backend cuối không cần chạy lại khi chỉ sửa harness frontend/HTTP/docs.

## Chưa xác nhận, không thay bằng số minh họa

| Mục | Trạng thái |
|---|---|
| Python 3.11 clean install + native imports đúng locks | **blocked**, chưa có interpreter/mạng phù hợp trong môi trường AI. |
| LightGBM RAM + TreeSHAP | **blocked**, chưa chạy backend này trong 3.11 đủ dependencies. Test không còn importorskip; xem tên/lệnh thật ở windows-python.md. |
| CatBoost RAM + TreeSHAP | **blocked**, tách riêng LightGBM; không gọi model số nhỏ là chất lượng phát hiện PE. |
| Runtime inspect-schema/hash | **blocked**. Không công bố một hash giả từ probe; inspect-schema phải chạy trên stack đúng khóa. Schema JSON cũ khác hash phải được kiểm tra trước --replace. |
| Roundtrip PE thật | **blocked — PE_INPUT_REQUIRED**. Chưa có PE riêng được cung cấp. Đã kiểm tra missing-input CLI trả JSON blocked/exit 3; không coi đó là PE E2E. |
| Model thật/inference PE hoặc vector thật | **blocked — MODEL_REQUIRED**. Chưa có model native/dữ liệu feature thật cấu hình cho lượt này. |
| Dike training/Optuna/global SHAP/ablation/reduction/latency | **blocked — DATA_REQUIRED/MODEL_REQUIRED**. Code và guards đã kiểm tra độc lập; chưa tạo artifact nghiên cứu, không báo F1/FPR/latency. |
| EMBER2024 độc lập | **blocked — DATA_REQUIRED**. Không có dữ liệu PE/feature độc lập đã chuẩn hóa, không dùng test RAM thay đánh giá này. |
| Chuẩn bị/cài wheelhouse thật | **blocked**. Unit tests metadata/checksum dùng archive văn bản; không phải một lượt cài ML offline thành công. |
| start-demo.cmd bằng venv 3.11 và VMware | Entry point target **blocked**, VMware **not_run — VMWARE_NOT_RUN**. HTTP CLI trên 3.14/relocation không chứng minh hai mục này. |

## Gói cuối và tính di chuyển

Hai ZIP được tạo lại bằng exporter hiện có đã củng cố: `release/pe-insight-lab-source.zip`, `release/pe-insight-lab-runtime.zip`. Source giữ source/locks/DESIGN/docs/tests; runtime giữ frontend/dist, backend/research/contracts/scripts/locks/docs. Không có PE mẫu, dữ liệu NPZ/raw, uploads, history, `.env` riêng, cache, venv, node_modules hoặc model mặc định trong allowlist.

**Kết quả của đúng ZIP cuối cùng** phải đọc từ `release/pe-insight-lab-source.audit.json`, `release/pe-insight-lab-runtime.audit.json` và `release/delivery-status.json`: mỗi audit ghi hash/kích thước ZIP, số entry, kết quả content/signature/manifest. Không ghép audit cũ với ZIP mới dựa vào tên. Relocation report giữ hash runtime đã test; giải nén sang đường dẫn mới có dấu cách, TestClient và HTTP demo CLI/SPA/assets thực bằng dependencies hiện có. Không sao chép venv/node_modules, không nhận đã cài sạch hay chạy VMware. Scanner có giới hạn với encoding tùy ý; không mô tả là chứng minh toán học không có mọi payload có thể tưởng tượng.

## Chạy lại trên máy người vận hành

Theo [windows-python.md](windows-python.md): chọn Python 3.11 x64, setup dev, preflight và acceptance; build/export, portable_check. Không cần PE để hoàn tất kiểm thử phần mềm/ML RAM. Sau đó cung cấp dữ liệu ngoài project, chạy [research.md](research.md), kiểm tra model native và readiness. PE chưa rõ/mã độc chỉ trong VM theo [vmware.md](vmware.md); các bước còn thiếu vẫn phải có bằng chứng thật trước khi gọi đã đạt.
