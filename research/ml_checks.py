"""Hợp đồng ML nhỏ chỉ trong RAM. Không lưu/đăng ký model hoặc đo chất lượng PE."""


def run_backend(algorithm):
    import numpy as np
    from research.training import fit_model, binary_context
    from backend.pelab.prediction import scores_and_margins
    from backend.pelab.explanation import tree_values, group_contributions
    X = np.asarray([[(i * (j + 1) + j * j) % (7 + j) for j in range(10)] for i in range(80)], dtype=np.float32)
    y = np.asarray([int(i % 5 >= 2) for i in range(80)], dtype=np.int8)
    params = {"n_estimators": 12, "num_leaves": 5, "min_child_samples": 2, "learning_rate": 0.2} if algorithm == "lightgbm" else {"iterations": 12, "depth": 3, "learning_rate": 0.2}
    context = binary_context(algorithm)
    model, _ = fit_model(algorithm, params, X, y, {"seed": 11, "threads": 1, "early_stopping_rounds": 3})
    assert context.class_order == [0, 1] and context.malware_class == 1
    if algorithm == "catboost":
        assert list(model.classes_) == context.class_order
    scores, margins = scores_and_margins(model, context, X[:8])
    phi, base, explained = tree_values(model, context, X[:8])
    assert phi.shape == (8, 10) and np.isfinite(phi).all() and np.isfinite(base)
    assert np.isfinite(scores).all() and np.isfinite(margins).all()
    np.testing.assert_allclose(explained, margins, rtol=0, atol=0)
    np.testing.assert_allclose(base + phi.sum(axis=1), margins, rtol=1e-4, atol=1e-5)
    # Binary raw margin là log-odds; so với score thực tế, không gọi là calibration.
    np.testing.assert_allclose(1 / (1 + np.exp(-margins)), scores, rtol=1e-6, atol=1e-7)
    groups = [{"id": f"software_group_{i}", "label": f"G{i}", "start": 2*i, "end_exclusive": 2*i+2} for i in range(5)]
    schema = {"dimension": 10, "groups": groups}
    for row in phi:
        values = group_contributions(row, schema)
        np.testing.assert_allclose(sum(g["signed_sum"] for g in values["groups"]), row.sum(), rtol=1e-8, atol=1e-8)
        np.testing.assert_allclose(sum(g["mean_absolute_sum"] for g in values["groups"]), abs(row).sum())
        if values["status"] == "available":
            assert abs(sum(g["magnitude_percent"] for g in values["groups"]) - 100) < 1e-8
    global_values = group_contributions(phi, schema)
    np.testing.assert_allclose(sum(g["mean_absolute_sum"] for g in global_values["groups"]), np.abs(phi).sum(axis=1).mean())
    zero = group_contributions(np.zeros((2, 10)), schema)
    assert zero["status"] == "no_nonzero_contribution"
    assert all(g["magnitude_percent"] is None for g in zero["groups"])
    return {"status": "passed", "algorithm": algorithm, "scope": "software_contract_only_in_ram",
            "class_mapping_checked": True, "shape": list(phi.shape), "finite_checked": True,
            "base_value_checked": True, "model_output": "raw", "unit": "log-odds",
            "additivity": {"rtol": 1e-4, "atol": 1e-5}, "five_groups_checked": True,
            "zero_denominator_checked": True, "model_saved": False, "pe_quality_evaluated": False}
