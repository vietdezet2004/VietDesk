"""Zero-APK media bridges built on pinned scrcpy 5.0.1: Audio, Screen Recording & Camera/Mic."""

from contextlib import suppress
from datetime import datetime
from pathlib import Path
import re
import signal
import subprocess
import sys


CAMERA_SIZE_RE = re.compile(r"\d{3,4}x\d{3,4}")
V4L2_DEVICE_RE = re.compile(r"/dev/video\d{1,2}")


def _scrcpy_env(adb, runtime):
    executable, server, scrcpy = runtime
    env = adb.env | {
        "ADB": str(executable),
        "ADB_SERVER_SOCKET": f"tcp:127.0.0.1:{adb.port}",
        "SCRCPY_SERVER_PATH": str(server),
    }
    return scrcpy, env


def _spawn(args, env, *, new_group=False):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if new_group and sys.platform == "win32":
        flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    kwargs = {}
    if new_group and sys.platform != "win32":
        kwargs["start_new_session"] = True
    return subprocess.Popen(
        args,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        **kwargs,
    )


def stop_scrcpy_gracefully(process, timeout=3.0):
    """Signal scrcpy to flush and finalize media containers before exiting."""
    if process is None or process.poll() is not None:
        return
    sig = getattr(signal, "CTRL_BREAK_EVENT", signal.SIGINT) if sys.platform == "win32" else signal.SIGINT
    with suppress(OSError, ValueError):
        process.send_signal(sig)
        process.wait(timeout=timeout)
        return
    with suppress(OSError, subprocess.TimeoutExpired):
        process.terminate()
        process.wait(timeout=1.0)
        return
    with suppress(OSError):
        process.kill()


def audio_only_command(scrcpy, serial, *, audio_dup=False):
    args = [
        str(scrcpy),
        "--serial=" + serial,
        "--no-video",
        "--no-window",
        "--no-control",
        "--audio-codec=opus",
    ]
    if audio_dup:
        args.extend(("--audio-source=playback", "--audio-dup"))
    else:
        args.append("--audio-source=output")
    return args


def record_command(scrcpy, serial, output_path, *, with_audio=False):
    out_str = str(output_path)
    lower = out_str.lower()
    if lower.endswith(".mkv"):
        fmt = "mkv"
    elif lower.endswith(".mp4"):
        fmt = "mp4"
    else:
        raise ValueError("Chỉ hỗ trợ quay màn hình ra định dạng .mkv hoặc .mp4.")
    args = [
        str(scrcpy),
        "--serial=" + serial,
        "--no-window",
        "--no-control",
        "--record=" + out_str,
        "--record-format=" + fmt,
    ]
    if with_audio:
        args.extend(("--audio-codec=opus", "--audio-source=playback", "--audio-dup"))
    else:
        args.append("--no-audio")
    return args


def camera_command(
    scrcpy,
    serial,
    *,
    facing="back",
    size="1920x1080",
    fps=30,
    torch=False,
    with_mic=False,
    borderless=False,
    v4l2_sink=None,
):
    if facing not in ("back", "front"):
        raise ValueError("Hướng camera phải là 'back' hoặc 'front'.")
    if not isinstance(size, str) or not CAMERA_SIZE_RE.fullmatch(size):
        raise ValueError("Độ phân giải camera không hợp lệ.")
    fps_val = int(fps)
    if not 5 <= fps_val <= 120:
        raise ValueError("Tốc độ khung hình camera phải nằm trong khoảng 5–120 fps.")
    if v4l2_sink is not None and (not isinstance(v4l2_sink, str) or not V4L2_DEVICE_RE.fullmatch(v4l2_sink)):
        raise ValueError("Thiết bị V4L2 đích không hợp lệ.")
    args = [
        str(scrcpy),
        "--serial=" + serial,
        "--video-source=camera",
        "--camera-facing=" + facing,
        "--camera-size=" + size,
        f"--camera-fps={fps_val}",
        "--no-control",
        "--window-title=VietDesk · Camera Android",
    ]
    if torch and facing == "back":
        args.append("--camera-torch")
    if with_mic:
        args.extend(("--audio-source=mic-camcorder", "--audio-codec=opus"))
    else:
        args.append("--no-audio")
    if borderless:
        args.append("--window-borderless")
    if v4l2_sink:
        args.extend(("--v4l2-sink=" + v4l2_sink, "--no-window"))
    return args


def ensure_camera_supported(adb, serial):
    raw = adb.run("shell", "getprop ro.build.version.sdk", serial=serial, timeout=5).strip()
    try:
        sdk = int(raw.splitlines()[0].strip())
    except (IndexError, ValueError) as error:
        raise RuntimeError("Không xác định được phiên bản Android của thiết bị.") from error
    if sdk < 31:
        raise RuntimeError("Tính năng Camera không dây yêu cầu Android 12 (SDK 31) trở lên.")
    return sdk


class MediaBridge:
    """Manage background scrcpy audio, screen-recording, and camera processes."""

    def __init__(self):
        self.audio_proc = None
        self.record_proc = None
        self.record_path = None
        self.camera_proc = None

    def is_audio_running(self):
        return self.audio_proc is not None and self.audio_proc.poll() is None

    def is_recording(self):
        return self.record_proc is not None and self.record_proc.poll() is None

    def is_camera_running(self):
        return self.camera_proc is not None and self.camera_proc.poll() is None

    def start_audio(self, adb, runtime, serial, *, audio_dup=False):
        self.stop_audio()
        scrcpy, env = _scrcpy_env(adb, runtime)
        self.audio_proc = _spawn(audio_only_command(scrcpy, serial, audio_dup=audio_dup), env, new_group=True)
        return self.audio_proc

    def stop_audio(self):
        proc, self.audio_proc = self.audio_proc, None
        stop_scrcpy_gracefully(proc, timeout=1.5)

    def start_recording(self, adb, runtime, serial, dest_dir=None, *, with_audio=False):
        if self.is_recording():
            return self.record_path
        folder = Path(dest_dir) if dest_dir else (Path.home() / "Videos" / "VietDesk")
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = folder / f"VietDesk-{stamp}.mkv"
        scrcpy, env = _scrcpy_env(adb, runtime)
        self.record_proc = _spawn(record_command(scrcpy, serial, target, with_audio=with_audio), env, new_group=True)
        self.record_path = target
        return target

    def stop_recording(self):
        proc, path = self.record_proc, self.record_path
        self.record_proc = self.record_path = None
        if proc is None:
            return None
        stop_scrcpy_gracefully(proc, timeout=3.5)
        return path

    def start_camera(self, adb, runtime, serial, **options):
        ensure_camera_supported(adb, serial)
        self.stop_camera()
        scrcpy, env = _scrcpy_env(adb, runtime)
        self.camera_proc = _spawn(camera_command(scrcpy, serial, **options), env, new_group=True)
        return self.camera_proc

    def stop_camera(self):
        proc, self.camera_proc = self.camera_proc, None
        stop_scrcpy_gracefully(proc, timeout=1.5)

    def close_all(self):
        self.stop_audio()
        self.stop_recording()
        self.stop_camera()
