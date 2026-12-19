import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from functools import lru_cache
import numpy as np
from backend.pelab.config import ROOT
from backend.pelab.errors import LabError
from backend.pelab.extraction import vectorize_raw
from backend.pelab.processes import run_isolated
from backend.pelab.schema import build_schema, declared_default_layout
from backend.pelab.util import contained, digest, file_hash, now, read_json, write_json
from backend.pelab.worker import extraction_worker, validation_worker


def external_path(path, exists=True):
    p = Path(path).expanduser().resolve()
    if contained(ROOT, p):
        raise ValueError("Dữ liệu nghiên cứu/PE phải nằm ngoài thư mục dự án/phát hành.")
    if exists and not p.exists():
        raise ValueError(f"Không tìm thấy đường dẫn dữ liệu do người vận hành cung cấp: {p}")
    return p


def load_config(path):
    config = read_json(path)
    if type(config.get("seed")) is not int or config.get("folds", 0) < 2 or config.get("holdout_fraction") != 0.2:
        raise ValueError("Cấu hình cần seed nguyên, folds>=2 và holdout_fraction=0.2.")
    if not 30 <= config.get("trials", 0) <= 50 or not 1 <= config.get("threads", 0) <= 64:
        raise ValueError("Nghiên cứu chính cần 30–50 Optuna trials và threads hợp lệ.")
    policy = config["label_policy"]
    if policy.get("conflicts") != "exclude" or not 0 <= policy.get("threshold", -1) <= 1:
        raise ValueError("Label policy phải công khai ngưỡng [0,1] và exclude hash mâu thuẫn.")
    interval = policy.get("ambiguous_interval")
    if interval is not None and (len(interval) != 2 or not 0 <= interval[0] <= interval[1] <= 1):
        raise ValueError("ambiguous_interval cần [lower,upper] trong [0,1] hoặc null.")
    if not 0 < config.get("pearson_threshold", 0) <= 1 or any(not 0 < f < 1 for f in config.get("retained_fractions", [])):
        raise ValueError("Cấu hình giảm chiều không hợp lệ.")
    if config.get("threshold_policy") != "max_f1_oof":
        raise ValueError("Threshold policy được hỗ trợ: max_f1_oof.")
    return config


def label_value(malice, policy):
    value = float(malice)
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Malice ngoài [0,1].")
    interval = policy.get("ambiguous_interval")
    if interval and interval[0] <= value <= interval[1]:
        return None
    return int(value > policy["threshold"])


