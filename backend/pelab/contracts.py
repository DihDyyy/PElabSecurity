import math
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from .errors import LabError
from .schema import reduced_hash


class Provenance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(min_length=1, max_length=1000)
    prepared_by: str = Field(min_length=1, max_length=200)
    prepared_at: str = Field(min_length=1, max_length=100)
    environment: Literal["host-known-benign", "vm-isolated", "feature-only"]
    notes: str = Field(default="", max_length=2000)


class FeatureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    source_id: str = Field(min_length=1, max_length=200)
    schema_id: str = Field(min_length=1, max_length=100)
    schema_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    feature_names: list[str] | None = Field(default=None, max_length=10000)
    order: Literal["schema"] | None = None
    vector: list[float] = Field(min_length=1, max_length=10000)
    provenance: Provenance
    model_id: str = Field(min_length=1, max_length=120)

    @field_validator("vector", mode="before")
    @classmethod
    def finite_numbers(cls, value):
        if not isinstance(value, list) or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in value):
            raise ValueError("Vector phải gồm các số hữu hạn, không chấp nhận chuỗi, boolean, NaN/Infinity.")
        return value

    @model_validator(mode="after")
    def order_required(self):
        if self.feature_names is None and self.order != "schema":
            raise ValueError("Cần feature_names đúng thứ tự hoặc order='schema'.")
        return self


class ModelManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    format_version: Literal[1]
    model_id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,119}$")
    algorithm: Literal["lightgbm", "catboost"]
    algorithm_version: str
    created_at: str
    seed: int
    label_mapping: dict[str, str]
    class_order: list[int]
    malware_class: Literal[1]
    schema_id: str
    schema_hash: str
    input_features: int = Field(gt=0, le=10000)
    selected_indices: list[int] | None
    effective_schema_hash: str
    native_file: Literal["model.txt", "model.cbm"]
    native_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    hyperparameters: dict
    threshold: float = Field(ge=0, le=1)
    threshold_source: Literal["DikeDataset OOF validation"]
    calibrated: Literal[False]
    model_output: Literal["raw"]
    explanation_unit: Literal["log-odds"]
    training_data_manifest_hash: str
    split_manifest_hash: str
    label_policy: dict
    validation: dict
    source_run_id: str
    variant: str
    selection: dict | None = None

    @model_validator(mode="after")
    def check_classes(self):
        if self.class_order != [0, 1] or self.label_mapping != {"0": "Lành tính", "1": "Mã độc"}:
            raise ValueError("Model chỉ chấp nhận class order [0,1] đã xác minh và mapping nhị phân.")
        expected = "model.txt" if self.algorithm == "lightgbm" else "model.cbm"
        if self.native_file != expected:
            raise ValueError("Định dạng native không khớp thuật toán.")
        return self


def validate_model_schema(manifest, schema):
    if manifest.schema_hash != schema["schema_hash"] or manifest.schema_id != schema["schema_id"]:
        raise LabError("SCHEMA_MISMATCH", "Schema của model không khớp schema đang sử dụng.", 409)
    selected = manifest.selected_indices
    dim = schema["dimension"]
    if selected is None:
        if manifest.input_features != dim or manifest.effective_schema_hash != schema["schema_hash"]:
            raise LabError("SCHEMA_MISMATCH", "Số chiều của model đầy đủ không hợp lệ.", 409)
    elif (not selected or any(type(i) is not int or i < 0 or i >= dim for i in selected)
          or len(set(selected)) != len(selected) or len(selected) != manifest.input_features
          or reduced_hash(schema, selected) != manifest.effective_schema_hash):
        raise LabError("SCHEMA_MISMATCH", "Selected indices hoặc thứ tự/hash schema giảm chiều không hợp lệ.", 409)


def validate_feature_request(request, schema):
    if request.schema_id != schema["schema_id"] or request.schema_hash != schema["schema_hash"]:
        raise LabError("SCHEMA_MISMATCH", "Schema ID/hash của vector không khớp.", 409)
    if len(request.vector) != schema["dimension"]:
        raise LabError("SCHEMA_MISMATCH", "Số chiều vector không khớp schema gốc; server tự áp dụng mask của model.", 422)
    if request.feature_names is not None and request.feature_names != schema["feature_names"]:
        raise LabError("SCHEMA_MISMATCH", "Tên hoặc thứ tự đặc trưng không khớp.", 409)


class JobAccepted(BaseModel):
    id: str
    job_id: str
    status: str


class Page(BaseModel):
    items: list[dict]
    total: int
    page: int
    page_size: int
