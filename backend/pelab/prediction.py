import time
from .errors import LabError


def select_vector(vector, manifest):
    import numpy as np
    started = time.perf_counter()
    X = np.asarray(vector, dtype=np.float32)
    if X.ndim == 1:
        X = X.reshape(1, -1)
    if not np.isfinite(X).all():
        raise LabError("SCHEMA_MISMATCH", "Vector chứa số không hữu hạn.", 422)
    if manifest.selected_indices is not None:
        X = X[:, manifest.selected_indices]
    if X.shape[1] != manifest.input_features:
        raise LabError("SCHEMA_MISMATCH", "Vector sau mask không khớp model.", 422)
    return X, (time.perf_counter() - started) * 1000


def scores_and_margins(model, manifest, X):
    import numpy as np
    if manifest.algorithm == "lightgbm":
        scores = np.asarray(model.predict(X, num_threads=1), dtype=float).reshape(-1)
        margins = np.asarray(model.predict(X, raw_score=True, num_threads=1), dtype=float).reshape(-1)
    else:
        classes = list(model.classes_)
        if classes != manifest.class_order:
            raise LabError("MODEL_INVALID", "Class order thực tế không khớp manifest.", 409)
        positive = classes.index(manifest.malware_class)
        scores = np.asarray(model.predict_proba(X, thread_count=1))[:, positive]
        margins = np.asarray(model.predict(X, prediction_type="RawFormulaVal", thread_count=1)).reshape(-1)
    if not np.isfinite(scores).all() or not np.isfinite(margins).all() or np.any((scores < 0) | (scores > 1)):
        raise LabError("PREDICTION_FAILED", "Đầu ra mô hình không hợp lệ.", 500)
    return scores, margins


def predict(model, manifest, X):
    started = time.perf_counter()
    scores, margins = scores_and_margins(model, manifest, X)
    score, margin = float(scores[0]), float(margins[0])
    label = int(score >= manifest.threshold)
    return {"score": score, "raw_margin": margin, "threshold": manifest.threshold, "label": label,
            "label_text": manifest.label_mapping[str(label)], "calibrated": False,
            "score_description": "Điểm đầu ra mô hình chưa hiệu chuẩn; không phải độ chắc chắn dự đoán đúng.",
            "class_order": manifest.class_order, "model_id": manifest.model_id,
            "schema_id": manifest.schema_id, "schema_hash": manifest.schema_hash,
            "effective_schema_hash": manifest.effective_schema_hash,
            "feature_count": manifest.input_features, "inference_ms": (time.perf_counter() - started) * 1000}
