"""python -m research.cli --help; không import thư viện ML cho --help/show-config."""
import argparse
import json
import os
import sys
from pathlib import Path
from backend.pelab.config import ROOT, Settings
from backend.pelab.errors import LabError
from backend.pelab.util import read_json, write_json


def parser():
    p = argparse.ArgumentParser(description="PE Insight Lab — CLI nghiên cứu có provenance; không tự tải mẫu/mô hình.")
    sub = p.add_subparsers(dest="command", required=True)
    def cmd(name, text):
        return sub.add_parser(name, help=text.replace("%", "%%"), description=text)
    def config(c):
        c.add_argument("--config", type=Path, default=ROOT / "configs/research.json", help="Cấu hình nghiên cứu JSON")
    def schema(c):
        c.add_argument("--schema", type=Path, default=Settings.from_env().schema_file, help="Schema JSON đã chốt")
    def data(c):
        c.add_argument("--dataset", type=Path, required=True, help="Dataset .npz do pipeline tạo")
        schema(c)
    def splits(c, required=True):
        c.add_argument("--split", type=Path, required=required, help="Split manifest DikeDataset")
    def run_paths(c):
        c.add_argument("--data-dir", type=Path, default=Settings.from_env().data_dir, help="Thư mục kết quả/SQLite")
    c = cmd("show-config", "Đọc cấu hình; không cần mẫu hoặc mô hình")
    config(c)
    c = cmd("inspect-schema", "Kiểm tra implementation thrember, xuất schema/group map/feature names")
    c.add_argument("--output", type=Path, default=Settings.from_env().schema_file)
    c.add_argument("--layout-output", type=Path, help="Xuất layout vector mặc định đầy đủ của thrember")
    c.add_argument("--replace", action="store_true", help="Cho phép thay schema hash đã tồn tại sau khi kiểm tra tương thích model")
    c = cmd("audit-dike", "Kiểm toán PE/OLE/nhãn/hash từ đường dẫn riêng")
    c.add_argument("--root", type=Path, required=True)
    c.add_argument("--labels", type=Path, action="append", required=True, help="CSV có hash,malice; có thể lặp")
    c.add_argument("--output", type=Path, required=True)
    c.add_argument("--environment", required=True, choices=["host-known-benign", "vm-isolated"])
    c.add_argument("--timeout", type=float, default=30)
    config(c)
    c = cmd("extract-dike", "Trích xuất PE đã qua audit bằng adapter dùng chung")
    c.add_argument("--audit", type=Path, required=True)
    c.add_argument("--output", type=Path, required=True)
    c.add_argument("--timeout", type=float, default=120)
    c.add_argument("--environment", required=True, choices=["host-known-benign", "vm-isolated"])
    schema(c)
    c = cmd("import-dike-features", "Nhập đặc trưng DikeDataset riêng, không có PE; bắt buộc provenance, nhãn và schema đã chốt")
    c.add_argument("--input", type=Path, action="append", required=True, help="JSONL chứa sha256,label,file_type,vector thật")
    c.add_argument("--provenance", type=Path, required=True, help="JSON nguồn dữ liệu/nhãn và layout pe_fusion5_v1")
    c.add_argument("--output", type=Path, required=True)
    schema(c)
    config(c)
    c = cmd("prepare-ember", "Chuẩn hóa raw/vector JSONL PE Windows; loại hash trùng toàn bộ Dike")
    c.add_argument("--input", type=Path, action="append", required=True)
    c.add_argument("--dike", type=Path, required=True)
    c.add_argument("--output", type=Path, required=True)
    c.add_argument("--source-layout", type=Path)
    c.add_argument("--per-stratum", type=int, help="Reservoir tối đa mỗi lớp × loại PE; bỏ trống dùng tập được cung cấp")
    c.add_argument("--seed", type=int, default=2025)
    schema(c)
    c = cmd("split", "Giữ holdout 20%, tạo Stratified K-Fold trên 80% còn lại")
    data(c)
    config(c)
    c.add_argument("--output", type=Path, required=True)
    c = cmd("train", "Huấn luyện LightGBM/CatBoost và tối ưu TPE Optuna thật")
    data(c)
    splits(c)
    config(c)
    run_paths(c)
    c.add_argument("--algorithm", choices=["lightgbm", "catboost", "both"], default="both")
    c.add_argument("--model-dir", type=Path, default=Settings.from_env().model_dir)
    for name, text in (("evaluate", "Đánh giá model đã chốt trên holdout hoặc EMBER độc lập"),
                       ("global-shap", "Mean absolute TreeSHAP trên tập phân tích được chỉ định"),
                       ("latency", "Đo median/p95 extraction/mask/predict/TreeSHAP thực tế")):
        c = cmd(name, text)
        data(c)
        splits(c, required=False)
        run_paths(c)
        c.add_argument("--model", type=Path, required=True, help="Thư mục model native tin cậy")
        if name != "evaluate":
            c.add_argument("--samples", type=int, default=256 if name == "global-shap" else 30)
            c.add_argument("--seed", type=int, default=2025)
        if name == "global-shap":
            c.add_argument("--partition", choices=["training", "evaluation"], default="training")
        if name == "latency":
            c.add_argument("--repeats", type=int, default=5)
            c.add_argument("--warmup", type=int, default=3)
            c.add_argument("--pe-path", type=Path, action="append", help="Tùy chọn PE riêng đúng hash/thứ tự sample benchmark")
            c.add_argument("--environment", choices=["host-known-benign", "vm-isolated"])
            c.add_argument("--partition", choices=["training", "evaluation"], default="training")
    for name, text in (("ablation", "Bỏ từng nhóm và huấn luyện lại từ đầu cùng split"), ("reduce", "Tìm giảm chiều bằng SHAP/Pearson nằm trong fold")):
        c = cmd(name, text)
        data(c)
        splits(c)
        config(c)
        run_paths(c)
        c.add_argument("--reference", type=Path, required=True, help="Model đủ năm nhóm đã huấn luyện thật")
        c.add_argument("--model-dir", type=Path, default=Settings.from_env().model_dir)
        if name == "ablation":
            c.add_argument("--policy", choices=["fixed", "retune"], default="fixed")
    c = cmd("verify-equivalence", "Đối chiếu bytes→raw→vector, adapter production và tính ổn định trên PE riêng")
    schema(c)
    c.add_argument("--file", type=Path, required=True)
    c.add_argument("--environment", required=True, choices=["host-known-benign", "vm-isolated"])
    c.add_argument("--output", type=Path, required=True)
    c.add_argument("--repeats", type=int, default=3)
    c.add_argument("--atol", type=float, default=0.0)
    c.add_argument("--rtol", type=float, default=0.0)
    c.add_argument("--timeout", type=float, default=120)
    c = cmd("check-model", "Kiểm tra manifest/schema/class order/model native")
    schema(c)
    c.add_argument("--model", type=Path, required=True)
    c = cmd("readiness", "Kiểm tra backend tại loopback")
    c.add_argument("--require-model", action="store_true")
    c.add_argument("--port", type=int, default=8000)
    c = cmd("serve", "Chạy FastAPI một process điều phối, bind 127.0.0.1")
    c.add_argument("--mode", choices=["development", "demo"], default=None)
    for name in ("export-source", "export-runtime"):
        c = cmd(name, "Xuất gói sạch, quét nội dung và chữ ký file")
        c.add_argument("--output", type=Path, default=ROOT / "release" / ("pe-insight-lab-" + name.split("-")[1] + ".zip"))
        if name == "export-runtime":
            c.add_argument("--include-model", action="append", help="Chủ động mang model ID trong thư mục tin cậy; mặc định không mang model")
    c = cmd("scan-package", "Quét lại gói phát hành; không trích xuất mẫu")
    c.add_argument("--file", type=Path, required=True)
    return p


