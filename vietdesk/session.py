"""Control-only scrcpy connection over an ADB localhost forward."""

from collections import deque
from contextlib import suppress
import secrets
import socket
import subprocess
import threading
import time

from . import protocol as wire
from .adb import online_from


VERSION = "5.0.1"
SEND_TIMEOUT = 2.5
WATCHDOG_INTERVAL = 3.5
WATCHDOG_RETRY_DELAY = 0.5
ECHO_WINDOW = 3.5


class _SocketReader:
    """Buffered socket reader that tolerates read timeouts while checking process health."""

    def __init__(self, sock, closed, process=None):
        self.sock = sock
        self.closed = closed
        self.process = process
        self.buffer = bytearray()

    def read(self, length):
        while len(self.buffer) < length:
            if self.closed.is_set():
                raise EOFError("Phiên điều khiển đã đóng.")
            if self.process is not None and self.process.poll() is not None:
                raise EOFError("Tiến trình scrcpy trên Android đã kết thúc.")
            try:
                chunk = self.sock.recv(max(4096, length - len(self.buffer)))
            except TimeoutError:
                continue
            if not chunk:
                raise EOFError("Kênh điều khiển Android đã ngắt.")
            self.buffer.extend(chunk)
        result = bytes(self.buffer[:length])
        del self.buffer[:length]
        return result

    def close(self):
        self.buffer.clear()


def _enable_keepalive(sock):
    with suppress(OSError, AttributeError, ValueError):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(sock, "ioctl") and hasattr(socket, "SIO_KEEPALIVE_VALS"):
            sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 3000, 1000))
        else:
            if hasattr(socket, "TCP_KEEPIDLE"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 3)
            if hasattr(socket, "TCP_KEEPINTVL"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 1)
            if hasattr(socket, "TCP_KEEPCNT"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)


