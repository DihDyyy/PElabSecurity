"""Schema được tính từ implementation chính thức; không tự tạo encoder."""
import ast
import importlib.metadata as metadata
import importlib.util
import inspect
import json
import sys
import types
from functools import lru_cache
from pathlib import Path
from .config import ROOT
from .errors import LabError
from .util import digest, file_hash, read_json

COMMIT = "0ef753e81d98bf209f71b03cd331dfc190b5b54d"
SOURCE_URL = f"https://github.com/FutureComputing4AI/EMBER2024/archive/{COMMIT}.zip"
FEATURE_LIBRARIES = ("thrember", "pefile", "numpy", "scikit-learn", "scipy", "signify")


@lru_cache(maxsize=1)
def official_module():
    try:
        dist = metadata.distribution("thrember")
        source = Path(dist.locate_file("thrember/features.py"))
        direct = dist.read_text("direct_url.json")
        origin = json.loads(direct) if direct else {}
        source_install = origin.get("url") == SOURCE_URL or (
            origin.get("url") == "https://github.com/FutureComputing4AI/EMBER2024"
            and origin.get("vcs_info", {}).get("commit_id") == COMMIT)
        if not source_install:
            # Wheel offline không có direct_url trỏ về archive. Sidecar riêng do
            # installer tạo sau khi xác minh wheelhouse; không giả mạo direct_url.
            provenance = source.parent / "pelab-source.json"
            offline = read_json(provenance) if provenance.is_file() else {}
            if (offline.get("commit") != COMMIT or offline.get("url") != SOURCE_URL
                    or offline.get("features_sha256") != file_hash(source)
                    or not all(isinstance(offline.get(k), str) and len(offline[k]) == 64
                               for k in ("wheel_sha256", "wheelhouse_manifest_sha256"))):
                raise ValueError("thrember chưa có provenance của commit đã ghim.")
        # thrember ghim import SignedPEFile ở top-level, API này đã đổi ở signify
        # mới. Năm nhóm không sử dụng Authenticode. Nạp NGUYÊN VẸN AST các lớp
        # chính thức và imports cần thiết; không sửa thuật toán encoder nào.
        # Chỉ compile mã thư viện đã cài từ nguồn tin cậy; KHÔNG compile bytes/raw
        # features hay bất cứ nội dung nào của người tải lên.
        tree = ast.parse(source.read_text(encoding="utf-8"))
        classes = {"FeatureType", "HeaderFileInfo", "ImportsInfo", "SectionInfo", "StringExtractor", "ByteHistogram", "ByteEntropyHistogram"}
        body = [n for n in tree.body if (isinstance(n, (ast.Import, ast.ImportFrom))
                and not (isinstance(n, ast.Import) and any(a.name.startswith("signify") for a in n.names))
                and not (isinstance(n, ast.ImportFrom) and (n.module or "").startswith("signify")))
                or (isinstance(n, ast.ClassDef) and n.name in classes)]
        if {n.name for n in body if isinstance(n, ast.ClassDef)} != classes:
            raise ValueError("Nguồn thiếu lớp chính thức cần thiết.")
        module = types.ModuleType("_pelab_official_features")
        module.__file__ = str(source)
        sys.modules[module.__name__] = module
        exec(compile(ast.Module(body=body, type_ignores=[]), str(source), "exec"), module.__dict__)
        return module
    except Exception as exc:
        raise LabError("EXTRACTOR_NOT_READY", "Bộ trích xuất chưa sẵn sàng. Cài dependency locks và chạy inspect-schema. " + type(exc).__name__, 503) from exc


