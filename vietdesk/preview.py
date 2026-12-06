"""Launch the pinned scrcpy client's interactive video window."""

import subprocess

from .actions import checked_package


def command(scrcpy, serial, *, screen_off=False, autosync=False, package=None, audio=False, audio_dup=False):
    args = [str(scrcpy), "--serial=" + serial, "--mouse=sdk", "--keyboard=sdk",
            "--window-title=VietDesk · Android"]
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


def launch(adb, runtime, serial, **options):
    executable, server, scrcpy = runtime
    env = adb.env | {
        "ADB": str(executable),
        "ADB_SERVER_SOCKET": f"tcp:127.0.0.1:{adb.port}",
        "SCRCPY_SERVER_PATH": str(server),
    }
    return subprocess.Popen(command(scrcpy, serial, **options), env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
