import time
from .errors import LabError
from .prediction import scores_and_margins


def normalize_shap(values, expected, n, d, class_order, malware_class=1):
    import numpy as np
    if class_order != [0, 1] or malware_class not in class_order:
        raise LabError("EXPLANATION_FAILED", "Chưa xác định đúng lớp mã độc.", 500)
    positive = class_order.index(malware_class)
    if isinstance(values, list):
        if len(values) != len(class_order):
            raise ValueError("SHAP class list không đúng.")
        phi = np.asarray(values[positive], dtype=float)
        base = np.asarray(expected, dtype=float).reshape(-1)[positive]
    else:
        phi = np.asarray(values, dtype=float)
        if phi.shape == (n, d, len(class_order)):
            phi = phi[:, :, positive]
            base = np.asarray(expected, dtype=float).reshape(-1)[positive]
        elif phi.shape == (n, d):
            # Binary single-output của LightGBM/CatBoost giải thích raw positive margin.
            e = np.asarray(expected, dtype=float).reshape(-1)
            if len(e) != 1:
                raise ValueError("Expected value mơ hồ cho single-output SHAP.")
            base = e[0]
        else:
            raise ValueError("Shape SHAP chưa được hỗ trợ.")
    if phi.shape != (n, d) or not np.isfinite(phi).all() or not np.isfinite(base):
        raise ValueError("SHAP chứa shape hoặc số không hợp lệ.")
    return phi, float(base)


def tree_values(model, manifest, X):
    import numpy as np
    import shap
    explainer = shap.TreeExplainer(model, model_output="raw", feature_perturbation="tree_path_dependent")
    values = explainer.shap_values(X, check_additivity=True)
    phi, base = normalize_shap(values, explainer.expected_value, len(X), X.shape[1], manifest.class_order, manifest.malware_class)
    _, margins = scores_and_margins(model, manifest, X)
    if not np.allclose(base + phi.sum(axis=1), margins, rtol=1e-4, atol=1e-5):
        raise LabError("EXPLANATION_FAILED", "TreeSHAP không đạt kiểm tra additivity ở raw margin.", 500)
    return phi, base, margins


def group_contributions(phi, schema, selected=None):
    import numpy as np
    phi = np.asarray(phi, dtype=float)
    if phi.ndim == 1:
        phi = phi.reshape(1, -1)
    indices = list(range(schema["dimension"])) if selected is None else selected
    coverage = [i for g in schema["groups"] for i in range(g["start"], g["end_exclusive"])]
    if (phi.ndim != 2 or len(phi) == 0 or not np.isfinite(phi).all()
            or phi.shape[1] != len(indices) or len(set(indices)) != len(indices)
            or any(type(i) is not int or i < 0 or i >= schema["dimension"] for i in indices)
            or coverage != list(range(schema["dimension"]))):
        raise ValueError("Group SHAP không khớp selected indices.")
    group_values = []
    for group in schema["groups"]:
        mask = [i for i, original in enumerate(indices) if group["start"] <= original < group["end_exclusive"]]
        A = np.abs(phi[:, mask]).sum(axis=1)
        S = phi[:, mask].sum(axis=1)
        group_values.append((group, A, S))
    denominator = sum(float(A.mean()) for _, A, _ in group_values)
    return {"status": "no_nonzero_contribution" if denominator == 0 else "available",
            "groups": [{"id": g["id"], "label": g["label"], "mean_absolute_sum": float(A.mean()),
                        "signed_sum": float(S.mean()), "magnitude_percent": (100 * float(A.mean()) / denominator) if denominator else None}
                       for g, A, S in group_values],
            "definition": "A_g=sum(abs(phi_j)); S_g=sum(phi_j); global C_g=mean(A_g); tỷ trọng=100*C_g/sum(C_h)",
            "notice": "Tỷ trọng độ lớn không phải xác suất hoặc quan hệ nhân quả; chịu ảnh hưởng số chiều và tương quan."}


def explain_local(model, manifest, X, schema):
    import numpy as np
    started = time.perf_counter()
    phi, base, margins = tree_values(model, manifest, X)
    indices = manifest.selected_indices or list(range(schema["dimension"]))
    top = np.argsort(-np.abs(phi[0]), kind="stable")[:20]
    return {"status": "available", "model_output": "raw", "unit": "log-odds", "malware_class": manifest.malware_class,
            "base_value": base, "explained_output": float(margins[0]), "sum_shap": float(phi[0].sum()),
            "additivity_checked": True,
            "top_features": [{"index": indices[int(i)], "name": schema["feature_names"][indices[int(i)]],
                              "value": float(X[0, i]), "shap": float(phi[0, i])} for i in top],
            "group_shap": group_contributions(phi, schema, manifest.selected_indices),
            "shap_ms": (time.perf_counter() - started) * 1000,
            "hashing_notice": "Bin Imports/Sections có thể va chạm. Metadata DLL/API không được gán chắc chắn cho SHAP của một bin."}
