import argparse
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from backend.pelab.util import now, write_json
from scripts.package import scan_package


def smoke_demo_wrapper(root, env, log):
    """CMD thật ở đường dẫn mới, tái dùng venv hiện tại; không gọi đây là cài sạch."""
    from scripts.evidence import _ProcessScope
    from scripts.http_smoke import free, request, wait_http
    if not free(8000):
        raise RuntimeError("PORT_IN_USE: không dừng dịch vụ đang dùng cổng 8000.")
    command = ["cmd.exe", "/d", "/c", "scripts\\start-demo.cmd"]
    child_env = dict(env, PELAB_VENV=str(Path(sys.prefix)), PYTHONUNBUFFERED="1")
    process = None
    scope = _ProcessScope()
    try:
        with log.open("wb") as stream:
            process = subprocess.Popen(command, cwd=root, env=child_env, stdout=stream, stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
            scope.attach(process)
            wait_http("http://127.0.0.1:8000/api/health", process)
            ready = json.loads(request("http://127.0.0.1:8000/api/readiness")[1])
            assert ready["mode"] == "demo" and ready["frontend"]["built"] and ready["service_ready"]
            assert ready["analyses"]["total"] == 0 and ready["models"] == [] and not ready["inference_ready"]
            expected = json.loads((root / "configs/pe_fusion5_v1.json").read_text(encoding="utf-8"))
            assert ready["schema"]["ready"] and ready["schema"]["dimension"] == expected["dimension"]
            assert ready["schema"]["hash"] == expected["schema_hash"]
            assert request("http://127.0.0.1:8000/lich-su")[0] == 200
            return {"status": "passed", "command": command, "schema_hash": ready["schema"]["hash"],
                    "existing_venv_reused": True, "new_dependency_install_tested": False}
    finally:
        if process is not None:
            scope.stop(process)
        scope.close()


def main():
    p = argparse.ArgumentParser(description="Giải nén sang đường dẫn sạch; smoke TestClient bằng Python hiện tại, không sao chép .venv/node_modules.")
    p.add_argument("--package", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    audit = scan_package(args.package)
    # subprocess dùng interpreter hiện tại và thư viện đã cài. Kiểm tra này
    # KHÔNG tuyên bố đã cài sạch dependencies hay đã kiểm thử VMware.
    with tempfile.TemporaryDirectory(prefix="pelab-portable-") as temp:
        target = Path(temp) / "new path with spaces"
        target.mkdir()
        with zipfile.ZipFile(args.package) as archive:
            archive.extractall(target)
        env = os.environ.copy()
        for key in list(env):
            if key.startswith("PELAB_") or key == "PYTHONPATH":
                env.pop(key)
        env.update(PYTHONUTF8="1", PELAB_MODE="demo", PELAB_DATA_DIR=str(Path(temp) / "state"))
        code = "from fastapi.testclient import TestClient; from backend.pelab.main import app; import json; c=TestClient(app); c.__enter__(); r=c.get('/api/readiness'); assert r.status_code==200; assert c.get('/').status_code==200; assert c.get('/lich-su').status_code==200; assert c.get('/api/unknown').status_code==404; assert r.json()['frontend']['built']; print(json.dumps(r.json())); c.__exit__(None,None,None)"
        value = subprocess.run([sys.executable, "-c", code], cwd=target, env=env, check=True, capture_output=True, text=True, encoding="utf-8")
        readiness = json.loads(value.stdout.strip().splitlines()[-1])
        smoke_output = Path(temp) / "http-smoke.json"
        subprocess.run([sys.executable, "-m", "scripts.http_smoke", "--output", smoke_output], cwd=target, env=env,
                       check=True, capture_output=True, text=True, encoding="utf-8", timeout=70)
        smoke = json.loads(smoke_output.read_text(encoding="utf-8"))
        wrapper = smoke_demo_wrapper(target, env, Path(temp) / "demo-wrapper.log") if os.name == "nt" and sys.version_info[:2] == (3, 11) and sys.prefix != sys.base_prefix else None
        result = {"status": "passed", "checked_at": now(), "package_audit": audit, "python": sys.version.split()[0],
                  "new_path_with_spaces": True, "frontend_present": readiness["frontend"]["built"], "empty_history": readiness["analyses"]["total"] == 0,
                  "inference_ready": readiness["inference_ready"], "new_dependency_install_tested": False, "vmware_tested": False,
                  "http_demo_cli": smoke, "strict_cmd_entrypoint_tested": wrapper is not None,
                  "demo_cmd": wrapper, "dependencies_scope": "existing_interpreter_environment_reused",
                  "note": "Relocation/SPA/API smoke with existing interpreter dependencies; no sample or model."}
        write_json(args.output, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