def audit_dike(root, label_paths, output, config, environment, timeout=30, max_bytes=20 * 1024 * 1024):
    root = external_path(root)
    if environment not in {"host-known-benign", "vm-isolated"}:
        raise ValueError("Phải khai báo môi trường kiểm toán.")
    labels, label_issues, invalid_label_hashes = defaultdict(list), [], set()
    for path in label_paths:
        path = external_path(path)
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if not {"hash", "malice"}.issubset(reader.fieldnames or []):
                raise ValueError("CSV Dike cần cột hash, malice đúng bản được cung cấp; không suy nhãn theo thư mục.")
            for line, row in enumerate(reader, 2):
                sha = str(row["hash"]).lower().strip()
                try:
                    if not re.fullmatch(r"[a-f0-9]{64}", sha):
                        raise ValueError("Hash không hợp lệ.")
                    binary = label_value(row["malice"], config["label_policy"])
                    labels[sha].append({"label": binary, "malice": float(row["malice"]), "label_source": str(path), "row": line})
                except (ValueError, TypeError):
                    label_issues.append({"source": str(path), "row": line, "hash": sha, "reason": "invalid_label"})
                    if re.fullmatch(r"[a-f0-9]{64}", sha):
                        invalid_label_hashes.add(sha)
    if environment == "host-known-benign" and any(x["label"] == 1 for values in labels.values() for x in values):
        raise ValueError("Nhãn cho thấy có mã độc. Không đọc tập PE này trên host; kiểm toán trong VM.")
    files = sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    rows, counts, hashes = [], Counter(), defaultdict(list)
    # AUTO_PATCH_DIKE_READ_ERRORS_V1
    for path in files:
        counts["input_files"] += 1
        item = {"path": str(path), "sha256": None, "size": None}

        # Record files that Windows security prevents us from reading.
        # Never attempt to bypass Defender or restore blocked samples.
        try:
            item["size"] = path.stat().st_size
            sha = file_hash(path)
            item["sha256"] = sha
        except OSError as exc:
            item.update(
                status="read_error",
                error={
                    "type": type(exc).__name__,
                    "errno": exc.errno,
                    "message": str(exc)
                },
                label_status="unverifiable_label",
                label_sources=[],
                accepted=False
            )
            counts["read_error"] += 1
            counts["unverifiable_label"] += 1
            rows.append(item)
            continue
        try:
            item.update(run_isolated(validation_worker, (str(path), max_bytes), timeout))
            if item.get("observed_sha256", sha) != sha:
                item["status"] = "file_changed"
        except LabError as exc:
            if exc.code == "EXTRACTOR_NOT_READY":
                raise
            item.update(status="parser_failed", error=exc.as_dict())
        counts[item["status"]] += 1
        sources = labels.get(sha, [])
        decisions = {x["label"] for x in sources}
        if sha in invalid_label_hashes:
            item["label_status"] = "invalid_label"
        elif not sources:
            item["label_status"] = "missing_label"
        elif len(decisions) > 1 or len({x["malice"] for x in sources}) > 1:
            item["label_status"] = "conflicting_label"
        elif decisions == {None}:
            item["label_status"] = "ambiguous_label"
        else:
            item.update(label_status="labelled", label=sources[0]["label"], malice=sources[0]["malice"])
        item["label_sources"] = sources
        counts[item["label_status"]] += 1
        hashes[sha].append(item)
        rows.append(item)
    for sha, group in hashes.items():
        eligible = [r for r in group if r["status"] == "valid_pe" and r["label_status"] == "labelled"]
        for i, row in enumerate(eligible):
            row["accepted"] = i == 0
            if i:
                row["exclusion_reason"] = "duplicate_hash"
        for row in group:
            row.setdefault("accepted", False)
    accepted = [r for r in rows if r["accepted"]]
    counts["duplicate_files"] = sum(len(v) - 1 for v in hashes.values())
    counts["accepted_unique_pe"] = len(accepted)
    if environment == "host-known-benign" and any(r.get("label") == 1 for r in accepted):
        raise ValueError("Không kiểm toán tập có nhãn mã độc trên host. Chuẩn bị/xử lý Dike gốc trong VM; host chỉ dùng dữ liệu biết lành tính.")
    result = {"format_version": 1, "role": "DikeDataset", "created_at": now(), "environment": environment,
              "label_policy": config["label_policy"], "counts": dict(counts), "label_issues": label_issues,
              "stages": [{"name": "before_filter", "n": len(rows)}, {"name": "valid_pe", "n": sum(r["status"] == "valid_pe" for r in rows)},
                         {"name": "valid_pe_with_clear_label", "n": sum(r["status"] == "valid_pe" and r["label_status"] == "labelled" for r in rows)},
                         {"name": "deduplicated", "n": len(accepted)}],
              "label_files": [{"sha256": file_hash(p), "path": str(Path(p).resolve())} for p in label_paths], "records": rows,
              "scope": "Chỉ các đường dẫn được chỉ định; số lượng thực tế, không suy nhãn từ tên tệp."}
    write_json(output, result)
    return result


def validate_arrays(X, y, hashes, types, schema):
    X, y = np.asarray(X), np.asarray(y)
    hashes, types = np.asarray(hashes), np.asarray(types)
    if (y.ndim != 1 or len(y) == 0 or X.shape != (len(y), schema["dimension"])
            or X.dtype.kind not in "fiu" or not np.isfinite(X).all()
            or y.dtype.kind not in "iu" or not set(y.tolist()) <= {0, 1}
            or hashes.shape != y.shape or types.shape != y.shape
            or len(set(hashes.tolist())) != len(y)
            or any(not isinstance(h, str) or not re.fullmatch(r"[a-f0-9]{64}", h) for h in hashes.tolist())
            or any(t not in {"Win32", "Win64", ".NET", "Dot_Net"} for t in types.tolist())):
        raise ValueError("Dữ liệu không đúng schema, nhãn nguyên nhị phân, loại PE hoặc chưa khử hash trùng.")


