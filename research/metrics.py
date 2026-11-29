import math
import numpy as np


def evaluate_binary(y, scores, threshold):
    y, scores = np.asarray(y), np.asarray(scores, dtype=float)
    if y.ndim != 1 or scores.shape != y.shape or not np.isfinite(scores).all() or not set(y.tolist()) <= {0, 1}:
        raise ValueError("Nhãn/điểm đánh giá không hợp lệ.")
    predicted = scores >= threshold
    tn = int(np.sum((y == 0) & ~predicted))
    fp = int(np.sum((y == 0) & predicted))
    fn = int(np.sum((y == 1) & ~predicted))
    tp = int(np.sum((y == 1) & predicted))
    undefined = {}
    def ratio(name, a, b, reason):
        if not b:
            undefined[name] = reason
            return None
        return a / b
    metrics = {"accuracy": ratio("accuracy", tp + tn, len(y), "Tập rỗng."),
               "precision": ratio("precision", tp, tp + fp, "Không có mẫu dự đoán mã độc."),
               "recall": ratio("recall", tp, tp + fn, "Không có mẫu mã độc thật."),
               "f1": ratio("f1", 2 * tp, 2 * tp + fp + fn, "Không có mẫu mã độc thật hoặc dự đoán mã độc."),
               "fpr": ratio("fpr", fp, fp + tn, "Không có mẫu lành tính thật.")}
    roc = None
    if len(np.unique(y)) == 2:
        order = np.argsort(-scores, kind="stable")
        sorted_scores, sorted_y = scores[order], y[order]
        ends = np.r_[np.flatnonzero(sorted_scores[:-1] != sorted_scores[1:]), len(y) - 1]
        tpr = np.r_[0.0, np.cumsum(sorted_y)[ends] / np.sum(y == 1)]
        fpr = np.r_[0.0, (ends + 1 - np.cumsum(sorted_y)[ends]) / np.sum(y == 0)]
        metrics["roc_auc"] = float(np.trapezoid(tpr, fpr))
        thresholds = [None, *sorted_scores[ends].tolist()]
        # Lưu curve trên điểm score phân biệt; AUC tính trước việc lấy điểm vẽ.
        keep = np.unique(np.linspace(0, len(tpr) - 1, min(2000, len(tpr)), dtype=int))
        roc = [{"fpr": float(fpr[i]), "tpr": float(tpr[i]), "threshold": thresholds[i]} for i in keep]
    else:
        metrics["roc_auc"] = None
        undefined["roc_auc"] = "ROC-AUC cần cả hai lớp; sử dụng điểm liên tục khi tính được."
    n = fp + tn
    ci = None
    if n:
        z, p = 1.959963984540054, fp / n
        denominator = 1 + z * z / n
        centre = (p + z * z / (2 * n)) / denominator
        radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
        ci = {"method": "Wilson 95%", "lower": max(0.0, centre - radius), "upper": min(1.0, centre + radius), "benign_n": n,
              "notice": "Khoảng nhị thức theo mẫu; không loại bỏ sai lệch chọn mẫu hoặc phụ thuộc biến thể."}
    return {"metrics": metrics, "undefined": undefined, "confusion_matrix": [[tn, fp], [fn, tp]], "class_order": [0, 1],
            "class_counts": {"0": tn + fp, "1": tp + fn}, "n": len(y), "threshold": threshold, "roc": roc,
            "roc_plot_policy": "all distinct score thresholds, evenly subsampled to at most 2000 curve points; AUC uses full curve", "fpr_confidence_interval": ci}


def choose_threshold(y, scores):
    """Chỉ gọi trên OOF validation; O(n log n), tie chọn threshold cao hơn."""
    y, scores = np.asarray(y, dtype=int), np.asarray(scores, dtype=float)
    if set(y.tolist()) != {0, 1} or not np.isfinite(scores).all() or np.any((scores < 0) | (scores > 1)):
        raise ValueError("OOF cần cả hai lớp và điểm hữu hạn trong [0,1].")
    order = np.argsort(-scores, kind="stable")
    s, labels = scores[order], y[order]
    ends = np.r_[np.flatnonzero(s[:-1] != s[1:]), len(s) - 1]
    tp = np.cumsum(labels)[ends]
    fp = ends + 1 - tp
    fn = labels.sum() - tp
    f1 = 2 * tp / (2 * tp + fp + fn)
    best = int(np.argmax(f1))
    return float(s[ends[best]])
