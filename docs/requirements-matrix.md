# Liên hệ đề cương — mã nguồn — kiểm chứng

“Chưa chạy dữ liệu” nghĩa không có artifact thực nghiệm được phát hành, không phải dùng số minh họa thay thế.

| Yêu cầu | Module | Lệnh/kiểm chứng | Artifact/kết quả |
|---|---|---|---|
| Thiết kế mydealz | DESIGN.md, frontend/src/styles.css | npm run build; component tests | DESIGN thực từ CLI cache, UI build |
| Web trống, không model | main.py, api.py, Overview/Analyze | test_missing_model_service_runs_empty_no_prediction | readiness degraded, counter=0, prediction=null |
| Health/readiness/local bind | api.py, CLI serve | check-readiness.cmd; HTTP smoke | docs/validation.md |
| Cấu hình portable dev/demo | config.py, scripts/*.cmd | portable_check; start-demo | relocation report, runtime zip |
| SQLite/history/filter/delete | repository.py, HistoryPage | test_repository_pagination_filters_sql_parameters_and_recovery | transaction/filters/pagination/recovery đã test |
| Upload limits/validation | api.py, extraction.py, Analyze | pytest API/contract/extraction, frontend tests | mã lỗi/cleanup thật |
| Parser/process timeout | processes.py, worker.py, jobs.py | test_timeout_kills_child_process, test_job_timeout_and_startup_cleanup | worker bị kết thúc, temp được dọn |
| Model manifest native | contracts.py, models.py | check-model; contract tests | class/mask/schema guards; model thật chưa có |
| Schema năm nhóm | schema.py, extraction.py | inspect-schema; nguồn/probe không PE | 2269 chiều đối chiếu nguồn; runtime lock chưa chạy |
| Dike audit/label/hash | research/data.py | audit-dike --help; audit-dike với dữ liệu riêng | audit.json sau khi người vận hành chạy |
| Dike feature-only có provenance | import_dike_features, validate_arrays | import-dike-features; test_feature_only_import_requires_label_and_schema_provenance | kiểm tra RAM; dữ liệu thật DATA_REQUIRED |
| Python 3.11/venv không phá môi trường cũ | python_env.py, setup.py, venv-python.cmd | setup.cmd dev; preflight.cmd; test_python_selection_refuses_wrong_version_and_preserves_old_venv | guard đã test; cài sạch blocked trong môi trường AI |
| Wheelhouse đúng nền tảng/checksums | wheelhouse.py, pelab-source sidecar | wheelhouse.cmd prepare/verify; test_wheelhouse_checks_platform_locks_checksum_and_extra_files | kiểm tra metadata/checksum bằng archive văn bản; cài thư viện thật chưa chạy |
| Roundtrip raw/production/stability | roundtrip.py, equivalence_worker | verify-equivalence --file PE_RIENG; compare_vectors unit tests | PE_INPUT_REQUIRED; không thay bằng text probe |
| Lỗi giải thích giữ prediction/capacity | jobs.py, api.py | test_prediction_survives_worker_failure_during_explanation; test_coordinator_keeps_capacity_when_cleanup_record_fails | software tests, không model/PE thật |
| Extract Dike dùng chung | extraction.py, extract_dike | extract-dike | .npz/.meta.json ngoài dự án; chưa chạy PE |
| EMBER raw/vector/layout/dedup | prepare_ember/source_layout | prepare-ember; test_ember_overlap_rechecked_at_evaluation | EMBER independent artifact sau chạy |
| Holdout/folds không leakage | splits.py, cross_validate | split; test_split_hash_overlap_and_ember_exclusion; CV spy | split manifest + OOF; contract đã test |
| LightGBM/CatBoost/TPE | training.py | train --algorithm both | native + manifest + study; chưa huấn luyện nghiên cứu |
| Local TreeSHAP/additivity | explanation.py, research/ml_checks.py | hai tests ML RAM có tên trong windows-python.md | lượt mới: blocked do thiếu stack 3.11; không thêm skip để báo đạt |
| Group/global SHAP | explanation.py, evaluation.py | global-shap; test_local_global_group_formulas_and_zero | công thức/zero đã test; global data chưa có |
| Retrained ablation đủ 5 nhóm | evaluation.ablation, train_run | ablation --policy fixed hoặc retune | 6 rows từ retrain, metrics/delta; chưa chạy dữ liệu |
| Selection SHAP/Pearson trong fold | training.shap_pearson_indices | reduce; CV spy kiểm tra train partition | masks/order + criteria + trade-offs sau chạy |
| Benchmark latency | evaluation.measure_latency | latency --help | median/p95 từng công đoạn sau chạy |
| Internal/independent metrics | metrics.py, evaluation.py, Evaluation | evaluate; metric edge/AUC/FPR tests | numeric contracts đạt; nghiên cứu chưa có |
| Metadata tabs | AnalysisDetail, extraction.extract | frontend result tests + PE riêng khi có | UI/API thật; PE E2E chưa có |
| Feature JSON | contracts.py, FeatureRequest, Analyze | contract tests; POST /analyses/features | schema/order/finite/provenance guards |
| Escape/report | reports.py, React text | report tests + result/export frontend test | JSON/CSV/HTML, không raw PE |
| Kiến thức offline | knowledge.ts, Knowledge | frontend build/test; đọc docs | nội dung tiếng Việt bundle local |
| Source/runtime không mẫu | scripts/package.py | export-source/export-runtime/scan-package | zip + audits nếu quét đạt |
| VMware và video | vmware.md, demo-video.md | checklist người vận hành trong VM | chưa có môi trường VM trong phiên này |

API thật: health, readiness, schema, models, tạo file analysis, tạo feature analysis, list/detail/explanation/delete/report, experiments list/detail và OpenAPI dưới /api. Không endpoint thực thi command, đọc path server tùy ý, tải/nạp model từ browser/URL hoặc tải binary gốc.
