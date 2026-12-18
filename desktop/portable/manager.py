"""Colibri Portable's loopback-only setup controller (standard library only).

Uses the packaged upstream CLI and chat UI. No engine code is replaced.
"""
from __future__ import annotations
import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler
import webbrowser

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime"
PY = RUNTIME / "python-runtime" / ("python.exe" if os.name == "nt" else "bin/python3")
COLI = RUNTIME / "coli"
UI = ROOT / "setup-ui"
if os.name == "nt":
    DATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "ColibriPortable"
elif sys.platform == "darwin":
    DATA = Path.home() / "Library/Application Support/ColibriPortable"
else:
    DATA = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "colibri-portable"
BACKENDS = {"auto", "cpu", "cuda", "vulkan"}
CONTEXTS = {0, 2048, 4096, 8192, 16384, 32768}
LOCAL = build_opener(ProxyHandler({}))

def validate_selection(preview, model, ctx, consent):
    if consent is not True or type(ctx) is not int or ctx not in CONTEXTS:
        raise ValueError("Approve the model download and select a valid context.")
    if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+", model):
        raise ValueError("Invalid model identifier.")
    if not any(m.get("id") == model and m.get("fits") is True and m.get("kind") == "text"
               for m in preview.get("models", [])):
        raise ValueError("Select a compatible text model.")
    return ["setup", "--yes", "--no-start", "--no-browser", "--model", model,
            "--dir", preview["storage"], "--backend", preview["backend"],
            "--host", "127.0.0.1", "--ctx", str(ctx)]

def json_out(raw):
    try:
        return json.loads(raw)
    except ValueError:
        for index, line in enumerate(raw.splitlines()):
            if line.lstrip().startswith(("{", "[")):
                try:
                    return json.loads("\n".join(raw.splitlines()[index:]))
                except ValueError:
                    continue
    raise ValueError(raw[-3000:] or "No JSON returned by Colibri")

def child_options():
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}

def stop_process(p):
    if p is None or p.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **child_options())
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGTERM)
    try:
        p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGKILL)
        p.kill()
        p.wait(timeout=5)

def browser(url, no_browser=False):
    if not no_browser:
        webbrowser.open(url, new=2)

