"""Zero-dependency local HTTP server and Web-UI backend for LernApp."""

from __future__ import annotations

import argparse
import io
import json
import mimetypes
import shutil
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.config import CONFIG_PATH, load_config, save_config
from core.llm_client import LlamaCppClient
from core.pipeline import PipelineCancelled, run_pipeline
from schemas.validator import normalize_input_params

STATIC_DIR = Path(__file__).resolve().parent / "static"


class JobManager:
    """Thread-safe manager for background material generation jobs."""

    def __init__(self, output_root: Path | None = None, config_path: Path = CONFIG_PATH) -> None:
        self.output_root = (output_root or (ROOT_DIR / "output")).resolve()
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.config_path = config_path
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._cancel_events: dict[str, threading.Event] = {}
        self._current_job_id: str | None = None

    def start_job(
        self,
        raw_params: dict[str, Any],
        client: LlamaCppClient | None = None,
        try_pdf: bool = True,
    ) -> dict[str, Any]:
        params = normalize_input_params(raw_params)
        with self._lock:
            if self._current_job_id:
                active = self._jobs.get(self._current_job_id)
                if active and active["status"] == "running":
                    raise RuntimeError("Es laeuft bereits eine Erstellung. Bitte warten oder zuerst abbrechen.")

            job_id = uuid.uuid4().hex[:12]
            cancel_ev = threading.Event()
            job = {
                "job_id": job_id,
                "status": "running",
                "phase": "Start",
                "progress": 2,
                "params": params,
                "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "finished_at": None,
                "logs": [],
                "result": None,
                "error": None,
            }
            self._jobs[job_id] = job
            self._cancel_events[job_id] = cancel_ev
            self._current_job_id = job_id

        def on_event(ev: dict[str, Any]) -> None:
            with self._lock:
                j = self._jobs[job_id]
                j["phase"] = ev.get("phase", j["phase"])
                j["progress"] = ev.get("progress", j["progress"])
                ts = time.strftime("%H:%M:%S")
                j["logs"].append(f"[{ts}] {ev.get('phase', '')}: {ev.get('message', '')}")

        def worker() -> None:
            try:
                cfg = load_config(self.config_path)
                res = run_pipeline(
                    raw_params=params,
                    config=cfg,
                    client=client,
                    on_event=on_event,
                    cancel_event=cancel_ev,
                    output_root=self.output_root,
                    try_pdf=try_pdf,
                )
                with self._lock:
                    j = self._jobs[job_id]
                    j["status"] = "completed"
                    j["progress"] = 100
                    j["phase"] = "Fertig"
                    j["result"] = res
                    j["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            except PipelineCancelled as exc:
                with self._lock:
                    j = self._jobs[job_id]
                    j["status"] = "cancelled"
                    j["error"] = str(exc)
                    j["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    j["logs"].append(f"[{time.strftime('%H:%M:%S')}] Abgebrochen: {exc}")
            except Exception as exc:
                with self._lock:
                    j = self._jobs[job_id]
                    j["status"] = "failed"
                    j["error"] = str(exc)
                    j["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    j["logs"].append(f"[{time.strftime('%H:%M:%S')}] Fehler: {exc}")

        threading.Thread(target=worker, daemon=True).start()
        return self.get_job(job_id) or {}

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            j = self._jobs.get(job_id)
            return json.loads(json.dumps(j, ensure_ascii=False)) if j else None

    def get_current_job(self) -> dict[str, Any] | None:
        with self._lock:
            if not self._current_job_id:
                return None
            j = self._jobs.get(self._current_job_id)
            return json.loads(json.dumps(j, ensure_ascii=False)) if j else None

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            ev = self._cancel_events.get(job_id)
            if ev:
                ev.set()
                return True
            return False

    def list_packages(self) -> list[dict[str, Any]]:
        packages: list[dict[str, Any]] = []
        if not self.output_root.is_dir():
            return packages

        for pkg_dir in sorted(self.output_root.iterdir(), reverse=True):
            if not pkg_dir.is_dir():
                continue
            params_path = pkg_dir / "input_params.json"
            if not params_path.is_file():
                continue
            try:
                params = json.loads(params_path.read_text(encoding="utf-8"))
            except Exception:
                continue

            titel = params.get("thema", pkg_dir.name)
            mat_path = pkg_dir / "material.json"
            if mat_path.is_file():
                try:
                    titel = json.loads(mat_path.read_text(encoding="utf-8")).get("titel", titel)
                except Exception:
                    pass

            score = None
            val_path = pkg_dir / "validation_summary.json"
            if val_path.is_file():
                try:
                    val = json.loads(val_path.read_text(encoding="utf-8"))
                    score = val.get("critic", {}).get("qualitaets_score_0_bis_100")
                except Exception:
                    pass

            files = sorted(
                p.name
                for p in pkg_dir.iterdir()
                if p.is_file() and p.suffix.lower() in (".html", ".pdf")
            )
            packages.append(
                {
                    "package_name": pkg_dir.name,
                    "titel": titel,
                    "fach": params.get("fach", ""),
                    "schuljahr": params.get("schuljahr", ""),
                    "schultyp": params.get("schultyp", ""),
                    "lerndauer_minuten": params.get("lerndauer_minuten", ""),
                    "ausgabe_modus": params.get("ausgabe_modus", ""),
                    "quality_score": score,
                    "files": files,
                    "params": params,
                }
            )
        return packages

    def delete_package(self, pkg_name: str) -> bool:
        pkg_dir = (self.output_root / pkg_name).resolve()
        if not pkg_dir.is_relative_to(self.output_root) or pkg_dir == self.output_root or not pkg_dir.is_dir():
            return False
        shutil.rmtree(pkg_dir)
        return True


def make_handler(job_manager: JobManager):
    class LernAppHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, data: bytes, content_type: str, filename: str | None = None) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(min(length, 25_000_000))
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8"))

        def _serve_file_safe(self, base_dir: Path, rel_parts: list[str]) -> None:
            try:
                target = (base_dir.joinpath(*rel_parts)).resolve()
                if not target.is_relative_to(base_dir.resolve()) or not target.is_file():
                    self._send_json({"error": "Datei nicht gefunden"}, HTTPStatus.NOT_FOUND)
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                if not ctype:
                    ctype = "application/octet-stream"
                if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                    ctype += "; charset=utf-8"
                self._send_bytes(target.read_bytes(), ctype)
            except Exception:
                self._send_json({"error": "Ungueltiger Dateipfad"}, HTTPStatus.BAD_REQUEST)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/index.html":
                self._serve_file_safe(STATIC_DIR, ["index.html"])
                return

            if path.startswith("/static/"):
                rel = [urllib.parse.unquote(p) for p in path[len("/static/"):].split("/") if p]
                self._serve_file_safe(STATIC_DIR, rel)
                return

            if path == "/api/config":
                self._send_json(load_config(job_manager.config_path))
                return

            if path == "/api/llm/test":
                cfg = load_config(job_manager.config_path)
                client = LlamaCppClient(
                    base_url=cfg["llm_base_url"],
                    model=cfg.get("llm_model", ""),
                    api_key=cfg.get("llm_api_key", ""),
                    timeout_seconds=10,
                )
                self._send_json(client.test_connection())
                return

            if path == "/api/jobs/current":
                self._send_json(job_manager.get_current_job() or {"status": "idle"})
                return

            if path.startswith("/api/jobs/"):
                job_id = path[len("/api/jobs/"):].strip("/")
                job = job_manager.get_job(job_id)
                if not job:
                    self._send_json({"error": "Job nicht gefunden"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json(job)
                return

            if path == "/api/packages":
                self._send_json({"packages": job_manager.list_packages()})
                return

            if path.startswith("/api/packages/") and path.endswith("/zip"):
                pkg_name = urllib.parse.unquote(path[len("/api/packages/"):-len("/zip")].strip("/"))
                pkg_dir = (job_manager.output_root / pkg_name).resolve()
                if not pkg_dir.is_relative_to(job_manager.output_root) or not pkg_dir.is_dir():
                    self._send_json({"error": "Paket nicht gefunden"}, HTTPStatus.NOT_FOUND)
                    return
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    for p in sorted(pkg_dir.iterdir()):
                        if p.is_file() and p.suffix.lower() in (".html", ".pdf"):
                            zf.write(p, arcname=p.name)
                self._send_bytes(buf.getvalue(), "application/zip", filename=f"{pkg_name}.zip")
                return

            if path.startswith("/files/"):
                parts = [urllib.parse.unquote(p) for p in path[len("/files/"):].split("/") if p]
                if len(parts) < 2:
                    self._send_json({"error": "Ungueltiger Pfad"}, HTTPStatus.BAD_REQUEST)
                    return
                self._serve_file_safe(job_manager.output_root, parts)
                return

            self._send_json({"error": "Nicht gefunden"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/config":
                try:
                    updates = self._read_json_body()
                    cfg = save_config(updates, job_manager.config_path)
                    self._send_json(cfg)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/jobs":
                try:
                    raw_params = self._read_json_body()
                    job = job_manager.start_job(raw_params)
                    self._send_json(job, HTTPStatus.ACCEPTED)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                except RuntimeError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.CONFLICT)
                return

            if path.startswith("/api/jobs/") and path.endswith("/cancel"):
                job_id = path[len("/api/jobs/"):-len("/cancel")].strip("/")
                ok = job_manager.cancel_job(job_id)
                self._send_json({"cancelled": ok})
                return

            if path == "/api/server/shutdown":
                self._send_json({"shutting_down": True})
                threading.Timer(0.25, self.server.shutdown).start()
                return

            self._send_json({"error": "Nicht gefunden"}, HTTPStatus.NOT_FOUND)

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path.startswith("/api/packages/"):
                pkg_name = urllib.parse.unquote(path[len("/api/packages/"):].strip("/"))
                if not pkg_name or "/" in pkg_name or "\\" in pkg_name:
                    self._send_json({"error": "Ungueltiger Paketname"}, HTTPStatus.BAD_REQUEST)
                    return
                ok = job_manager.delete_package(pkg_name)
                if not ok:
                    self._send_json({"error": "Paket nicht gefunden"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json({"deleted": True, "package_name": pkg_name})
                return

            self._send_json({"error": "Nicht gefunden"}, HTTPStatus.NOT_FOUND)

    return LernAppHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8766,
    output_root: Path | None = None,
    config_path: Path = CONFIG_PATH,
) -> tuple[ThreadingHTTPServer, JobManager]:
    jm = JobManager(output_root=output_root, config_path=config_path)
    httpd = ThreadingHTTPServer((host, port), make_handler(jm))
    return httpd, jm


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description="Startet die lokale LernApp Web-UI.")
    parser.add_argument("--host", default=cfg.get("server_host", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(cfg.get("server_port", 8766)))
    parser.add_argument("--no-browser", action="store_true", help="Browser nicht automatisch oeffnen")
    args = parser.parse_args()

    httpd, _ = create_server(host=args.host, port=args.port)
    url = f"http://{args.host}:{args.port}"
    print(f"LernApp Web-UI laeuft unter: {url}")
    print(f"Konfiguriertes llama.cpp Backend: {cfg['llm_base_url']}")
    print("Zum Beenden Strg+C druecken.")

    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nLernApp wird beendet.")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