def _names(block):
    """Tên theo đúng thứ tự biểu thức hstack của nguồn, bin không suy ngược API."""
    name = type(block).__name__
    if name == "HeaderFileInfo":
        method = ast.parse(inspect.getsource(type(block)).strip())
        process = next(n for n in ast.walk(method) if isinstance(n, ast.FunctionDef) and n.name == "process_raw_features")
        hstack = next(n for n in ast.walk(process) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "hstack")
        names = []
        for expr in hstack.args[0].elts:
            if isinstance(expr, ast.ListComp):
                text = ast.unparse(expr)
                if "_image_characteristics" in text:
                    names += ["header.coff.characteristic." + x for x in block._image_characteristics]
                elif "_dll_characteristics" in text:
                    names += ["header.optional.dll_characteristic." + x for x in block._dll_characteristics]
                else:
                    names += ["header.dos." + x for x in block._dos_members]
            else:
                refs = [n for n in ast.walk(expr) if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Subscript)]
                ref = refs[0]
                names.append("header." + ref.value.slice.value + "." + ref.slice.value)
        return names
    if name == "ImportsInfo":
        return ["imports.function_count", "imports.library_count"] + [f"imports.library_hash_bin[{i}]" for i in range(256)] + [f"imports.function_hash_bin[{i}]" for i in range(1024)]
    if name == "SectionInfo":
        names = ["count", "zero_size_count", "empty_name_count", "read_execute_count", "write_count", "max_entropy", "min_entropy", "max_size_ratio", "min_size_ratio", "max_vsize_ratio", "min_vsize_ratio"]
        result = ["section." + n for n in names]
        for kind in ("size", "virtual_size", "entropy", "characteristic"):
            result += [f"section.{kind}_hash_bin[{i}]" for i in range(50)]
        return result + [f"section.entry_name_hash_bin[{i}]" for i in range(10)] + ["section.overlay.size", "section.overlay.size_ratio", "section.overlay.entropy"]
    if name == "StringExtractor":
        return ["strings.numstrings", "strings.avlength", "strings.printables"] + [f"strings.printable_distribution[{i + 32}]" for i in range(96)] + ["strings.entropy"] + ["strings.regex_count." + k for k, _ in sorted(block.regex_idxs.items(), key=lambda x: x[1])]
    if name == "ByteHistogram":
        return [f"histogram.byte_frequency[{i}]" for i in range(256)]
    if name == "ByteEntropyHistogram":
        return [f"byteentropy.entropy_bin[{i // 16}].byte_bin[{i % 16}]" for i in range(256)]
    raise ValueError("Khối không thuộc schema.")


@lru_cache(maxsize=1)
def build_schema():
    module = official_module()
    spec = read_json(ROOT / "configs/schema-spec.json")
    groups, blocks, names, offset = [], [], [], 0
    # Chỉ dữ liệu không phải PE; dùng để kiểm tra shape block và metadata schema.
    probe = b"PE Insight Lab schema inspection; text only."
    for group in spec["groups"]:
        start = offset
        for class_name in group["blocks"]:
            block = getattr(module, class_name)()
            # PE-specific blocks có default chính thức; không sử dụng để suy luận.
            raw = block.raw_features(probe, None)
            vector = block.process_raw_features(raw)
            dim = len(vector)
            feature_names = _names(block)
            if dim != block.dim or len(feature_names) != dim:
                raise LabError("SCHEMA_MISMATCH", f"{class_name}: dim khai báo, vector hoặc tên chiều không khớp; không chèn/cắt chiều.", 503)
            blocks.append({"class": class_name, "raw_key": block.name, "dimension": dim, "start": offset, "end_exclusive": offset + dim,
                           "implementation_sha256": digest(inspect.getsource(type(block))),
                           "representation": inspect.getdoc(type(block)),
                           "hashing": {"library": "sklearn.feature_extraction.FeatureHasher", "algorithm": "signed MurmurHash3 32-bit", "parameters_in_source": inspect.getsource(type(block).process_raw_features)} if class_name in {"ImportsInfo", "SectionInfo"} else None})
            names.extend(feature_names)
            offset += dim
        groups.append({"id": group["id"], "label": group["label"], "start": start, "end_exclusive": offset, "dimension": offset - start})
    content = {"schema_id": spec["schema_id"], "commit": COMMIT, "dtype": "float32", "fusion": "concatenation", "dimension": offset,
               "groups": groups, "blocks": blocks, "feature_names": names, "spec": spec,
               "versions": {key: metadata.version(key) for key in FEATURE_LIBRARIES},
               "source_file_sha256": file_hash(Path(module.__file__)),
               "base_type_sha256": digest(inspect.getsource(module.FeatureType)),
               "adapter_sha256": file_hash(ROOT / "backend/pelab/extraction.py"),
               "schema_builder_sha256": file_hash(Path(__file__)),
               "categorical_policy": "official integer codes treated as numeric for both models; no new encoder",
               "byteentropy_parameters": {"window": module.ByteEntropyHistogram().window, "step": module.ByteEntropyHistogram().step}}
    return {**content, "schema_hash": digest(content)}