def save_dataset(path, X, y, hashes, types, schema, role, provenance):
    path = Path(path)
    if path.suffix != ".npz":
        raise ValueError("Dataset artifact phải có đuôi .npz.")
    validate_arrays(X, y, hashes, types, schema)  # Trước ép kiểu; .2 không được biến thành nhãn 0.
    X = np.asarray(X, dtype=np.float32)
    y = np.asarray(y, dtype=np.int8)
    if not np.isfinite(X).all() or role not in {"DikeDataset", "EMBER2024-independent"} or not isinstance(provenance, dict) or not provenance:
        raise ValueError("Role/provenance hoặc giá trị sau float32 không hợp lệ.")
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, X=X, y=y, hashes=np.asarray(hashes, dtype="U64"), types=np.asarray(types, dtype="U20"))
    meta = {"format_version": 1, "role": role, "created_at": now(), "schema_id": schema["schema_id"], "schema_hash": schema["schema_hash"],
            "dimension": X.shape[1], "rows": len(y), "class_counts": dict(Counter(str(int(v)) for v in y)), "type_counts": dict(Counter(types)),
            "data_sha256": file_hash(path), "provenance": provenance}
    write_json(path.with_suffix(".meta.json"), meta)
    return meta


def load_dataset(path, schema):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"Chưa có dataset artifact: {path}")
    meta = read_json(path.with_suffix(".meta.json"))
    if (meta["schema_hash"] != schema["schema_hash"] or meta.get("schema_id") != schema["schema_id"]
            or meta["data_sha256"] != file_hash(path) or meta.get("role") not in {"DikeDataset", "EMBER2024-independent"}
            or not isinstance(meta.get("provenance"), dict) or not meta["provenance"]):
        raise ValueError("Dataset hash/schema không khớp.")
    with np.load(path, allow_pickle=False) as f:
        X, y, hashes, types = [f[k].copy() for k in ("X", "y", "hashes", "types")]
    validate_arrays(X, y, hashes, types, schema)
    if (X.dtype != np.dtype("float32") or y.dtype != np.dtype("int8")
            or meta.get("dimension") != X.shape[1] or meta.get("rows") != len(y)
            or meta.get("class_counts") != dict(Counter(str(int(v)) for v in y))
            or meta.get("type_counts") != dict(Counter(types.tolist()))):
        raise ValueError("Dataset metadata/dtype không khớp nội dung đã đo.")
    return X, y, hashes, types, meta


def extract_dike(audit_path, output, schema, timeout=120, max_bytes=20 * 1024 * 1024, environment=None):
    audit = read_json(audit_path)
    if audit.get("role") != "DikeDataset":
        raise ValueError("Cần audit manifest DikeDataset.")
    if environment != audit.get("environment"):
        raise ValueError("Môi trường trích xuất cần được khai báo và khớp audit manifest.")
    if environment == "host-known-benign" and any(r.get("accepted") and r.get("label") == 1 for r in audit["records"]):
        raise ValueError("Không đọc mẫu có nhãn mã độc trên máy thật; chuyển cả ứng dụng vào VM.")
    X, y, hashes, types, failures = [], [], [], [], []
    for row in audit["records"]:
        if not row.get("accepted"):
            continue
        path = external_path(row["path"])
        if file_hash(path) != row["sha256"]:
            failures.append({"sha256": row["sha256"], "code": "FILE_CHANGED_AFTER_AUDIT"})
            continue
        try:
            result = run_isolated(extraction_worker, (str(path), schema, max_bytes), timeout)
            if result["metadata"]["sha256"] != row["sha256"]:
                failures.append({"sha256": row["sha256"], "code": "FILE_CHANGED_DURING_EXTRACTION"})
                continue
            X.append(result["vector"])
            y.append(row["label"])
            hashes.append(row["sha256"])
            types.append(row["pe_type"])
        except LabError as exc:
            failures.append({"sha256": row["sha256"], "error": exc.as_dict()})
    if not X:
        raise ValueError("Không có PE trích xuất thành công; không tạo dataset vector 0.")
    return save_dataset(output, X, y, hashes, types, schema, "DikeDataset", {"audit_manifest_hash": file_hash(audit_path), "label_policy": audit["label_policy"],
                        "environment": audit["environment"], "before_extraction": sum(r.get("accepted", False) for r in audit["records"]),
                        "after_extraction": len(X), "failures": failures})