def execute(args):
    command = args.command
    for key in ("dataset", "split", "model", "reference", "audit", "file", "root", "source_layout", "provenance", "config"):
        supplied = getattr(args, key, None)
        if command == "verify-equivalence" and key == "file":
            continue
        if supplied is not None and not Path(supplied).exists():
            raise FileNotFoundError(f"Thiếu đường dẫn --{key.replace('_', '-')}: {supplied}")
    for key in ("input", "labels", "pe_path"):
        for supplied in getattr(args, key, None) or []:
            if not Path(supplied).exists():
                raise FileNotFoundError(f"Thiếu đường dẫn --{key.replace('_', '-')}: {supplied}")
    if command == "show-config":
        # Đọc hợp lệ không cần NumPy/scikit-learn.
        return {"config": read_json(args.config), "sample_data_provided": False}
    if command.startswith("export-") or command == "scan-package":
        from scripts.package import export_package, scan_package
        return scan_package(args.file) if command == "scan-package" else export_package(args.output, command == "export-runtime", getattr(args, "include_model", None))
    if command == "serve":
        if args.mode:
            os.environ["PELAB_MODE"] = args.mode
        import uvicorn
        uvicorn.run("backend.pelab.main:app", host="127.0.0.1", port=8000, workers=1, access_log=False)
        return None
    if command == "readiness":
        import urllib.request
        if not 1 <= args.port <= 65535:
            raise ValueError("Port không hợp lệ.")
        with urllib.request.urlopen(f"http://127.0.0.1:{args.port}/api/readiness", timeout=15) as response:
            value = json.load(response)
        if args.require_model and not value["inference_ready"]:
            raise LabError("MODEL_NOT_READY", "Backend hoạt động nhưng chưa có model hợp lệ.", 503)
        return value
    from backend.pelab.schema import build_schema, load_schema
    if command == "inspect-schema":
        schema = build_schema()
        if args.output.is_file() and read_json(args.output).get("schema_hash") != schema["schema_hash"] and not args.replace:
            raise LabError("SCHEMA_MISMATCH", "Schema đã có khác hash. Giữ file cũ; kiểm tra model trước khi dùng inspect-schema --replace.", 409)
        write_json(args.output, schema)
        if args.layout_output:
            from .data import source_layout
            write_json(args.layout_output, source_layout())
        return {"schema_id": schema["schema_id"], "schema_hash": schema["schema_hash"], "dimension": schema["dimension"], "groups": schema["groups"], "versions": schema["versions"],
                "equivalence_on_user_pe": "chưa kiểm chứng; chạy verify-equivalence với dữ liệu riêng"}
    from .data import external_path, load_config, load_dataset
    if command == "audit-dike":
        from .data import audit_dike
        if args.timeout <= 0:
            raise ValueError("Timeout phải dương.")
        result = audit_dike(args.root, args.labels, args.output, load_config(args.config), args.environment, args.timeout)
        return {"counts": result["counts"], "stages": result["stages"]}
    if command == "verify-equivalence":
        from backend.pelab.processes import run_isolated
        from backend.pelab.worker import equivalence_worker
        from backend.pelab.util import now
        import math
        result = None
        try:
            if not args.file.is_file():
                raise LabError("PE_INPUT_REQUIRED", "Cần --file trỏ tới PE riêng do người vận hành chủ động cung cấp ngoài repository.", 503)
            if not 2 <= args.repeats <= 10 or not all(math.isfinite(v) and v >= 0 for v in (args.atol, args.rtol)) or not math.isfinite(args.timeout) or args.timeout <= 0:
                raise ValueError("Cần repeats 2–10, tolerance không âm và timeout dương, hữu hạn.")
            path = external_path(args.file)
            result = run_isolated(equivalence_worker, (str(path), load_schema(args.schema), args.repeats, args.atol, args.rtol), args.timeout)
            result["environment"] = args.environment
            write_json(args.output, result)
            if result["status"] != "passed":
                raise LabError("SCHEMA_MISMATCH", "Roundtrip có sai lệch; xem JSON đối chiếu.", 409)
            return result
        except LabError as exc:
            if result is None or result.get("status") != "failed":
                write_json(args.output, {"status": "blocked" if exc.status == 503 else "failed", "code": exc.code,
                                        "reason": exc.message, "checked_at": now(), "environment": args.environment,
                                        "binary_raw_or_vector_in_report": False})
            raise
        except (ValueError, OSError) as exc:
            write_json(args.output, {"status": "failed", "code": "INVALID_INPUT", "reason": str(exc),
                                    "checked_at": now(), "environment": args.environment, "binary_raw_or_vector_in_report": False})
            raise
    schema = load_schema(args.schema)
    if command == "check-model":
        from backend.pelab.models import inspect_artifact
        manifest, _ = inspect_artifact(args.model, schema)
        return {"status": "valid", "manifest": manifest.model_dump()}
    if command == "extract-dike":
        from .data import extract_dike
        external_path(args.output, exists=False)
        return extract_dike(args.audit, args.output, schema, args.timeout, environment=args.environment)
    if command == "import-dike-features":
        from .data import import_dike_features
        external_path(args.output, exists=False)
        return import_dike_features(args.input, args.output, schema, args.provenance, load_config(args.config))
    if command == "prepare-ember":
        from .data import prepare_ember
        external_path(args.output, exists=False)
        if args.per_stratum is not None and args.per_stratum < 1:
            raise ValueError("per-stratum phải >=1.")
        return prepare_ember(args.input, args.output, args.dike, schema, args.seed, args.source_layout, args.per_stratum)
    X, y, hashes, types, meta = load_dataset(args.dataset, schema)
    split = read_json(args.split) if getattr(args, "split", None) else None
    if command == "split":
        from .splits import make_splits
        return make_splits(y, hashes, meta, load_config(args.config), args.output)
    if command == "train":
        from .training import train_run
        algorithms = ["lightgbm", "catboost"] if args.algorithm == "both" else [args.algorithm]
        return [{"manifest": m, "run_id": r["run_id"]} for algorithm in algorithms for m, r in [train_run(X, y, hashes, meta, split, schema, algorithm, load_config(args.config), args.model_dir, args.data_dir)]]
    from .evaluation import ablation, evaluate_model, global_shap, measure_latency, reduced_search
    if command == "evaluate":
        return evaluate_model(args.model, X, y, hashes, types, meta, schema, split, args.data_dir)
    if command in {"global-shap", "latency"} and args.samples < 1:
        raise ValueError("samples phải >=1.")
    if command == "global-shap":
        return global_shap(args.model, X, y, hashes, meta, schema, split, args.data_dir, args.samples, args.seed, args.partition)
    if command == "latency":
        if args.repeats < 1 or args.warmup < 0:
            raise ValueError("repeats phải >=1 và warmup >=0.")
        if args.pe_path:
            if not args.environment:
                raise ValueError("Benchmark đọc PE cần --environment rõ ràng.")
            for p in args.pe_path:
                external_path(p)
        if args.pe_path and args.environment == "host-known-benign" and any(y == 1):
            raise ValueError("Benchmark PE gốc của tập có nhãn mã độc cần VM. Host vẫn có thể benchmark vector-only.")
        return measure_latency(args.model, X, hashes, meta, schema, args.data_dir, args.samples, args.repeats, args.warmup, args.seed, args.pe_path,
                               split=split, partition=args.partition)
    if command == "ablation":
        from backend.pelab.models import inspect_artifact
        reference, _ = inspect_artifact(args.reference, schema)
        return ablation(X, y, hashes, meta, split, schema, reference.algorithm, load_config(args.config), args.reference, args.model_dir, args.data_dir, args.policy)
    if command == "reduce":
        return reduced_search(X, y, hashes, meta, split, schema, load_config(args.config), args.reference, args.model_dir, args.data_dir)
    raise ValueError("Lệnh chưa được nhận diện.")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        args = parser().parse_args(argv)
        result = execute(args)
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except LabError as exc:
        print(json.dumps({"error": exc.as_dict()}, ensure_ascii=False), file=sys.stderr)
        return 3 if exc.status == 503 else 2
    except (FileNotFoundError, ModuleNotFoundError) as exc:
        print("THIEU_TAI_NGUYEN: Thiếu đường dẫn hoặc thư viện cần thiết: " + str(exc), file=sys.stderr)
        return 3
    except (ValueError, KeyError, OSError, ImportError) as exc:
        print("CAU_HINH_DU_LIEU_KHONG_HOP_LE: " + str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        print("XU_LY_THAT_BAI: " + type(exc).__name__ + ". Kiểm tra dependency và result.json của run nếu đã bắt đầu.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