def declared_default_layout():
    """Đọc thứ tự mặc định từ AST chính thức, không khởi tạo Authenticode."""
    source = Path(official_module().__file__)
    tree = ast.parse(source.read_text(encoding="utf-8"))
    classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
    def integer(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mult)):
            a, b = integer(node.left), integer(node.right)
            return a + b if isinstance(node.op, ast.Add) else a * b
        raise ValueError("Biểu thức dim nguồn không phải hằng số được hỗ trợ.")
    extractor = classes["PEFeatureExtractor"]
    assignment = next(n for n in ast.walk(extractor) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "features" for t in n.targets)
                      and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == "OrderedDict")
    offset, result = 0, []
    for entry in assignment.value.args[0].elts:
        class_name = entry.elts[0].value
        cls = classes[class_name]
        attributes = {t.id: n.value for n in cls.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
        dim = integer(attributes["dim"])
        raw_key = ast.literal_eval(attributes["name"])
        result.append({"class": class_name, "raw_key": raw_key, "start": offset, "end_exclusive": offset + dim, "dimension": dim})
        offset += dim
    return result


def _validate_schema_content(schema):
    content = {k: v for k, v in schema.items() if k != "schema_hash"}
    if digest(content) != schema.get("schema_hash"):
        raise LabError("SCHEMA_MISMATCH", "Hash nội dung schema không khớp.", 409)
    dim = schema["dimension"]
    covered = [i for g in schema["groups"] for i in range(g["start"], g["end_exclusive"])]
    blocks = schema.get("blocks", [])
    block_coverage = [i for b in blocks for i in range(b["start"], b["end_exclusive"])]
    spec = read_json(ROOT / "configs/schema-spec.json")
    expected = [c for g in spec["groups"] for c in g["blocks"]]
    by_class = {b["class"]: b for b in blocks}
    aligned_groups = all(g["start"] == by_class[s["blocks"][0]]["start"]
                         and g["end_exclusive"] == by_class[s["blocks"][-1]]["end_exclusive"]
                         for g, s in zip(schema["groups"], spec["groups"]))
    valid_ranges = all(type(item["start"]) is int and type(item["end_exclusive"]) is int
                       and item["dimension"] == item["end_exclusive"] - item["start"] > 0
                       for item in [*schema["groups"], *blocks])
    if (type(dim) is not int or dim <= 0 or covered != list(range(dim))
            or block_coverage != list(range(dim)) or not valid_ranges or not aligned_groups
            or len(schema["feature_names"]) != dim or len(set(schema["feature_names"])) != dim
            or schema["commit"] != COMMIT or schema.get("dtype") != "float32"
            or [b["class"] for b in blocks] != expected
            or [g["id"] for g in schema["groups"]] != [g["id"] for g in spec["groups"]]
            or schema.get("schema_id") != spec["schema_id"]):
        raise LabError("SCHEMA_MISMATCH", "Group map, thứ tự hoặc nguồn schema không hợp lệ.", 409)
    return schema


def validate_schema(schema):
    try:
        return _validate_schema_content(schema)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise LabError("SCHEMA_MISMATCH", "Nội dung schema không đủ trường hoặc sai kiểu.", 409) from exc


def load_schema(path):
    if Path(path).exists():
        return validate_schema(read_json(path))
    return build_schema()


def reduced_hash(schema, selected):
    return digest({"base_schema_hash": schema["schema_hash"], "selected_indices": selected})
