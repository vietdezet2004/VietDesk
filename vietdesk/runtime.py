"""Prepare the official, pinned scrcpy distribution without starting ADB."""

import argparse
from hashlib import sha256
from pathlib import Path
import platform
import shutil
import sys
import tarfile
import tempfile
from urllib.request import urlopen
import zipfile

from .session import VERSION

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "https://github.com/Genymobile/scrcpy/releases/download/v" + VERSION
PACKAGES = {
    "win32": ("scrcpy-win64-v" + VERSION + ".zip",
              "b12a2c4ee8be317422451fc7dcf8ee20a71b5ea7ef9ad73ddd825a25316227a5"),
    "linux": ("scrcpy-linux-x86_64-v" + VERSION + ".tar.gz",
              "9f969d30cc574816077edecda65719c1c70b0aee1df1ba5fa00779ac07b8fd6e"),
}


def package():
    if platform.machine().lower() not in ("amd64", "x86_64") or sys.platform not in PACKAGES:
        raise RuntimeError("Bản chạy này hỗ trợ Windows và Ubuntu x64.")
    return PACKAGES[sys.platform]


def runtime():
    filename, _ = package()
    folder = ROOT / "vendor" / filename.split(".zip")[0].split(".tar.gz")[0]
    suffix = ".exe" if sys.platform == "win32" else ""
    result = folder / ("adb" + suffix), folder / "scrcpy-server", folder / ("scrcpy" + suffix)
    if not all(path.is_file() for path in result):
        raise RuntimeError("Chưa có bộ chạy. Chạy python -m vietdesk.runtime trong thư mục VietDesk.")
    return result


def install(archive):
    filename, checksum = package()
    base = ROOT / "vendor"
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as staging:
        work = Path(staging)
        if archive is None:
            archive = work / filename
            with urlopen(f"{RELEASE}/{filename}", timeout=30) as response, archive.open("wb") as out:
                shutil.copyfileobj(response, out)
        with archive.open("rb") as incoming:
            digest = sha256()
            for block in iter(lambda: incoming.read(128 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != checksum:
            raise RuntimeError("SHA-256 của gói scrcpy không khớp bản đã xác minh.")
        stem = filename.removesuffix(".zip").removesuffix(".tar.gz")
        unpack = work / stem
        unpack.mkdir()
        if filename.endswith(".zip"):
            with zipfile.ZipFile(archive) as package_file:
                for member in package_file.infolist():
                    relative = Path(member.filename)
                    if member.is_dir() or relative.parts[:1] != (stem,) or len(relative.parts) != 2:
                        continue
                    with package_file.open(member) as incoming, (unpack / relative.name).open("wb") as out:
                        shutil.copyfileobj(incoming, out)
        else:
            with tarfile.open(archive) as package_file:
                for member in package_file:
                    relative = Path(member.name)
                    if not member.isfile() or relative.parts[:1] != (stem,) or len(relative.parts) != 2:
                        continue
                    target = unpack / relative.name
                    with package_file.extractfile(member) as incoming, target.open("wb") as out:
                        shutil.copyfileobj(incoming, out)
                    target.chmod(member.mode & 0o777)
        destination = base / stem
        if destination.exists():
            runtime()  # Reuse a complete existing install.
        else:
            unpack.rename(destination)
    return runtime()


if __name__ == "__main__":
    if sys.stdout.encoding:
        sys.stdout.reconfigure(errors="backslashreplace")
    if sys.stderr.encoding:
        sys.stderr.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Chuẩn bị bộ chạy VietDesk, không khởi động ADB.")
    parser.add_argument("--archive", type=Path, help="Gói scrcpy chính thức đã tải, nếu có.")
    try:
        installed = install(parser.parse_args().archive)
    except (OSError, RuntimeError) as error:
        parser.exit(1, str(error) + "\n")
    print("Đã chuẩn bị bộ chạy scrcpy", VERSION, "tại", installed[0].parent)