@lru_cache(maxsize=1)
def source_layout():
    blocks = declared_default_layout()
    offset = blocks[-1]["end_exclusive"]
    schema = build_schema()
    content = {"layout_id": "thrember-v3-default@" + schema["commit"], "dimension": offset, "blocks": blocks,
               "source_file_sha256": schema["source_file_sha256"], "versions": schema["versions"], "dtype": "float32"}
    return {**content, "layout_hash": digest(content)}


def select_source_vector(vector, layout, schema):
    official = source_layout()
    if layout != official:
        raise ValueError("Layout nguồn chưa được xác minh theo implementation chính thức. Không dùng số chiều để đoán layout.")
    vector = np.asarray(vector, dtype=np.float32)
    if vector.shape != (layout["dimension"],) or not np.isfinite(vector).all():
        raise ValueError("Vector nguồn sai chiều hoặc chứa NaN/Infinity.")
    by_class = {b["class"]: b for b in layout["blocks"]}
    return np.concatenate([vector[by_class[b["class"]]["start"]:by_class[b["class"]]["end_exclusive"]] for b in schema["blocks"]])


def json_rows(paths):
    """Đọc có giới hạn ngay từ stream; không đọc nguyên một dòng khổng lồ vào RAM."""
    limit = 4 * 1024 * 1024
    def reject(_):
        raise ValueError("NaN/Infinity không hợp lệ.")
    for path in paths:
        with Path(path).open("rb") as stream:
            line_no = 0
            while True:
                line = stream.readline(limit + 1)
                if not line:
                    break
                line_no += 1
                if len(line) > limit:
                    raise ValueError(f"{Path(path).name}:{line_no}: dòng JSON vượt 4 MiB.")
                try:
                    row = json.loads(line.decode("utf-8-sig"), parse_constant=reject)
                    if not isinstance(row, dict):
                        raise ValueError("Mỗi dòng phải là JSON object.")
                    yield path, line_no, row, None
                except (ValueError, TypeError) as exc:
                    yield path, line_no, None, str(exc)


def feature_inventory(paths, excluded=()):
    """Chốt hash/nhãn/loại PE trước sampling; mâu thuẫn cuối file vẫn bị loại toàn bộ."""
    seen, conflicts, counts, issues = {}, set(), Counter(), []
    for path, line, row, error in json_rows(paths):
        counts["input_rows"] += 1
        if error:
            counts["invalid_rows"] += 1
            if len(issues) < 1000:
                issues.append({"file": Path(path).name, "line": line, "reason": error[:300]})
            continue
        sha = str(row.get("sha256", "")).lower()
        pe_type = "Dot_Net" if row.get("file_type") == ".NET" else row.get("file_type")
        if not re.fullmatch(r"[a-f0-9]{64}", sha):
            counts["invalid_hash"] += 1
        elif sha in excluded:
            counts["excluded_dike_hash_overlap"] += 1
        elif pe_type not in {"Win32", "Win64", "Dot_Net"}:
            counts["excluded_non_windows_pe"] += 1
        elif type(row.get("label")) is not int or row["label"] not in (0, 1):
            counts["excluded_unclear_label"] += 1
            conflicts.add(sha)
        else:
            identity = (row["label"], pe_type)
            if sha in seen and seen[sha] != identity:
                conflicts.add(sha)
            elif sha in seen:
                counts["excluded_duplicate_hash"] += 1
            else:
                seen[sha] = identity
    counts["conflicting_hashes"] = len(conflicts)
    eligible = {h: identity for h, identity in seen.items() if h not in conflicts}
    counts["eligible_unique_before_vectorization"] = len(eligible)
    return eligible, counts, issues, sorted(conflicts)


