"""Trang theo dõi số đo của hai app demo, chạy trên laptop.

    python tool/demo/monitor/monitor.py

Điện thoại cắm cáp USB và bật gỡ lỗi USB. Script tự nối cổng (adb reverse),
mở trình duyệt và giữ kết quả trong build/demo_monitor.json, nên đổi app hay
chạy lại script không mất số. Trang chỉ mở được trên chính laptop này.
"""
import argparse
import json
import os
import shutil
import subprocess
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8765  # same as DemoMonitor._port in the app
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FONTS = ROOT / "assets" / "fonts"
VARIANTS = ("before", "after")
PARTS = ("ocr", "voice", "chat")
MAX_BODY = 1_000_000
RAM_POINTS = 180
KEEP = 20


class Board:
    """Latest numbers of both apps."""

    def __init__(self, path=None, clock=time.time):
        self.path, self.clock = path, clock
        self.lock = threading.Lock()
        self.phone = "missing"
        self.apps = self._load() or self._empty()

    @staticmethod
    def _empty():
        return {v: {"seen": 0, "run": "", "problem": None, "models": None, "temp": None,
                    "ram": [], "ram_peak": 0, "events": {p: [] for p in PARTS}} for v in VARIANTS}

    def _load(self):
        try:
            apps = json.loads(self.path.read_text(encoding="utf-8"))
            return apps if set(apps) == set(VARIANTS) else None
        except (AttributeError, OSError, ValueError, TypeError):
            return None

    def _save(self):
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.apps, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def report(self, data):
        """Adds one report of the phone; ValueError when it is not one."""
        if not isinstance(data, dict) or data.get("variant") not in VARIANTS:
            raise ValueError("unknown app")
        events = data.get("events") or []
        if not isinstance(events, list) or any(
                not isinstance(e, dict) or e.get("part") not in PARTS or "id" not in e for e in events):
            raise ValueError("bad events")
        with self.lock:
            app = self.apps[data["variant"]]
            now = self.clock()
            if app["run"] != data.get("run"):
                app["run"], app["ram"], app["ram_peak"] = data.get("run"), [], 0
            app.update(seen=now, problem=data.get("problem"), models=data.get("models") or app["models"],
                       temp=data.get("batteryTempC"))
            ram_kb = data.get("ramKb") if isinstance(data.get("ramKb"), (int, float)) else None
            new = False
            for event in events:
                known = app["events"][event["part"]]
                if all(e["id"] != event["id"] for e in known):  # a lost reply makes the phone resend
                    number = known[-1].get("number", len(known)) + 1 if known else 1
                    known.append({**event, "number": number})
                    del known[:-KEEP]
                    new = True
                    peak_kb = event.get("peakRamKb")
                    if isinstance(peak_kb, (int, float)):
                        ram_kb = max(ram_kb, peak_kb) if ram_kb is not None else peak_kb
            if ram_kb is not None:
                app["ram"] = (app["ram"] + [[round(now, 1), ram_kb]])[-RAM_POINTS:]
                # The chart forgets old points; this is the peak of the whole app run.
                app["ram_peak"] = max(app.get("ram_peak") or 0, ram_kb)
            if new:
                self._save()

    def reset(self):
        with self.lock:
            self.apps = self._empty()
            self._save()

    def state(self):
        with self.lock:
            now = self.clock()
            return {"phone": self.phone, "now": now,
                    "apps": {v: {**a, "live": now - a["seen"] < 4} for v, a in self.apps.items()}}


def handler(board):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status, body=b"{}", kind="application/json; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            if (self.headers.get("Transfer-Encoding") or "").lower() != "chunked":
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 <= length <= MAX_BODY:
                    raise ValueError("bad length")
                return self.rfile.read(length)
            # Dart's HttpClient sends chunks when the app sets no length.
            body = b""
            while True:
                size = int(self.rfile.readline(100).split(b";")[0], 16)
                if size < 0 or len(body) + size > MAX_BODY:
                    raise ValueError("body too large")
                if size == 0:
                    while self.rfile.readline(1000).strip():
                        pass
                    return body
                body += self.rfile.read(size)
                self.rfile.readline(10)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/":
                self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif path == "/state":
                self._send(200, json.dumps(board.state(), ensure_ascii=False).encode())
            elif path in ("/font/400", "/font/600", "/font/700"):
                self._send(200, (FONTS / f"BeVietnamPro-{path[-3:]}.ttf").read_bytes(), "font/ttf")
            else:
                self._send(404)

        def do_POST(self):
            # Another website cannot send JSON here without a CORS check, which fails.
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return self._send(400)
            try:
                body = self._body()
            except ValueError:
                return self._send(400)
            if self.path == "/reset":
                board.reset()
                return self._send(200)
            if self.path != "/report":
                return self._send(404)
            try:
                board.report(json.loads(body))
            except (ValueError, TypeError):
                return self._send(400)
            self._send(200)

    return Handler


def find_adb():
    sdk = Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk/platform-tools/adb.exe"
    return shutil.which("adb") or (str(sdk) if sdk.exists() else None)


def connect_phone(adb):
    """Opens the way from the phone to this page; the cable may be replugged."""
    def run(*args):
        return subprocess.run([adb, *args], capture_output=True, text=True, timeout=15)
    try:
        lines = [line.split() for line in run("devices").stdout.splitlines()[1:] if line.strip()]
        if any(len(p) > 1 and p[1] == "unauthorized" for p in lines):
            return "unauthorized"
        serials = [p[0] for p in lines if len(p) > 1 and p[1] == "device"]
        done = [run("-s", s, "reverse", f"tcp:{PORT}", f"tcp:{PORT}").returncode == 0 for s in serials]
        return "ready" if any(done) else "missing"
    except (OSError, subprocess.SubprocessError):
        return "missing"


def main():
    parser = argparse.ArgumentParser(description="Trang theo dõi hai app demo")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    board = Board(ROOT / "build" / "demo_monitor.json")
    server = ThreadingHTTPServer(("127.0.0.1", PORT), handler(board))
    adb = find_adb()

    def watch():
        while True:
            board.phone = connect_phone(adb) if adb else "no_adb"
            time.sleep(3)

    threading.Thread(target=watch, daemon=True).start()
    url = f"http://127.0.0.1:{PORT}/"
    print(f"Trang theo doi: {url}  (Ctrl+C de dung)", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
