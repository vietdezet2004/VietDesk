"""Create and stream a dedicated Windows virtual monitor through the host companion."""

from contextlib import suppress
import ctypes as c
from ctypes import wintypes as w
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import winreg

from .win_input import list_monitors


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class _DisplayDevice(c.Structure):
    _fields_ = [("size", w.DWORD), ("name", w.WCHAR * 32), ("description", w.WCHAR * 128),
                ("flags", w.DWORD), ("identifier", w.WCHAR * 128), ("key", w.WCHAR * 128)]


def _monitor_id(device):
    api = c.windll.user32.EnumDisplayDevicesW
    api.argtypes = (w.LPCWSTR, w.DWORD, c.POINTER(_DisplayDevice), w.DWORD)
    info = _DisplayDevice(size=c.sizeof(_DisplayDevice))
    if not api(device, 0, c.byref(info), 1):
        return None
    parts = info.identifier.split("#")
    if len(parts) != 4 or not parts[0].casefold().endswith("display"):
        return None
    key = "SYSTEM\\CurrentControlSet\\Enum\\DISPLAY\\" + parts[1] + "\\" + parts[2] + "\\Device Parameters"
    with suppress(OSError):
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as handle:
            edid, _ = winreg.QueryValueEx(handle, "EDID")
        if isinstance(edid, bytes) and len(edid) >= 128:
            return int.from_bytes(edid[12:16], "little")
    return None


def _bounds(monitor):
    return monitor.left, monitor.top, monitor.right, monitor.bottom


def _dedicated(monitor, monitors, number):
    if monitor.primary or _monitor_id(monitor.device) != number:
        return False
    left, top, right, bottom = _bounds(monitor)
    return all(other.device == monitor.device or right <= other.left or other.right <= left
               or bottom <= other.top or other.bottom <= top for other in monitors)


def _send(command):
    pipe = r"\\.\pipe\virtualdisplaydriver"
    api = c.windll.kernel32.WaitNamedPipeW
    api.argtypes = (w.LPCWSTR, w.DWORD)
    if not api(pipe, 2000):
        raise c.WinError()
    with open(pipe, "wb", buffering=0) as connection:
        connection.write(json.dumps(command, separators=(",", ":")).encode("ascii"))


class DisplayShare:
    def __init__(self):
        self.closed = threading.Event()
        self.lock = threading.Lock()
        self.process = None
        self.ffmpeg = shutil.which("ffmpeg.exe")
        if not self.ffmpeg:
            raise RuntimeError("Display 3 cần FFmpeg trong PATH.")
        self.monitor = None
        self.number = None
        self.guard = None
        self.last_seen = time.monotonic() + 15

    def start(self):
        previous = {monitor.device for monitor in list_monitors()}
        try:
            self.number = 10000 + secrets.randbelow(2**30)
            _send({"Add": [{"id": self.number, "modes": [{"width": 1280, "height": 720, "refresh_rate": 60}]}]})
            self.guard = subprocess.Popen([sys.executable, "-m", "vietdesk.display_share", str(os.getpid()),
                                           str(self.number)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
            for _ in range(30):
                current = list_monitors()
                candidates = [monitor for monitor in current if monitor.device not in previous
                              and _dedicated(monitor, current, self.number)]
                if len(candidates) == 1:
                    self.monitor = candidates[0]
                    return
                time.sleep(0.2)
            raise RuntimeError("Windows chưa mở rộng vào màn hình ảo VietDesk.")
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            self.close()
            raise RuntimeError("Chưa tạo được Display 3. Kiểm tra driver màn hình ảo và chọn chế độ Extend.") from None
        except RuntimeError:
            self.close()
            raise

    def expired(self):
        with self.lock:
            return time.monotonic() - self.last_seen > 15

    def attach(self):
        with self.lock:
            if self.closed.is_set() or self.process:
                return None
            current = list_monitors()
            monitor = next((item for item in current if item.device == self.monitor.device), None)
            if not monitor or not _dedicated(monitor, current, self.number):
                return None
            self.monitor = monitor
            self.last_seen = time.monotonic()
            size = f"{monitor.right - monitor.left}x{monitor.bottom - monitor.top}"
            args = [self.ffmpeg, "-nostdin", "-loglevel", "error", "-f", "gdigrab", "-framerate", "30",
                    "-offset_x", str(monitor.left), "-offset_y", str(monitor.top), "-video_size", size,
                    "-i", "desktop", "-an", "-vf", "scale=-2:720", "-pix_fmt", "yuv420p",
                    "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-g", "30",
                    "-x264-params", "aud=1:repeat-headers=1", "-b:v", "3M", "-maxrate", "4M", "-bufsize", "2M",
                    "-muxdelay", "0", "-muxpreload", "0", "-flush_packets", "1", "-f", "mpegts", "pipe:1"]
            self.process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
            return self.process

    def forward(self, process, write):
        try:
            while not self.closed.is_set():
                packet = process.stdout.read1(188 * 32)
                current = list_monitors()
                monitor = next((item for item in current if item.device == self.monitor.device), None)
                if not packet or not monitor or _bounds(monitor) != _bounds(self.monitor) or not _dedicated(monitor, current, self.number):
                    break
                if self.closed.is_set():
                    break
                write(packet)
                with self.lock:
                    self.last_seen = time.monotonic()
        finally:
            self.detach(process)

    def detach(self, process):
        with self.lock:
            if self.process is not process:
                return
            process.terminate()
            with suppress(subprocess.TimeoutExpired):
                process.wait(timeout=2)
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdout.close()
            self.process = None

    def close(self):
        self.closed.set()
        with self.lock:
            process = self.process
            number, self.number = self.number, None
            if process:
                process.terminate()
        if number is not None:
            with suppress(OSError):
                _send({"Remove": [number]})
                if self.guard:
                    self.guard.terminate()
                    self.guard.wait(timeout=2)


if __name__ == "__main__" and len(sys.argv) == 3:
    import psutil

    pid, number = map(int, sys.argv[1:])
    if 10000 <= number < 2**30 + 10000:
        with suppress(psutil.NoSuchProcess):
            psutil.Process(pid).wait()
        with suppress(OSError):
            _send({"Remove": [number]})
