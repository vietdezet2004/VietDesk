"""Control-only scrcpy connection over an ADB localhost forward."""

from collections import deque
from contextlib import suppress
import secrets
import socket
import subprocess
import threading
import time

from . import protocol as wire


VERSION = "5.0.1"


class Session:
    def __init__(self, adb, serial, server, notify):
        self.adb, self.serial, self.server, self.notify = adb, serial, server, notify
        self.port = None
        self.process = None
        self.socket = None
        self.stream = None
        self.closed = threading.Event()
        self.events = deque()
        self.condition = threading.Condition()
        self.clip_lock = threading.Lock()
        self.clip_request = None
        self.sequence = 0
        self.keys = set()
        self.buttons = 0

    def start(self):
        # Android parses this as a signed Java int.
        ident = f"{secrets.randbits(31):08x}"
        path = "/data/local/tmp/vietdesk-" + ident + ".jar"
        self.remote_path = path
        try:
            self.adb.run("push", str(self.server), path, serial=self.serial, timeout=20)
            self.port = int(self.adb.run("forward", "tcp:0", "localabstract:scrcpy_" + ident, serial=self.serial))
            self.process = subprocess.Popen(
                self.adb.command("shell", "CLASSPATH=" + path, "app_process", "/", "com.genymobile.scrcpy.Server",
                                 VERSION, "scid=" + ident, "tunnel_forward=true", "video=false", "audio=false",
                                 "control=true", "send_dummy_byte=true", "send_device_meta=false", "clipboard_autosync=false",
                                 "power_on=false", "cleanup=true", "log_level=error", serial=self.serial),
                env=self.adb.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            deadline = time.monotonic() + 7
            while time.monotonic() < deadline and self.process.poll() is None:
                try:
                    self.socket = socket.create_connection(("127.0.0.1", self.port), timeout=0.8)
                    if self.socket.recv(1) == b"\0":
                        break
                except OSError:
                    pass
                if self.socket:
                    self.socket.close()
                    self.socket = None
                time.sleep(0.08)
            if not self.socket:
                raise RuntimeError("Không mở được kênh scrcpy. Kiểm tra Android và phiên bản máy chủ.")
            self.socket.settimeout(None)
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.socket.sendall(wire.create(wire.KEYBOARD, wire.KEYBOARD_DESCRIPTOR)
                                + wire.create(wire.MOUSE, wire.MOUSE_DESCRIPTOR)
                                + wire.create(wire.NAVIGATION, wire.NAVIGATION_DESCRIPTOR))
            self.stream = self.socket.makefile("rb")
            threading.Thread(target=self._send, daemon=True, name="vietdesk-input").start()
            threading.Thread(target=self._listen, daemon=True, name="vietdesk-device").start()
        except Exception:
            self.close()
            raise

    def post(self, operation, *args):
        with self.condition:
            if self.closed.is_set():
                return
            if operation == "move" and self.events and self.events[-1][0] == "move":
                _, dx, dy = self.events.pop()
                self.events.append(("move", max(-2048, min(2048, dx + args[0])),
                                    max(-2048, min(2048, dy + args[1]))))
            elif len(self.events) < 128:
                self.events.append((operation, *args))
            elif operation == "move":
                return
            else:
                self.events.clear()
                self.events.append(("abort",))
            self.condition.notify()

    def _encode(self, event):
        name, *args = event
        if name == "move":
            dx, dy = args
            frames = bytearray()
            while dx or dy:
                a, b = max(-127, min(127, dx)), max(-127, min(127, dy))
                frames.extend(wire.mouse(self.buttons, a, b))
                dx -= a
                dy -= b
            return frames
        if name == "button":
            mask, down = args
            self.buttons = self.buttons | mask if down else self.buttons & ~mask
            return wire.mouse(self.buttons)
        if name == "wheel":
            return wire.mouse(self.buttons, wheel=max(-127, min(127, args[0])))
        if name == "navigation":
            return wire.navigate(args[0])
        if name == "key":
            usage, down = args
            if down == (usage in self.keys):
                return b""
            self.keys.add(usage) if down else self.keys.discard(usage)
            return wire.keyboard(self.keys)
        if name == "release":
            self.keys.clear()
            self.buttons = 0
            return wire.keyboard(self.keys) + wire.mouse(0)
        if name == "raw":
            return args[0]
        raise ConnectionError("Mạng bị nghẽn. Đã dừng phiên để trả chuột về máy tính.")

    def _send(self):
        try:
            while not self.closed.is_set():
                with self.condition:
                    self.condition.wait_for(lambda: self.closed.is_set() or self.events)
                    if self.closed.is_set():
                        return
                    event = self.events.popleft()
                self.socket.sendall(self._encode(event))
        except (OSError, ValueError):
            self._handle_loss()

    def _listen(self):
        try:
            while not self.closed.is_set():
                kind, payload = wire.device_message(self.stream)
                if kind == 0:
                    with self.clip_lock:
                        request = self.clip_request
                        self.clip_request = None
                    if request == "read":
                        self.notify("clipboard", payload)
                elif kind == 1 and payload == self.sequence:
                    self.notify("status", "Đã gửi yêu cầu cập nhật clipboard sang Android.")
        except (OSError, EOFError, ValueError):
            self._handle_loss()
        finally:
            self.stream.close()

    def _handle_loss(self):
        if not self.closed.is_set():
            self.notify("lost", "Mất kết nối Android. Đã trả điều khiển về laptop.")
            self.close()

    def clipboard_get(self):
        with self.clip_lock:
            if self.clip_request is not None:
                raise RuntimeError("Đang chờ clipboard của điện thoại.")
            self.clip_request = "read"
        self.post("raw", bytes((8, 0)))

    def expire_clipboard_request(self):
        with self.clip_lock:
            if self.clip_request == "read":
                # The protocol does not tag reads. Do not let a late result satisfy a new request.
                self.clip_request = "expired"
                return True
        return False

    def clipboard_set(self, text):
        self.sequence += 1
        self.post("raw", wire.clipboard_set(text, self.sequence))

    def paste_text(self, text):
        self.sequence += 1
        frames = wire.clipboard_set(text, self.sequence)
        frames += wire.keyboard({224, 25}) + wire.keyboard(set())
        self.post("raw", frames)

    def close(self):
        with self.condition:
            if self.closed.is_set():
                return
            self.closed.set()
            self.events.clear()
            self.condition.notify_all()
        if self.socket:
            with suppress(OSError):
                self.socket.shutdown(socket.SHUT_RDWR)
            self.socket.close()
        if self.process:
            with suppress(OSError, subprocess.TimeoutExpired):
                self.process.terminate()
                self.process.wait(timeout=2)
        if self.port:
            with suppress(RuntimeError, OSError, subprocess.TimeoutExpired):
                self.adb.run("forward", "--remove", f"tcp:{self.port}", serial=self.serial, timeout=3)
        if hasattr(self, "remote_path"):
            with suppress(RuntimeError, OSError, subprocess.TimeoutExpired):
                self.adb.run("shell", "rm", "-f", self.remote_path, serial=self.serial, timeout=3)
