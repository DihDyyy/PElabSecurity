"""HTTP localhost thật, chỉ trạng thái trống và văn bản không phải PE."""
import argparse
import json
import multiprocessing as mp
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from scripts.evidence import ROOT, save, utc


def request(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.read(), response.headers.get("Content-Type", "")


def free(port):
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def wait_http(url, process):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if (process.exitcode if hasattr(process, "exitcode") else process.poll()) is not None:
            raise RuntimeError("Tiến trình HTTP đã dừng; xem log smoke.")
        try:
            return request(url)
        except (OSError, urllib.error.URLError):
            time.sleep(.15)
    raise TimeoutError("HTTP localhost chưa sẵn sàng trong 25 giây.")


def stop(process):
    if process is not None and hasattr(process, "is_alive"):
        if process.pid is None:
            return
        if process.is_alive():
            process.terminate()
        process.join(timeout=5)
        if process.is_alive():
            process.kill()
            process.join(timeout=5)
        return
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def serve_child(root, env, logfile):
    # Windows multiprocessing biết venv redirector và theo dõi đúng PID con.
    # Không terminate riêng stub python.exe rồi bỏ process đang giữ SQLite lock.
    os.environ.clear()
    os.environ.update(env)
    os.chdir(root)
    with open(logfile, "w", encoding="utf-8") as log:
        sys.stdout = sys.stderr = log
        from research.cli import main as cli_main
        code = cli_main(["serve", "--mode", env["PELAB_MODE"]])
        if code:
            raise SystemExit(code)


def smoke(output, proxy=False, root=ROOT):
    root, output = Path(root).resolve(), Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if not free(8000) or (proxy and not free(5173)):
        raise RuntimeError("PORT_IN_USE: cần cổng 8000/5173 rảnh. Không dừng dịch vụ của người dùng.")
    backend = vite = None
    with tempfile.TemporaryDirectory(prefix="pelab-http-") as state, (output.parent / "http-vite.log").open("wb") as vite_log:
        env = {k: v for k, v in os.environ.items() if not k.startswith("PELAB_") and k != "PYTHONPATH"}
        env.update(PYTHONUTF8="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1",
                   PELAB_MODE="development" if proxy else "demo", PELAB_DATA_DIR=str(Path(state) / "state"),
                   PELAB_MODEL_DIR=str(Path(state) / "models"), PELAB_SCHEMA_FILE=str(Path(state) / "schema.json"),
                   PELAB_ENVIRONMENT="host-known-benign", PELAB_WORKERS="1")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            backend = mp.get_context("spawn").Process(target=serve_child, args=(str(root), env, str(output.parent / "http-backend.log")))
            backend.start()
            wait_http("http://127.0.0.1:8000/api/health", backend)
            _, body, _ = request("http://127.0.0.1:8000/api/readiness")
            readiness = json.loads(body)
            assert readiness["service_ready"] and not readiness["inference_ready"] and readiness["models"] == []
            assert readiness["analyses"]["total"] == 0 and readiness["experiment_count"] == 0 and readiness["frontend"]["built"]
            html = request("http://127.0.0.1:8000/")[1].decode("utf-8")
            assert '<div id="root">' in html
            assert request("http://127.0.0.1:8000/lich-su")[1].decode("utf-8") == html
            assets = re.findall(r'(?:src|href)="(/assets/[^\"]+)"', html)
            assert assets and not re.search(r'(?:src|href)="(?:https?:)?//', html)
            for asset in assets:
                status, content, _ = request("http://127.0.0.1:8000" + asset)
                assert status == 200 and content and content != html.encode("utf-8")
            try:
                request("http://127.0.0.1:8000/api/unknown")
                raise AssertionError("API lạ rơi vào SPA")
            except urllib.error.HTTPError as exc:
                assert exc.code == 404
            assert json.loads(request("http://127.0.0.1:8000/api/analyses")[1])["total"] == 0
            proxy_value = None
            if proxy:
                node = shutil.which("node")
                if not node:
                    raise RuntimeError("Cần Node để kiểm tra Vite proxy.")
                vite = subprocess.Popen([node, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
                                        cwd=root / "frontend", env=env, stdout=vite_log, stderr=subprocess.STDOUT, creationflags=flags)
                wait_http("http://127.0.0.1:5173/", vite)
                proxy_value = json.loads(request("http://127.0.0.1:5173/api/health")[1])
                assert proxy_value["service"] == "PE Insight Lab" and proxy_value["status"] == "ok"
            result = {"status": "passed", "checked_at": utc(), "readiness": readiness, "spa": True, "assets_checked": assets,
                      "api_unknown_404": True, "proxy": proxy_value, "sqlite_empty": True,
                      "scope": "API/SPA/assets thật; upload/worker/SQLite/report nằm trong pytest; không suy luận PE thật",
                      "owned_processes_stopped_in_finally": True, "vmware_tested": False}
            save(output, result)
            return result
        finally:
            stop(vite)
            stop(backend)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--proxy", action="store_true")
    args = p.parse_args(argv)
    try:
        print(json.dumps(smoke(args.output, args.proxy), ensure_ascii=False))
        return 0
    except (OSError, ValueError, AssertionError, RuntimeError, TimeoutError) as exc:
        save(args.output, {"status": "failed", "reason": str(exc), "checked_at": utc()})
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