def _norm_clip(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


class Session:
    def __init__(self, adb, serial, server, notify, clipboard_autosync=False):
        self.adb, self.serial, self.server, self.notify = adb, serial, server, notify
        self.clipboard_autosync = bool(clipboard_autosync)
        self.clipboard_paused = False
        self.port = None
        self.process = None
        self.socket = None
        self.stream = None
        self.closed = threading.Event()
        self.events = deque()
        self.condition = threading.Condition()
        self.clip_lock = threading.Lock()
        self.clip_request = None
        self.clipboard_revision = 0
        self.sequence = 0
        self._sent_echoes = deque(maxlen=8)
        self._quiet_sequences = set()
        self.keys = set()
        self.buttons = 0

    def start(self):
        # Android parses this as a signed Java int.
        ident = f"{secrets.randbits(31):08x}"
        path = "/data/local/tmp/vietdesk-" + ident + ".jar"
        self.remote_path = path
        autosync_arg = "clipboard_autosync=" + ("true" if self.clipboard_autosync else "false")
        try:
            self.adb.run("push", str(self.server), path, serial=self.serial, timeout=20)
            self.port = int(self.adb.run("forward", "tcp:0", "localabstract:scrcpy_" + ident, serial=self.serial))
            self.process = subprocess.Popen(
                self.adb.command("shell", "CLASSPATH=" + path, "app_process", "/", "com.genymobile.scrcpy.Server",
                                 VERSION, "scid=" + ident, "tunnel_forward=true", "video=false", "audio=false",
                                 "control=true", "send_dummy_byte=true", "send_device_meta=false", autosync_arg,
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
                raise RuntimeError(
                    "Không mở được kênh điều khiển scrcpy. Trên Redmi/HyperOS, hãy kiểm tra đã mở khóa màn hình "
                    "và bật cả 'Gỡ lỗi không dây' lẫn 'Gỡ lỗi USB (Cài đặt bảo mật)' trong Tùy chọn nhà phát triển."
                )
            self.socket.settimeout(SEND_TIMEOUT)
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            _enable_keepalive(self.socket)
            self.socket.sendall(wire.create(wire.KEYBOARD, wire.KEYBOARD_DESCRIPTOR)
                                + wire.create(wire.MOUSE, wire.MOUSE_DESCRIPTOR)
                                + wire.create(wire.NAVIGATION, wire.NAVIGATION_DESCRIPTOR))
            self.stream = _SocketReader(self.socket, self.closed, self.process)
            threading.Thread(target=self._send, daemon=True, name="vietdesk-input").start()
            threading.Thread(target=self._listen, daemon=True, name="vietdesk-device").start()
            threading.Thread(target=self._watchdog, daemon=True, name="vietdesk-watchdog").start()
        except Exception:
            self.close()
            raise

    def set_clipboard_paused(self, paused):
        with self.clip_lock:
            self.clipboard_paused = bool(paused)
            if self.clipboard_paused:
                self.clipboard_revision += 1
                if self.clip_request == "queued":
                    self.clip_request = None
                elif self.clip_request == "read":
                    self.clip_request = "expired"
                self._sent_echoes.clear()
                with self.condition:
                    self.events = deque(event for event in self.events if event[0] not in
                                        ("clipboard_read", "clipboard_write"))

    def post(self, operation, *args):
        with self.condition:
            if self.closed.is_set():
                return
            if operation == "move" and self.events and self.events[-1][0] == "move":
                _, dx, dy = self.events[-1]
                self.events[-1] = ("move", max(-2048, min(2048, dx + args[0])),
                                   max(-2048, min(2048, dy + args[1])))
                return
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
            if -127 <= dx <= 127 and -127 <= dy <= 127:
                return wire.mouse(self.buttons, dx, dy) if dx or dy else b""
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
        if name in ("raw", "clipboard_read", "clipboard_write"):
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
                payload = self._encode(event)
                if event[0] in ("clipboard_read", "clipboard_write"):
                    with self.clip_lock:
                        if self.clipboard_paused or event[2] != self.clipboard_revision:
                            continue
                        if event[0] == "clipboard_read":
                            if self.clip_request != "queued":
                                continue
                            self.clip_request = "read"
                        self.socket.sendall(payload)
                elif payload:
                    self.socket.sendall(payload)
        except (OSError, ValueError):
            self._handle_loss()

    def _consume_echo(self, text, now):
        norm = _norm_clip(text)
        fresh = deque(maxlen=8)
        matched = False
        for item_norm, deadline in self._sent_echoes:
            if deadline < now:
                continue
            if not matched and item_norm == norm:
                matched = True
                continue
            fresh.append((item_norm, deadline))
        self._sent_echoes = fresh
        return matched

    def _listen(self):
        try:
            while not self.closed.is_set():
                kind, payload = wire.device_message(self.stream)
                if kind == 0:
                    deliver_mode = None
                    now = time.monotonic()
                    with self.clip_lock:
                        request = self.clip_request
                        if request == "expired":
                            self.clip_request = None
                        elif request == "read":
                            self.clip_request = None
                            if not self.clipboard_paused:
                                deliver_mode = "clipboard"
                        elif self.clipboard_autosync and not self.clipboard_paused and payload:
                            if not self._consume_echo(payload, now):
                                deliver_mode = "clipboard_auto"
                    if deliver_mode and self.notify:
                        self.notify(deliver_mode, payload)
                elif kind == 1:
                    quiet = False
                    with self.clip_lock:
                        if payload in self._quiet_sequences:
                            self._quiet_sequences.discard(payload)
                            quiet = True
                        is_latest = payload == self.sequence
                    if quiet:
                        if self.notify:
                            self.notify("clipboard_ack", payload)
                    elif is_latest and self.notify:
                        self.notify("status", "Đã gửi yêu cầu cập nhật clipboard sang Android.")
        except (OSError, EOFError, ValueError):
            self._handle_loss()
        finally:
            if self.stream:
                self.stream.close()

    def _watchdog(self):
        retrying = False
        while not self.closed.wait(WATCHDOG_RETRY_DELAY if retrying else WATCHDOG_INTERVAL):
            if self.process.poll() is not None:
                self._handle_loss("Tiến trình scrcpy đã kết thúc.")
                return
            try:
                alive = self.serial in online_from(
                    self.adb.run("devices", timeout=SEND_TIMEOUT)
                )
                if alive and not self.closed.is_set():
                    # ADB can still list the transport while its network peer is unreachable.
                    self.adb.run("shell", "true", serial=self.serial, timeout=SEND_TIMEOUT)
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                alive = False
            if self.closed.is_set():
                return
            if not alive and retrying:
                self._handle_loss("ADB không phản hồi sau khi kiểm tra lại.")
                return
            retrying = not alive

    def _handle_loss(self, reason="Mất kết nối Android."):
        if self._mark_closed():
            try:
                if self.notify:
                    self.notify("lost", f"{reason} Đã trả điều khiển về laptop.")
            finally:
                self._cleanup()

    def _record_outbound_clip_locked(self, text, quiet=False):
        self.sequence += 1
        self._sent_echoes.append((_norm_clip(text), time.monotonic() + ECHO_WINDOW))
        if quiet:
            self._quiet_sequences.add(self.sequence)
            if len(self._quiet_sequences) > 32:
                self._quiet_sequences.clear()
        return self.sequence

    def clipboard_get(self):
        with self.clip_lock:
            if self.clipboard_paused:
                raise RuntimeError("Clipboard chung đang tạm dừng.")
            if self.clip_request is not None:
                raise RuntimeError("Đang chờ clipboard của điện thoại.")
            self.clip_request = "queued"
            self.post("clipboard_read", bytes((8, 0)), self.clipboard_revision)

    def expire_clipboard_request(self):
        with self.clip_lock:
            if self.clip_request == "queued":
                self.clip_request = None
                with self.condition:
                    self.events = deque(event for event in self.events if event[0] != "clipboard_read")
                return True
            if self.clip_request == "read":
                # The protocol does not tag reads. Do not let a late result satisfy a new request.
                self.clip_request = "expired"
                return True
        return False

    def clipboard_set(self, text, quiet=False):
        with self.clip_lock:
            if self.clipboard_paused:
                return
            seq = self._record_outbound_clip_locked(text, quiet=quiet)
            self.post("clipboard_write", wire.clipboard_set(text, seq), self.clipboard_revision)

    def paste_text(self, text, enter_after_paste=False):
        with self.clip_lock:
            if self.clipboard_paused:
                raise RuntimeError("Clipboard chung đang tạm dừng.")
            seq = self._record_outbound_clip_locked(text)
            frames = wire.clipboard_set(text, seq)
            frames += wire.keyboard({224, 25}) + wire.keyboard(set())
            if enter_after_paste:
                frames += wire.keyboard({40}) + wire.keyboard(set())
            self.post("clipboard_write", frames, self.clipboard_revision)

    def _mark_closed(self):
        with self.condition:
            if self.closed.is_set():
                return False
            self.closed.set()
            self.events.clear()
            self.condition.notify_all()
            return True

    def close(self):
        if self._mark_closed():
            self._cleanup()

    def _cleanup(self):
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