def local_http(url, timeout=2):
    try:
        with LOCAL.open(url, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False

def free_chat_port():
    for port in range(18790, 18810):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                pass
    raise RuntimeError("No free local port for the chat interface.")

class Controller:
    def __init__(self, no_browser=False):
        self.lock = threading.RLock()
        self.state = {"key":"checking","detail":"","bad":False}
        self.preview = None
        self.pending = None
        self.chat_process = None
        self.owned_port = None
        self.chat_url = None
        self.cancelled = False
        self.busy = False
        self.closing = False
        self.no_browser = no_browser
        self.env = dict(os.environ, COLI_SETUP_HOME=str(DATA), PYTHONUTF8="1",
                        PYTHONUNBUFFERED="1", NO_COLOR="1")
        # Python in the archive must not load ambient user-site packages.
        self.env["PYTHONNOUSERSITE"] = "1"
        self.env.pop("PYTHONHOME", None)
        self.env.pop("PYTHONPATH", None)
        # A public Mozilla CA bundle avoids missing OpenSSL trust stores in the
        # relocatable interpreter. Preserve an explicitly configured CA file.
        self.env.setdefault("SSL_CERT_FILE", str(ROOT / "ca-bundle.pem"))
        if sys.platform == "darwin":
            lib = str(RUNTIME / "lib")
            previous = self.env.get("DYLD_LIBRARY_PATH")
            self.env["DYLD_LIBRARY_PATH"] = lib + (os.pathsep + previous if previous else "")
        self.preferred = None
        self.storage = str(Path.home() / "colibri-models")
        self.log = DATA / "controller.log"
        self.server = None

    def set(self, key, detail="", bad=False):
        with self.lock:
            self.state = {"key":key, "detail":str(detail)[-3500:], "bad":bad,
                          "chatUrl":self.chat_url}

    def run(self, args, script=COLI, json_result=False):
        # Output file avoids pipe deadlocks during a long download; one command
        # runs at a time in the controller's serialized worker.
        log_path = DATA / "command-current.log"
        stderr_path = DATA / "command-current-error.log"
        with log_path.open("wb") as out, stderr_path.open("wb") as err:
            with self.lock:
                if self.cancelled or self.closing:
                    raise RuntimeError("Operation paused.")
                p = subprocess.Popen([str(PY), str(script), *args], cwd=RUNTIME,
                                     env=self.env, stdin=subprocess.DEVNULL,
                                     stdout=out, stderr=err, **child_options())
                self.pending = p
            rc = p.wait()
            with self.lock:
                self.pending = None
                cancelled = self.cancelled
        raw = log_path.read_text(encoding="utf-8", errors="replace")
        error = stderr_path.read_text(encoding="utf-8", errors="replace")
        if cancelled:
            raise RuntimeError("Installation paused. Partial files are retained.")
        if rc:
            raise RuntimeError((error + "\n" + raw)[-3500:] or f"Colibri exited with code {rc}.")
        return json_out(raw) if json_result else raw

    def inspect(self):
        return self.run(["status", "--json"], json_result=True)

    def start_worker(self, fn, error_key):
        with self.lock:
            if self.busy or self.closing:
                raise RuntimeError("Colibri is busy.")
            self.busy = True
            self.cancelled = False
        def worker():
            try:
                fn()
            except Exception as e:
                self.set("setup_cancelled" if self.cancelled else error_key, str(e), True)
            finally:
                with self.lock:
                    self.busy = False
                    self.cancelled = False
        threading.Thread(target=worker, daemon=True).start()

    def initialize(self):
        self.set("checking")
        report = self.inspect()
        setup = report.get("setup") or {}
        self.preferred = (setup.get("model") or {}).get("id")
        if setup.get("model_dir"):
            self.storage = str(Path(setup["model_dir"]).parent)
        if setup.get("ready"):
            self.start_chat(report)
        else:
            self.set("not_set_up")

    def ensure_idle(self):
        report = self.inspect()
        if (report.get("install") or {}).get("running"):
            raise RuntimeError("Another setup is active. Wait for it or close the other application.")
        if (report.get("server") or {}).get("state") in ("ready", "loading"):
            raise RuntimeError("A Colibri server is already running. Check existing setup.")

    def scan(self, storage, backend):
        if not isinstance(storage, str) or len(storage) > 2048 or "\0" in storage or storage.startswith("-"):
            raise ValueError("Invalid model storage folder.")
        if backend not in BACKENDS:
            raise ValueError("Invalid backend.")
        def work():
            self.set("setup_scanning")
            self.ensure_idle()
            target = str(Path(storage or self.storage).expanduser().absolute())
            hw = self.run(["--json", target], script=RUNTIME / "setup_hw.py", json_result=True)
            target = hw["disk"]["path"]
            models = self.run(["setup", "--list", "--json", "--dir", target, "--backend", backend],
                              json_result=True)
            if not isinstance(models, list):
                raise RuntimeError("Invalid model catalog response.")
            with self.lock:
                self.preview = {"hardware":hw, "models":models, "storage":target,
                                "backend":backend, "preferred":self.preferred}
                self.storage = target
                self.set("setup_ready")
        self.start_worker(work, "setup_scan_failed")

    def install(self, model, ctx, consent):
        with self.lock:
            if self.preview is None or self.state["key"] not in {"setup_ready","setup_failed","setup_cancelled"}:
                raise RuntimeError("Detect hardware before installing.")
            args = validate_selection(self.preview, model, ctx, consent)
        def work():
            self.set("setup_installing")
            self.ensure_idle()
            self.run(args)
            report = self.inspect()
            if not (report.get("setup") or {}).get("ready"):
                raise RuntimeError("Setup did not report a usable configuration.")
            with self.lock:
                if self.cancelled:
                    raise RuntimeError("Installation paused.")
                self.set("checking")
            self.start_chat(report)
        self.start_worker(work, "setup_failed")

    def pause(self):
        with self.lock:
            if self.state["key"] != "setup_installing":
                raise RuntimeError("No installation is running.")
            self.cancelled = True
            self.set("setup_cancelling")
            p = self.pending
        threading.Thread(target=stop_process, args=(p,), daemon=True).start()

    def snapshot(self):
        with self.lock:
            preview = self.preview
            pid = self.pending.pid if self.pending else None
        progress = None
        try:
            p = json.loads((DATA / "install-state.json").read_text(encoding="utf-8"))
            if pid is not None and p.get("pid") == pid:
                progress = p
        except (OSError, ValueError):
            pass
        return {"preview":preview, "progress":progress}

    def start_chat(self, report):
        current = report.get("server") or {}
        if current.get("state") not in ("ready", "loading"):
            self.set("starting")
            current = self.run(["start", "--json", "--no-browser", "--no-ui"], json_result=True)
            url = current["urls"]["anthropic_base_url"]
            self.owned_port = urlsplit(url).port
        base = current["urls"]["anthropic_base_url"].rstrip("/")
        u = urlsplit(base)
        if u.scheme != "http" or u.hostname not in {"127.0.0.1", "localhost"} or not u.port:
            raise RuntimeError("Unexpected server address; local-only setup requires a loopback API.")
        start = time.monotonic()
        while not local_http(base + "/health"):
            if self.closing:
                return
            elapsed = int(time.monotonic() - start)
            self.set("loading", str(elapsed))
            if elapsed >= 600:
                raise RuntimeError("Model is taking too long to load. Check Colibri logs or retry.")
            if elapsed > 15 and elapsed % 10 == 0:
                st = self.inspect().get("server") or {}
                if st.get("state") == "stopped":
                    raise RuntimeError("Inference server stopped. Review the serve log in " + str(DATA))
            time.sleep(1)
        self.set("page")
        if self.chat_process is not None:
            stop_process(self.chat_process)
        port = free_chat_port()
        with (DATA / "chat.log").open("ab") as log:
            self.chat_process = subprocess.Popen([str(PY), str(RUNTIME / "ui/server.py"),
                 "--host", "127.0.0.1", "--port", str(port), "--backend", base],
                 cwd=RUNTIME, env=self.env, stdin=subprocess.DEVNULL, stdout=log,
                 stderr=log, **child_options())
        url = f"http://127.0.0.1:{port}/"
        for _ in range(100):
            if local_http(url):
                self.chat_url = url
                self.set("chat_ready")
                browser(url, self.no_browser)
                return
            if self.chat_process.poll() is not None:
                break
            time.sleep(.3)
        raise RuntimeError("Chat server could not start. Review " + str(DATA / "chat.log"))

    def close(self):
        with self.lock:
            self.closing = True
            self.cancelled = True
            p = self.pending
            self.set("closing")
        stop_process(p)
        stop_process(self.chat_process)
        if self.owned_port is not None:
            with contextlib.suppress(Exception):
                subprocess.run([str(PY), str(COLI), "stop", "--port", str(self.owned_port)],
                    cwd=RUNTIME, env=self.env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    timeout=45, **child_options())
        if self.server:
            self.server.shutdown()

    def dispatch(self, command, args):
        if command == "status":
            with self.lock:
                return dict(self.state)
        if command == "setup_snapshot":
            return self.snapshot()
        if command == "setup_scan":
            self.scan(args.get("storage", ""), args.get("backend", "auto"))
        elif command == "setup_install":
            self.install(args.get("model"), args.get("ctx"), args.get("consent"))
        elif command == "setup_cancel":
            self.pause()
        elif command == "retry":
            self.start_worker(self.initialize, "start_failed")
        elif command == "shutdown":
            with self.lock:
                if self.busy:
                    raise RuntimeError("Wait for startup or pause the active installation before quitting.")
            threading.Thread(target=self.close, daemon=True).start()
        else:
            raise ValueError("Unknown command.")
        return None

class ControlServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, controller):
        self.controller = controller
        self.token = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.host}/"
        self.origin = f"http://{self.host}"

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            self.send(403,b"Forbidden","text/plain")
            return
        mapping = {"/":("index.html","text/html; charset=utf-8"),
                   "/loader.js":("loader.js","application/javascript"),
                   "/bridge.js":("bridge.js","application/javascript")}
        file = mapping.get(self.path)
        if not file:
            self.send(404,b"Not found","text/plain")
            return
        data = (UI / file[0]).read_bytes()
        if file[0] == "index.html":
            data = data.replace(b"__CONTROL_TOKEN__", self.server.token.encode())
        self.send(200,data,file[1])

    def do_POST(self):
        # Reject browser cross-site requests and DNS rebinding. No CORS.
        if (self.path != "/rpc" or self.headers.get("Host") != self.server.host
           or self.headers.get("Origin") != self.server.origin
           or not secrets.compare_digest(self.headers.get("X-Colibri-Token",""), self.server.token)):
            self.send(403,b"Forbidden","text/plain")
            return
        try:
            length = int(self.headers.get("Content-Length","0"))
            if not 0 < length <= 16384:
                raise ValueError("Invalid request length.")
            msg = json.loads(self.rfile.read(length))
            result = self.server.controller.dispatch(msg["command"], msg.get("args") or {})
            self.send(200,json.dumps({"result":result}).encode(),"application/json")
        except Exception as e:
            self.send(400,json.dumps({"error":str(e)}).encode(),"application/json")

