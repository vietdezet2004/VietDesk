"""Opt-in read-only host dashboard over the paired phone's ADB reverse tunnel."""

from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import subprocess
import threading
import time


class _Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def log_message(self, *_):
        pass

    def _serve(self):
        companion = self.server.companion
        if self.headers.get("Host") != f"127.0.0.1:{companion.remote_port}":
            self._reply(403)
            return
        authorization = self.headers.get("Authorization", "")
        token = authorization.removeprefix("Bearer ") if authorization.startswith("Bearer ") else ""
        if self.command == "GET" and self.path == "/display.ts":
            self._display(companion, token)
            return
        try:
            code, payload = companion.request(self.command, self.path, token)
        except (OSError, RuntimeError):
            code, payload = 503, {}
        self._reply(code, payload)

    do_GET = _serve
    do_POST = _serve

    def _display(self, companion, token):
        code, display = companion.video(token)
        if not display:
            self._reply(code)
            return
        try:
            process = display.attach()
        except OSError:
            process = None
        if not process:
            self._reply(409)
            return
        try:
            self.send_response(200)
            self.send_header("Content-Type", "video/mp2t")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            display.forward(process, self.wfile.write)
        except OSError:
            pass
        finally:
            display.detach(process)

    def _reply(self, code, payload=None):
        body = json.dumps(payload or {}, allow_nan=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        with suppress(OSError):
            self.wfile.write(body)


class HostCompanion:
    def __init__(self, adb, serial, metrics, quotas=None):
        self.adb, self.serial, self.metrics, self.quotas = adb, serial, metrics, quotas
        self.lock = threading.Lock()
        self.inactive = False
        self.ticket = secrets.token_urlsafe(24)
        self.token = None
        self.display = None
        self.invite_expires = time.monotonic() + 120
        self.session_expires = 0
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.http.companion = self
        self.local = f"tcp:{self.http.server_port}"
        try:
            self.remote_port = int(adb.run("reverse", "--no-rebind", "tcp:0", self.local, serial=serial))
            if not 1 <= self.remote_port <= 65535:
                raise ValueError
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
            self.http.server_close()
            raise RuntimeError("ADB chưa mở được đường hầm Bảng hiệu năng.") from None
        self.thread = threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self.thread.start()

    @staticmethod
    def _matches(candidate, expected):
        return bool(expected and candidate.isascii() and secrets.compare_digest(candidate, expected))

    def invitation(self):
        with self.lock:
            if self.ticket and not self.inactive and time.monotonic() < self.invite_expires:
                return f"vietdesk://dashboard/{self.remote_port}/{self.ticket}"
        return None

    def expired(self):
        with self.lock:
            deadline = self.session_expires if self.token else self.invite_expires
            return self.inactive or time.monotonic() >= deadline

    def paired(self):
        with self.lock:
            return bool(self.token and not self.inactive and time.monotonic() < self.session_expires)

    def request(self, method, path, token):
        with self.lock:
            now = time.monotonic()
            if self.inactive:
                return 401, {}
            if (method, path) == ("POST", "/pair"):
                if now >= self.invite_expires or not self._matches(token, self.ticket):
                    return 401, {}
                self.ticket = None
                self.token = secrets.token_urlsafe(32)
                self.session_expires = now + 120
                return 200, {"token": self.token}
            if (method, path) == ("POST", "/disconnect"):
                if now >= self.session_expires or not self._matches(token, self.token):
                    return 401, {}
                self.inactive = True
                self.token = None
                if self.display:
                    self.display.closed.set()
                return 200, {}
            if (method, path) != ("GET", "/snapshot"):
                return 404, {}
            if now >= self.session_expires or not self._matches(token, self.token):
                return 401, {}
            self.session_expires = now + 120
        snapshot = {"metrics": self.metrics.sample()}
        if self.quotas:
            snapshot["quotas"] = self.quotas.snapshot()
        with self.lock:
            snapshot["display"] = self.display is not None and not self.display.closed.is_set()
            return (401, {}) if self.inactive else (200, snapshot)

    def video(self, token):
        with self.lock:
            if self.inactive or time.monotonic() >= self.session_expires or not self._matches(token, self.token):
                return 401, None
            return (200, self.display) if self.display else (409, None)

    def set_display(self, display):
        with self.lock:
            if self.inactive:
                return False
            self.display = display
            return True

    def clear_display(self):
        with self.lock:
            display, self.display = self.display, None
            if display:
                display.closed.set()
            return display

    def rebind(self, serial):
        """Restore the old port after the app has verified the phone's saved identity."""
        with self.lock:
            if self.inactive:
                return
        remote = f"tcp:{self.remote_port}"
        routes = self.adb.run("reverse", "--list", serial=serial, timeout=3)
        if not any(line.split()[-2:] == [remote, self.local] for line in routes.splitlines()):
            self.adb.run("reverse", "--no-rebind", remote, self.local, serial=serial, timeout=3)
        self.serial = serial

    def deactivate(self):
        with self.lock:
            self.inactive = True
            self.ticket = self.token = None
            if self.display:
                self.display.closed.set()

    def close(self):
        self.deactivate()
        self.metrics.close()
        display = self.clear_display()
        if display:
            display.close()
        if self.quotas:
            self.quotas.close()
        self.http.shutdown()
        self.http.server_close()
        remote = f"tcp:{self.remote_port}"
        with suppress(OSError, RuntimeError, subprocess.TimeoutExpired):
            routes = self.adb.run("reverse", "--list", serial=self.serial, timeout=3)
            if any(line.split()[-2:] == [remote, self.local] for line in routes.splitlines()):
                self.adb.run("reverse", "--remove", remote, serial=self.serial, timeout=3)
