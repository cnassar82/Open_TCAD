"""Local HTTP server of the web viewer (standard library only).

The browser app (static/) asks for structures, fields, cuts and curves over a small JSON / binary
API; numpy arrays travel as one binary container per request:

    b"OTV1" | uint32 header length | header JSON (padded to 8 bytes) | arrays (8-byte aligned)

and the header lists every array's name, dtype, shape and byte offset.

One server serves every browser window. `ensure_server()` reuses a running one (its port is kept in
~/.cache/open_tcad/viewer.json), so opening a file from the workbench while the viewer is open
shows it in a new window of the same viewer. The server stops by itself once no window has
pinged it for IDLE_SECONDS (a window pings every 10 s).

Docker: OPEN_TCAD_WEBGL_HOST=0.0.0.0 and OPEN_TCAD_WEBGL_PORT=8765 (published with -p) as before.

Access: the API reads and lists files, so every API call must carry the user's secret token
(X-OTV header; kept in ~/.cache/open_tcad/viewer_token, mode 600). The page learns it from the
address the launcher opens (#t=..., a fragment) and keeps it in the browser's storage for this origin. On a
loopback address the Host header must name the loopback host and port (no DNS rebinding), and an
Origin header, when sent, must match the Host.
"""
from __future__ import annotations

import hmac
import http.server
import json
import math
import mimetypes
import os
import secrets
import signal
import socketserver
import struct
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
import model  # noqa: E402
from fabapi import FabAPI  # noqa: E402

STATIC = _HERE / "static"
STATE_FILE = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")) / "open_tcad" / "viewer.json"
IDLE_SECONDS = float(os.environ.get("OPEN_TCAD_VIEWER_IDLE", "120"))
TOKEN_FILE = STATE_FILE.parent / "viewer_token"
API_HEADER = "X-OTV"          # every API call carries the token in it (a custom header: CORS preflight)
MAX_BODY = 16 << 20
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_DTYPES = {np.dtype(np.float32): "f32", np.dtype(np.int32): "i32", np.dtype(np.uint8): "u8"}


_TOKEN: str | None = None


def _read_token() -> str | None:
    try:
        tok = TOKEN_FILE.read_text().strip()
    except OSError:
        return None
    return tok if len(tok) >= 16 else None


def user_token() -> str:
    """The user's viewer token (created once, readable by the user only). It is kept for the
    process, so the server and the page address agree even where the file cannot be written."""
    global _TOKEN
    if _TOKEN:
        return _TOKEN
    env_tok = os.environ.get("OPEN_TCAD_VIEWER_TOKEN", "").strip()
    if len(env_tok) >= 16:
        _TOKEN = env_tok
        return _TOKEN
    if env_tok:
        print("OPEN_TCAD_VIEWER_TOKEN needs at least 16 characters: ignored, use the address printed below.",
              file=sys.stderr, flush=True)
    tok = _read_token()
    if tok is None:
        tok = secrets.token_urlsafe(24)
        try:
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            try:
                # only one process creates it; the others read the winner's token
                fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write(tok)
            except FileExistsError:
                won = _read_token()
                if won:
                    tok = won
                else:                                  # an empty or broken file: replace it
                    tmp = TOKEN_FILE.with_suffix(f".{os.getpid()}.tmp")
                    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                    with os.fdopen(fd, "w") as f:
                        f.write(tok)
                    os.replace(tmp, TOKEN_FILE)
        except OSError:
            pass                                       # unwritable: this process's token only
    _TOKEN = tok
    return tok