def acquire_lock():
    """OS-released lock; a second launch reopens the running controller."""
    f = (DATA / "instance.lock").open("a+b")
    f.seek(0, 2)
    if f.tell() == 0:
        f.write(b"0")
        f.flush()
    f.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = acquire_lock()
    if lock is None:
        for _ in range(20):
            try:
                url = (DATA / "control-url.txt").read_text().strip()
                if re.fullmatch(r"http://127\.0\.0\.1:\d+/",url) and local_http(url):
                    browser(url,args.no_browser)
                    return
            except OSError:
                pass
            time.sleep(.25)
        raise RuntimeError("Another Colibri instance is starting. Try again shortly.")
    controller = Controller(args.no_browser)
    server = ControlServer(controller)
    controller.server = server
    (DATA / "control-url.txt").write_text(server.url,encoding="utf-8")
    print(server.url, flush=True)
    controller.start_worker(controller.initialize, "start_failed")
    browser(server.url,args.no_browser)
    try:
        server.serve_forever(poll_interval=.3)
    except KeyboardInterrupt:
        # serve_forever has already returned; avoid calling shutdown on it
        # from the same thread.
        controller.server = None
        controller.close()
    finally:
        server.server_close()
        (DATA / "control-url.txt").unlink(missing_ok=True)
        lock.close()

if __name__ == "__main__":
    try:
        main()
    except Exception:
        DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (DATA / "launcher-error.log").open("a",encoding="utf-8") as log:
            traceback.print_exc(file=log)
        raise
