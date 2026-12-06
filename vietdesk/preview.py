"""Launch the pinned scrcpy client's interactive video window."""

from contextlib import suppress
import subprocess
import threading

from .actions import checked_package


def command(scrcpy, serial, *, screen_off=False, autosync=False, package=None, audio=False, audio_dup=False):
    args = [str(scrcpy), "--serial=" + serial, "--mouse=sdk", "--keyboard=sdk",
            "--no-mouse-hover", "--mouse-bind=bhsn:++++", "--max-size=1920",
            "--window-title=VietDesk · Điều khiển Android"]
    if audio:
        args.append("--audio-codec=opus")
        if audio_dup:
            args.extend(("--audio-source=playback", "--audio-dup"))
        else:
            args.append("--audio-source=output")
    else:
        args.append("--no-audio")
    if not autosync:
        args.append("--no-clipboard-autosync")
    if screen_off:
        args.extend(("--turn-screen-off", "--stay-awake"))
    if package:
        args.extend(("--new-display=1080x2400/420", "--start-app=" + checked_package(package)))
    return args


def _watch_input_permission(stderr, input_denied):
    # Discard the subprocess output. Only the permission signal reaches the app.
    reported = False
    with stderr, suppress(OSError):
        for line in iter(lambda: stderr.readline(4096), b""):
            if not reported and b"INJECT_EVENTS" in line:
                input_denied.set()
                reported = True


def launch(adb, runtime, serial, *, input_denied=None, **options):
    executable, server, scrcpy = runtime
    env = adb.env | {
        "ADB": str(executable),
        "ADB_SERVER_SOCKET": f"tcp:127.0.0.1:{adb.port}",
        "SCRCPY_SERVER_PATH": str(server),
    }
    process = subprocess.Popen(
        command(scrcpy, serial, **options), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE if input_denied is not None else subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if input_denied is not None:
        threading.Thread(target=_watch_input_permission, args=(process.stderr, input_denied),
                         name="vietdesk-preview-permission", daemon=True).start()
    return process
