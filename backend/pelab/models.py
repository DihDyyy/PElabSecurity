import importlib.metadata as metadata
import re
from pathlib import Path
from .contracts import ModelManifest, validate_model_schema
from .errors import LabError
from .schema import validate_schema
from .util import file_hash, read_json


def load_native(directory, manifest):
    directory = Path(directory).resolve()
    path = directory / manifest.native_file
    if path.is_symlink() or not path.is_file() or file_hash(path) != manifest.native_sha256:
        raise LabError("MODEL_INVALID", "File native thiếu hoặc SHA-256 không khớp manifest.", 409)
    if metadata.version(manifest.algorithm) != manifest.algorithm_version:
        raise LabError("MODEL_VERSION_MISMATCH", "Phiên bản thư viện model khác manifest. Cài đúng dependency lock.", 409)
    if manifest.algorithm == "lightgbm":
        import lightgbm as lgb
        model = lgb.Booster(model_file=str(path))
        objective = model.dump_model().get("objective", "")
        sigmoid = re.search(r"(?:^|\s)sigmoid:([0-9.eE+-]+)", str(objective))
        if (model.num_feature() != manifest.input_features or str(objective).split(" ", 1)[0] != "binary"
                or (sigmoid and float(sigmoid.group(1)) != 1.0)):
            raise LabError("MODEL_INVALID", "LightGBM phải có objective binary và đúng số chiều.", 409)
    else:
        from catboost import CatBoostClassifier
        model = CatBoostClassifier()
        model.load_model(str(path), format="cbm")
        if list(model.classes_) != manifest.class_order or len(model.feature_names_) != manifest.input_features or model.get_all_params().get("loss_function") != "Logloss":
            raise LabError("MODEL_INVALID", "CatBoost classes, objective hoặc feature count không khớp.", 409)
    return model


def inspect_artifact(directory, schema, load=True):
    directory = Path(directory)
    if any((directory / name).is_symlink() for name in ("manifest.json", "schema.json", "training_data.json")):
        raise LabError("MODEL_INVALID", "Không nạp sidecar model qua symlink.", 409)
    manifest = ModelManifest.model_validate(read_json(directory / "manifest.json", 4 * 1024 * 1024))
    artifact_schema = validate_schema(read_json(directory / "schema.json"))
    validate_model_schema(manifest, artifact_schema)
    validate_model_schema(manifest, schema)
    if file_hash(directory / "training_data.json") != manifest.training_data_manifest_hash:
        raise LabError("MODEL_INVALID", "Training manifest hash không khớp.", 409)
    training = read_json(directory / "training_data.json")
    if training.get("role") != "DikeDataset" or training.get("split_manifest_hash") != manifest.split_manifest_hash:
        raise LabError("MODEL_INVALID", "Nguồn huấn luyện/split không hợp lệ.", 409)
    train_hashes = training.get("train_hashes", [])
    holdout_hashes = training.get("holdout_hashes", [])
    all_hashes = training.get("all_dike_hashes", [])
    if (not train_hashes or not holdout_hashes or any(len(h) != len(set(h)) or any(not isinstance(v, str) or not re.fullmatch(r"[a-f0-9]{64}", v) for v in h)
                                                   for h in (train_hashes, holdout_hashes, all_hashes))
            or set(all_hashes) != set(train_hashes) | set(holdout_hashes)
            or set(train_hashes) & set(holdout_hashes) or training.get("schema_hash") != schema["schema_hash"]):
        raise LabError("MODEL_INVALID", "Training/holdout manifest mâu thuẫn.", 409)
    model = load_native(directory, manifest) if load else None
    return manifest, model


class ModelRegistry:
    def __init__(self, directory, schema):
        self.directory = Path(directory)
        self.schema = schema

    def entries(self):
        result = []
        if not self.directory.exists():
            return result
        for directory in sorted(self.directory.iterdir())[:100]:
            if not directory.is_dir() or directory.is_symlink() or not (directory / "manifest.json").exists():
                continue
            try:
                if self.schema is None:
                    raise LabError("SCHEMA_MISMATCH", "Chưa có schema hợp lệ.", 503)
                manifest, _ = inspect_artifact(directory, self.schema)
                if directory.name != manifest.model_id:
                    raise ValueError("Tên thư mục phải trùng model ID.")
                result.append({"id": manifest.model_id, "status": "ready", "manifest": manifest.model_dump()})
            except Exception as exc:
                result.append({"id": directory.name[:120], "status": "invalid", "reason": exc.message if isinstance(exc, LabError) else "Artifact/dependency không hợp lệ: " + type(exc).__name__})
        return result

    def require(self, model_id):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,119}", model_id or ""):
            raise LabError("MODEL_NOT_READY", "Model ID không hợp lệ.", 422)
        if self.schema is None:
            raise LabError("MODEL_NOT_READY", "Chưa có schema hợp lệ để kiểm tra model.", 503)
        path = self.directory / model_id
        if not path.is_dir() or path.is_symlink():
            raise LabError("MODEL_NOT_READY", "Chưa có model đã huấn luyện ở thư mục tin cậy.", 503)
        try:
            return path, inspect_artifact(path, self.schema, load=False)[0]
        except LabError:
            raise
        except Exception as exc:
            raise LabError("MODEL_NOT_READY", "Artifact model hoặc dependency chưa hợp lệ.", 503) from exc
