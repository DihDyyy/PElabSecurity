import numpy as np
from backend.pelab.util import digest, now, write_json


def make_splits(y, hashes, meta, config, output):
    from sklearn.model_selection import StratifiedKFold, train_test_split
    if meta["role"] != "DikeDataset":
        raise ValueError("Chỉ DikeDataset được dùng tạo split huấn luyện.")
    if len(set(hashes.tolist())) != len(hashes) or set(y.tolist()) != {0, 1}:
        raise ValueError("Cần hai lớp và hash đã khử trùng.")
    counts = np.bincount(y.astype(int), minlength=2)
    if counts.min() < config["folds"] + 1:
        raise ValueError("Không đủ mẫu mỗi lớp cho holdout và số fold yêu cầu.")
    train, holdout = train_test_split(np.arange(len(y)), test_size=config["holdout_fraction"], stratify=y, random_state=config["seed"])
    if np.bincount(y[train].astype(int), minlength=2).min() < config["folds"]:
        raise ValueError("Phần 80% không đủ mẫu một lớp cho Stratified K-Fold.")
    splitter = StratifiedKFold(config["folds"], shuffle=True, random_state=config["seed"])
    content = {"format_version": 1, "role": "DikeDataset", "created_at": now(), "seed": config["seed"],
               "folds_n": config["folds"], "holdout_fraction": config["holdout_fraction"], "data_sha256": meta["data_sha256"],
               "schema_hash": meta["schema_hash"], "train_hashes": hashes[train].tolist(), "holdout_hashes": hashes[holdout].tolist(),
               "folds": [{"train_hashes": hashes[train[a]].tolist(), "validation_hashes": hashes[train[b]].tolist()} for a, b in splitter.split(train, y[train])],
               "class_counts": {"train": {str(c): int(np.sum(y[train] == c)) for c in (0, 1)}, "holdout": {str(c): int(np.sum(y[holdout] == c)) for c in (0, 1)}}}
    result = {**content, "manifest_hash": digest(content)}
    validate_splits(result, hashes, meta)
    write_json(output, result)
    return result


def validate_splits(split, hashes, meta):
    if digest({k: v for k, v in split.items() if k != "manifest_hash"}) != split.get("manifest_hash"):
        raise ValueError("Split manifest hash không hợp lệ.")
    if split.get("role") != "DikeDataset" or meta.get("role") != "DikeDataset" or split["data_sha256"] != meta["data_sha256"] or split["schema_hash"] != meta["schema_hash"]:
        raise ValueError("Sai nguồn dữ liệu split; EMBER2024 không được đi vào huấn luyện.")
    train, holdout = set(split["train_hashes"]), set(split["holdout_hashes"])
    all_hashes = set(hashes.tolist())
    if train & holdout or train | holdout != all_hashes or len(train) != len(split["train_hashes"]) or len(holdout) != len(split["holdout_hashes"]):
        raise ValueError("Split bị trùng hash, mất mẫu hoặc chứa hash ngoài dataset.")
    validation_seen = []
    if len(split["folds"]) != split["folds_n"]:
        raise ValueError("Số fold không đúng manifest.")
    for fold in split["folds"]:
        a, b = set(fold["train_hashes"]), set(fold["validation_hashes"])
        if a & b or a | b != train or (a | b) & holdout or len(a) != len(fold["train_hashes"]) or len(b) != len(fold["validation_hashes"]):
            raise ValueError("Fold rò rỉ holdout, trùng hoặc thiếu mẫu.")
        validation_seen.extend(fold["validation_hashes"])
    if set(validation_seen) != train or len(validation_seen) != len(train):
        raise ValueError("Mỗi mẫu train phải được OOF validation đúng một lần.")
    index = {h: i for i, h in enumerate(hashes.tolist())}
    return (np.asarray([index[h] for h in split["train_hashes"]]),
            np.asarray([index[h] for h in split["holdout_hashes"]]),
            [(np.asarray([index[h] for h in fold["train_hashes"]]), np.asarray([index[h] for h in fold["validation_hashes"]])) for fold in split["folds"]])
