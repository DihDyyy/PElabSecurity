# Kế hoạch mười tuần

| Tuần | Công việc | Đầu ra và điều kiện kiểm chứng |
|---|---|---|
| 1 | Chốt phạm vi, môi trường host, thiết kế mydealz và nguồn phụ thuộc | DESIGN, lock files, app trống chạy local, threat model; ghi mọi giới hạn môi trường |
| 2 | Schema thrember năm nhóm và kiểm toán dữ liệu | inspect-schema, group map, label policy; audit Dike do người vận hành chuẩn bị trong VM |
| 3 | Extraction dùng chung, provenance và split | Dike .npz/meta, checksum, dedup, holdout 20%, Stratified 5-Fold manifests |
| 4 | Baseline LightGBM/CatBoost CPU | TPE Optuna 30–50 trials, fold weights/early stopping, study/fold scores, OOF threshold |
| 5 | Model registry, suy luận và local TreeSHAP | Native artifacts/manifests, class/schema checks, additivity log-odds, metadata/SHAP web |
| 6 | Global SHAP và năm nhóm | Tập phân tích train có sampling rõ, mean abs SHAP, A/S/tỷ trọng, zero denominator handling |
| 7 | Retrained ablation | Full + bỏ từng nhóm, policy fixed/retune thống nhất, F1/AUC/FPR và Δ có nguồn |
| 8 | Giảm chiều SHAP/Pearson trong fold và latency | Masks/order đóng băng, tiêu chí giảm 30–50%/ΔF1<=0.01/FPR<1%, trade-offs và median/p95 thực |
| 9 | Đánh giá độc lập và hoàn thiện ứng dụng | Dike holdout, EMBER2024 PE nhị phân đã loại trùng toàn bộ Dike, báo metric undefined/CI, report và tests |
| 10 | Xuất gói sạch, chuyển VMware và quay demo | Fresh environment theo locks, schema/model/readiness check, snapshot/cô lập, video 7–10 phút, provenance và giới hạn đúng thực tế |

Các mốc thực nghiệm chỉ được đánh dấu đạt sau khi chạy dữ liệu thật và lưu artifact. Không thay dữ liệu/model giả để hoàn thành tiến độ.