def prepare_features(inputs, output, schema, role, provenance, vectorizer, excluded=(), per_stratum=None, seed=2025):
    paths = [external_path(p) for p in inputs]
    before = [file_hash(p) for p in paths]
    eligible, counts, issues, conflicts = feature_inventory(paths, excluded)
    rng, consumed, strata = np.random.default_rng(seed), set(), defaultdict(list)
    for path, line, row, error in json_rows(paths):
        if error:
            continue
        sha = str(row.get("sha256", "")).lower()
        if sha not in eligible or sha in consumed:
            continue
        try:
            vector = np.asarray(vectorizer(row), dtype=np.float32)
            if vector.shape != (schema["dimension"],) or not np.isfinite(vector).all():
                raise ValueError("Vector sai chiều hoặc không hữu hạn.")
            consumed.add(sha)
            label, pe_type = eligible[sha]
            key = (label, pe_type)
            count_key = "vectorized_" + str(key)
            counts[count_key] += 1
            item = (vector, label, sha, pe_type)
            bucket = strata[key]
            if per_stratum is None or len(bucket) < per_stratum:
                bucket.append(item)
            else:
                j = int(rng.integers(counts[count_key]))
                if j < per_stratum:
                    bucket[j] = item
        except (ValueError, KeyError, TypeError, LabError) as exc:
            counts["vectorization_failed_rows"] += 1
            if len(issues) < 1000:
                issues.append({"file": Path(path).name, "line": line, "reason": str(exc)[:300]})
    if before != [file_hash(p) for p in paths]:
        raise ValueError("Input thay đổi trong lúc kiểm kê/vector hóa; không lưu dataset.")
    rows = [r for key in sorted(strata) for r in strata[key]]
    if not rows:
        raise ValueError("DATA_REQUIRED: chưa có đặc trưng PE nhị phân hợp lệ; kiểm tra schema/layout, provenance và nhãn.")
    X, y, hashes, types = zip(*rows)
    return save_dataset(output, X, y, hashes, types, schema, role, {
        **provenance, "inputs": [{"name": p.name, "sha256": h} for p, h in zip(paths, before)], "seed": seed,
        "sampling": "all eligible supplied rows" if per_stratum is None else "stratified reservoir after hash conflicts excluded",
        "per_stratum": per_stratum, "counts": dict(counts), "issues_first_1000": issues,
        "conflicting_hashes_excluded": conflicts, "after_vectorization_unique": len(consumed), "after_sampling": len(rows),
        "overlap_limit": "Khử SHA-256 không chứng minh hết rò rỉ giữa biến thể hay quan hệ dòng mã."})


def prepare_ember(inputs, output, dike_path, schema, seed, layout_path=None, per_stratum=None):
    _, _, hashes, _, meta = load_dataset(dike_path, schema)
    if meta["role"] != "DikeDataset":
        raise ValueError("Cần toàn bộ dataset Dike đã làm sạch, bao gồm holdout.")
    layout = read_json(layout_path) if layout_path else None
    def vectorizer(row):
        if "vector" in row:
            if layout is None:
                raise ValueError("Vector nguồn cần --source-layout có provenance chính thức.")
            return select_source_vector(row["vector"], layout, schema)
        return vectorize_raw(row, schema)
    return prepare_features(inputs, output, schema, "EMBER2024-independent", vectorizer=vectorizer,
                            excluded=set(hashes.tolist()), seed=seed, per_stratum=per_stratum,
                            provenance={"deduplicated_against_entire_dike_data_sha256": meta["data_sha256"],
                                        "scope": "Chỉ tập PE được cung cấp; không tuyên bố đánh giá toàn bộ EMBER2024."})


def import_dike_features(inputs, output, schema, provenance_path, config):
    provenance_path = external_path(provenance_path)
    provenance = read_json(provenance_path)
    if (provenance.get("dataset") != "DikeDataset" or provenance.get("schema_id") != schema["schema_id"]
            or provenance.get("schema_hash") != schema["schema_hash"]
            or provenance.get("label_policy") != config["label_policy"]
            or not all(isinstance(provenance.get(k), str) and provenance[k].strip()
                       for k in ("source_id", "source", "prepared_by", "prepared_at", "label_source"))
            or (provenance.get("feature_names") != schema["feature_names"] and provenance.get("order") != "schema")):
        raise ValueError("Provenance Dike feature-only cần schema/order, nguồn nhãn, label_policy đúng cấu hình và thông tin người chuẩn bị.")
    if "feature_names" in provenance and provenance["feature_names"] != schema["feature_names"]:
        raise ValueError("Thứ tự feature_names không khớp schema.")
    def vectorizer(row):
        if not isinstance(row.get("vector"), list) or any(type(v) not in (int, float) for v in row["vector"]):
            raise ValueError("Vector phải chứa số hữu hạn; không ép chuỗi/bool thành số.")
        return row["vector"]
    return prepare_features(inputs, output, schema, "DikeDataset", vectorizer=vectorizer, seed=config["seed"],
                            provenance={"label_policy": config["label_policy"], "input_kind": "feature-only; không đọc PE gốc",
                                        "operator_provenance": provenance, "provenance_file_sha256": file_hash(provenance_path)})