def _write_atomic(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def pack(header: dict, arrays: dict[str, np.ndarray]) -> bytes:
    entries, blobs, offset = [], [], 0
    for name, arr in arrays.items():
        if arr is None:
            continue
        arr = np.ascontiguousarray(arr)
        if arr.dtype == np.float64:
            arr = arr.astype(np.float32)
        elif arr.dtype == np.int64:
            arr = arr.astype(np.int32)
        if arr.dtype not in _DTYPES:
            raise TypeError(f"{name}: dtype {arr.dtype}")
        raw = arr.tobytes()
        entries.append({"name": name, "dtype": _DTYPES[arr.dtype], "shape": list(arr.shape),
                        "offset": offset, "length": len(raw)})
        blobs.append(raw + b"\0" * (-len(raw) % 8))
        offset += len(raw) + (-len(raw) % 8)
    head = json.dumps({**_clean(header), "arrays": entries}, allow_nan=False, default=_json_default).encode()
    head += b" " * (-(len(head) + 8) % 8)
    return b"OTV1" + struct.pack("<I", len(head)) + head + b"".join(blobs)


def _json_default(o):
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return _finite(float(o))
    if isinstance(o, np.ndarray):
        return [_finite(float(v)) if np.issubdtype(o.dtype, np.floating) else v.item() for v in o.ravel()]
    if isinstance(o, Path):
        return str(o)
    raise TypeError(type(o).__name__)


def _finite(v):
    return v if v is None or math.isfinite(v) else None


def _clean(o):
    """JSON-safe copy: NaN/inf -> null, numpy -> python."""
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    if isinstance(o, float):
        return _finite(o)
    if isinstance(o, (np.floating,)):
        return _finite(float(o))
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    return o


def classify(path: Path) -> str:
    if path.is_dir():
        return "dir"
    name = path.name.lower()
    if name.endswith(".measurement.json") or path.suffix.lower() in model.CURVE_SUFFIXES:
        return "curve"
    if path.suffix.lower() in model.STRUCTURE_SUFFIXES:
        return "structure"
    return "other"


class App(FabAPI):
    def __init__(self, token: str | None = None):
        self.token = token or user_token()
        self.store = model.Store()
        self.last_ping = time.time()
        self.instance = os.urandom(6).hex()   # a restarted server has a new one: windows reload
        self.main_seen = 0.0                  # last ping of a main viewer window
        self.pending: list[dict] = []         # files other processes asked a window to show
        self.plock = threading.Lock()
        self.held: dict[str, tuple[float, set]] = {}   # window -> (last ping, documents its panes show)

    # ---- API handlers return (status, content-type, bytes)
    def api(self, method: str, route: str, q: dict, body: dict):
        h = getattr(self, "h_" + route.replace("/", "_").replace("-", "_"), None)
        if h is None:
            return 404, {"error": f"no API {route}"}
        return 200, h(q, body)

    def h_ping(self, q, b):
        self.last_ping = time.time()
        out = {"ok": True, "instance": self.instance, "open": []}
        if q.get("win"):
            with self.plock:
                self.held[str(q["win"])[:64]] = (self.last_ping, set(filter(None, str(q.get("docs", "")).split(","))))
        if q.get("main") == "1":
            with self.plock:
                self.main_seen = self.last_ping
                out["open"], self.pending = self.pending, []
        return out

    def h_request_open(self, q, b):
        """Another process (workbench, a second launch) asks to show a file. Queued for the open
        viewer window when there is one; otherwise the caller opens a browser tab."""
        with self.plock:
            has_window = time.time() - self.main_seen < 6.0
            if has_window and b.get("path"):
                self.pending.append({"path": str(b["path"]), "view": b.get("view") if isinstance(b.get("view"), dict) else None})
        return {"has_window": has_window}

    def h_ls(self, q, b):
        d = Path(q.get("dir") or os.getcwd()).expanduser()
        try:
            d = d.resolve()
            if d.is_file():                       # a file: list its folder
                d = d.parent
            items = []
            for p in sorted(d.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                if p.name.startswith("."):
                    continue
                try:
                    st = p.stat()
                except OSError:
                    continue
                kind = classify(p)
                items.append({"name": p.name, "path": str(p), "type": kind,
                              "size": st.st_size if kind != "dir" else None, "mtime": st.st_mtime})
        except OSError as e:
            return {"error": str(e), "dir": str(d), "parent": str(d.parent), "entries": []}
        return {"dir": str(d), "parent": str(d.parent), "home": str(Path.home()), "entries": items}

    def h_open(self, q, b):
        doc = self.store.open(b["path"])
        return self._doc_info(doc)

    def _doc_info(self, doc):
        return {"id": doc.id, "kind": doc.kind, "title": doc.title, "path": str(doc.path),
                "parent": getattr(doc, "parent", None), "cut": getattr(doc, "cut", None)}

    def h_close(self, q, b):
        """Close a document (and its cuts) unless another browser window still shows it."""
        doc_id, win = str(b["id"]), str(b.get("win") or "")
        now = time.time()
        with self.plock:
            for w, (seen, docs) in list(self.held.items()):
                if now - seen > 30:
                    del self.held[w]               # a window that stopped pinging is gone
        with self.store.lock:
            family = {doc_id} | {k for k, d in self.store.docs.items() if getattr(d, "parent", None) == doc_id}
        with self.plock:
            if any(w != win and docs & family for w, (_, docs) in self.held.items()):
                return {"ok": True, "kept": True}
        self.store.close(doc_id)
        return {"ok": True}

    def _doc(self, doc_id, *kinds):
        doc = self.store.get(doc_id)
        if kinds and not isinstance(doc, kinds):
            raise ValueError(f"document {doc_id} is a {getattr(doc, 'kind', '?')} document")
        return doc

    def h_scene(self, q, b):
        doc = self._doc(q["id"], model.Doc2D, model.Doc3D)
        meta, arrays = doc.scene()
        return ("bin", pack(meta, arrays))

    def h_field(self, q, b):
        doc = self._doc(q["id"], model.Doc2D, model.Doc3D)
        name = q["name"]
        if isinstance(doc, model.Doc2D):
            corner, flat = doc.field(name)
            fin = corner[np.isfinite(corner)]
            return ("bin", pack({"name": name, "range": _range(fin)}, {"corner": corner, "flat": flat}))
        v = doc.field(name).astype(np.float32)
        return ("bin", pack({"name": name, "range": _range(v[np.isfinite(v)])}, {"values": v}))

    def h_depletion(self, q, b):
        doc = self._doc(q["id"], model.Doc2D)
        return ("bin", pack({"level": math.log10(model.sv.DEPLETION_FRACTION)}, {"corner": doc.depletion()}))

    def h_vector(self, q, b):
        doc = self._doc(q["id"], model.Doc2D)
        name = q["name"]
        vec, max_mag, unit = doc.vector(name)
        return ("bin", pack({"name": name, "max_mag": _finite(max_mag), "unit": unit}, {"vectors": vec}))

    def h_cut(self, q, b):
        doc = self.store.cut(b["id"], b["axis"], float(b["value"]))
        return self._doc_info(doc)

    def h_iso(self, q, b):
        doc = self._doc(q["id"], model.Doc3D)
        regions = [int(r) for r in q["regions"].split(",")] if q.get("regions") else None
        out = doc.iso(q["name"], float(q["level"]), regions, q.get("mode", "linear"))
        return ("bin", pack({"n": int(len(out["triangles"]))}, out))

    def h_section(self, q, b):
        doc = self._doc(q["id"], model.Doc3D)
        out = doc.section(q["axis"], float(q["value"]))
        return ("bin", pack({"ranges": out["ranges"]}, {k: out[k] for k in ("a", "b", "t", "triangles")}))

    def h_log(self, q, b):
        """A browser window reports a script error or a lost graphics context (kept in the server log)."""
        sys.stderr.write(f"[browser] {str(b.get('kind', 'error'))[:40]}: {str(b.get('message', ''))[:4000]}\n")
        sys.stderr.flush()
        return {"ok": True}

    def h_probe3d(self, q, b):
        doc = self._doc(q["id"], model.Doc3D)
        return _clean(doc.probe(float(q["x"]), float(q["y"]), float(q["z"])) or {})

    def h_profile(self, q, b):
        doc = self._doc(b["id"], model.Doc2D)
        out = doc.profile(list(b["fields"]), float(b["x0"]), float(b["y0"]), float(b["x1"]), float(b["y1"]),
                          int(b.get("samples", 400)))
        return _clean(out)

    def h_thickness(self, q, b):
        doc = self._doc(b["id"], model.Doc2D)
        xs = np.linspace(float(b["x0"]), float(b["x1"]), min(max(int(b.get("samples", 1)), 1), 10000))
        return {"rows": _clean(doc.thickness(xs))}

    def h_curves(self, q, b):
        return _clean(model.curve_payload(Path(q["path"]).expanduser().resolve()))

    def h_extract(self, q, b):
        return _clean(model.extract_curves(Path(b["path"]).expanduser(), b["x"], b["y"], b.get("method", "VT"),
                                           float(b["criterion"]), float(b.get("width") or 1.0)))

    def h_refdir(self, q, b):
        """Where measured reference CSV files for this file's flow are (or its folder)."""
        p = Path(q["path"]).expanduser().resolve()
        try:
            d = model.sv.reference_csv_dir(p)
        except Exception:      # noqa: BLE001 - a guess only
            d = None
        return {"dir": str(d or (p.parent if p.is_file() else p))}

    def h_overlay(self, q, b):
        return {"series": model.overlay_series(Path(q["path"]).expanduser())}


def _range(v):
    return [float(v.min()), float(v.max())] if v.size else None


def _host_ok(host_header: str | None, bound: str, port: int) -> bool:
    """On a loopback bind the Host must be a loopback name with our port (DNS rebinding sends the
    attacker's name). A wildcard or LAN bind is reached by any name: the token guards it."""
    if bound not in _LOOPBACK:
        return True
    if not host_header:
        return False
    return _authority_ok(host_header, _LOOPBACK, port)


def _authority_ok(authority: str, hosts, port: int) -> bool:
    """host[:port] exactly (no user part, path, query or fragment), host in hosts, port ours."""
    u = urllib.parse.urlsplit("//" + authority)
    try:
        return (u.netloc == authority and u.username is None and not u.path and not u.query
                and not u.fragment and (u.hostname or "") in hosts and (u.port or 80) == port)
    except ValueError:
        return False


def make_handler(app: App):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            if os.environ.get("OPEN_TCAD_VIEWER_LOG"):
                sys.stderr.write("viewer: " + fmt % args + "\n")

        def _send(self, status, ctype, data: bytes, extra=None):
            try:
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True      # the window went away mid-answer

        def _json(self, status, obj):
            self._send(status, "application/json", json.dumps(obj, allow_nan=False).encode())

        def _handle(self, method):
            url = urllib.parse.urlparse(self.path)
            bound, port = self.server.server_address[:2]
            host = self.headers.get("Host")
            if not _host_ok(host, bound, port):
                self.close_connection = True
                return self._json(403, {"error": "unknown host"})
            origin = self.headers.get("Origin")
            # a page of another site, a sandboxed frame or a file (Origin: null) may not call us
            if origin and (origin == "null" or urllib.parse.urlsplit(origin).netloc != host):
                self.close_connection = True
                return self._json(403, {"error": "cross-origin request"})
            if url.path.startswith("/api/"):
                if not hmac.compare_digest(self.headers.get(API_HEADER) or "", app.token):
                    self.close_connection = True
                    return self._json(403, {"error": "missing or wrong viewer token (reopen the viewer from Open TCAD)"})
                q = {k: v[-1] for k, v in urllib.parse.parse_qs(url.query).items()}
                body = {}
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = -1
                if n < 0:
                    self.close_connection = True
                    return self._json(400, {"error": "bad Content-Length"})
                if n > MAX_BODY:
                    self.close_connection = True
                    return self._json(413, {"error": "request too large"})
                if n:
                    try:
                        body = json.loads(self.rfile.read(n) or b"{}")
                    except ValueError:
                        return self._json(400, {"error": "bad JSON"})
                    if not isinstance(body, dict):
                        return self._json(400, {"error": "the request body must be a JSON object"})
                try:
                    status, out = app.api(method, url.path[5:], q, body)
                except (KeyError, ValueError, FileNotFoundError, OSError, TypeError) as e:
                    msg = e.args[0] if isinstance(e, KeyError) and e.args else str(e)
                    return self._json(400, {"error": str(msg)})
                except Exception as e:     # keep the server up; show the error in the window
                    traceback.print_exc()
                    return self._json(500, {"error": f"{type(e).__name__}: {e}"})
                if isinstance(out, tuple) and out[0] == "bin":
                    return self._send(status, "application/octet-stream", out[1])
                return self._json(status, out)
            # static files
            rel = url.path.lstrip("/") or "index.html"
            target = (STATIC / rel).resolve()
            if STATIC.resolve() not in target.parents or not target.is_file():
                target = STATIC / "index.html"      # the app's own routes (?open=...)
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if target.suffix == ".js":
                ctype = "text/javascript"
            self._send(200, ctype + ("; charset=utf-8" if ctype.startswith("text") else ""), target.read_bytes())

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

    return Handler


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(*, host=None, port=None, idle=True, ready=None, app=None):
    """Run the server (blocking). ready(url) is called once it listens."""
    host = host or os.environ.get("OPEN_TCAD_WEBGL_HOST", "127.0.0.1").strip() or "127.0.0.1"
    if port is None:
        try:
            port = int(os.environ.get("OPEN_TCAD_WEBGL_PORT", "0"))
        except ValueError:
            port = 0
    app = app or App()
    httpd = _Server((host, port), make_handler(app))
    real_port = httpd.server_address[1]
    shown = "localhost" if host in ("0.0.0.0", "::", "") else host
    url = f"http://{'[' + shown + ']' if ':' in shown else shown}:{real_port}/"
    try:
        _write_atomic(STATE_FILE, json.dumps({"port": real_port, "pid": os.getpid(), "url": url}))
    except OSError:
        pass
    if idle:
        def watchdog():
            while True:
                time.sleep(5)
                if time.time() - app.last_ping > IDLE_SECONDS and not app.busy():   # wafers still running
                    httpd.shutdown()
                    return
        threading.Thread(target=watchdog, daemon=True).start()
    if ready:
        ready(url)
    if threading.current_thread() is threading.main_thread():
        # a stopped service or closed session sends SIGTERM/SIGHUP: leave the loop below, so the runs are stopped too
        for name in ("SIGTERM", "SIGHUP"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name),
                              lambda *_: threading.Thread(target=httpd.shutdown, daemon=True).start())
    try:
        httpd.serve_forever(poll_interval=0.5)
    finally:
        httpd.server_close()
        app.shutdown_runs()          # stop the wafer fab's simulations: no window could follow them
        try:
            if json.loads(STATE_FILE.read_text()).get("pid") == os.getpid():
                STATE_FILE.unlink()
        except (OSError, ValueError):
            pass
    return app


def _call(url: str, route: str, body: dict | None = None, timeout=2.0):
    req = urllib.request.Request(url + "api/" + route, method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={API_HEADER: user_token(), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def running_server() -> str | None:
    try:
        state = json.loads(STATE_FILE.read_text())
        url = state["url"]
        _call(url, "ping?main=0")
        return url
    except (OSError, ValueError, KeyError):
        return None


def page_url(base: str, path: str | None = None, initial_dir: str | None = None, view: dict | None = None,
             token: str | None = None, fab: str | None = None) -> str:
    """The page address. The token goes in the fragment: browsers never send it, so it is in no
    request line or log."""
    q = {}
    if fab is not None:                    # the wafer fab page, optionally with a deck
        if fab:
            q["deck"] = str(Path(fab).expanduser().resolve())
        return (base + "fab.html" + ("?" + urllib.parse.urlencode(q) if q else "") + "#"
                + urllib.parse.urlencode({"t": token or user_token()}))
    if path:
        q["open"] = str(Path(path).expanduser().resolve())
    if view:
        q["view"] = json.dumps(view)
    if initial_dir:
        q["dir"] = str(Path(initial_dir).expanduser().resolve())
    return base + ("?" + urllib.parse.urlencode(q) if q else "") + "#" + urllib.parse.urlencode({"t": token or user_token()})


def _post(base: str, route: str, body: dict) -> dict:
    import urllib.request
    req = urllib.request.Request(base.rstrip("/") + "/api/" + route, data=json.dumps(body).encode(),
                                 headers={API_HEADER: user_token(), "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


def _open_browser(url: str) -> None:
    """Open url in the user's browser, falling back to Windows host browser under WSL2."""
    if os.environ.get("WSL_DISTRO_NAME"):
        import shutil
        import subprocess
        for cmd in (
            (["wslview", url] if shutil.which("wslview") else None),
            (["powershell.exe", "-NoProfile", "-Command", "Start-Process", url] if shutil.which("powershell.exe") else None),
            (["cmd.exe", "/c", "start", "", url] if shutil.which("cmd.exe") else None),
        ):
            if cmd:
                try:
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
                except OSError:
                    pass
    webbrowser.open(url, new=2)


def launch(path: str | None = None, initial_dir: str | None = None, *, open_browser: bool = True,
           view: dict | None = None, fab: str | None = None) -> int:
    """Show `path` in the viewer: in a running server's window, or a new server and window.
    view: first look of the structure (field, log, abs, mesh, junction, depletion, contours, vmin,
    vmax, y_stretch), as the command line options give it."""
    base = running_server()
    host = os.environ.get("OPEN_TCAD_WEBGL_HOST", "127.0.0.1").strip()
    if base:
        target = page_url(base, path, initial_dir, view, fab=fab)
        shown = False
        if path and fab is None:
            try:
                shown = _post(base, "request_open", {"path": str(Path(path).expanduser().resolve()),
                                                     "view": view}).get("has_window", False)
            except OSError:
                shown = False
        if shown:
            print(f"Open TCAD viewer: shown in the open viewer window ({base})", flush=True)
            return 0
        if open_browser and host not in ("0.0.0.0", "::"):
            _open_browser(target)               # a tab in the browser's window, not a new window
        print(f"Open TCAD viewer: {target}", flush=True)
        return 0

    app = App()

    def ready(url):
        target = page_url(url, path, initial_dir, view, token=app.token, fab=fab)
        print(f"Open TCAD viewer: {target}", flush=True)
        if open_browser and host not in ("0.0.0.0", "::"):
            threading.Thread(target=_open_browser, args=(target,), daemon=True).start()

    serve(ready=ready, idle=host not in ("0.0.0.0", "::"), app=app)
    return 0


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Open TCAD structure and curve viewer (browser)")
    p.add_argument("path", nargs="?")
    p.add_argument("--initial-dir")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--fab", nargs="?", const="", metavar="DECK",
                   help="open the virtual wafer fab (optionally with a process deck)")
    a = p.parse_args(argv)
    return launch(a.path, a.initial_dir, open_browser=not a.no_browser, fab=a.fab)


if __name__ == "__main__":
    raise SystemExit(main())
