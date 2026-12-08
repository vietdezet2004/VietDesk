"""Explicit, device-scoped Android actions using the existing ADB session."""

from dataclasses import dataclass
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.parse import quote, urlsplit


PACKAGE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"
DOWNLOADS = "/sdcard/Download/VietDesk/"
PICTURES = "/sdcard/Pictures/VietDesk/"
PHOTO_DIRS = ("/sdcard/DCIM/Camera", "/sdcard/Pictures/Screenshots", "/sdcard/Pictures")
DOWNLOAD_DIRS = ("/sdcard/Download",)
PHOTO_EXTS = (".jpg", ".jpeg", ".png", ".webp")
TEMP_EXTS = (".part", ".tmp", ".crdownload", ".pending")
PULL_MAX_BYTES = 200 * 1024 * 1024
PHOTO_MAX_BYTES = 50 * 1024 * 1024
RECENT_PHOTO_DIRS = (*PHOTO_DIRS, "/sdcard/DCIM/Screenshots", PICTURES.rstrip("/"))
RECENT_DOWNLOAD_DIRS = (*DOWNLOAD_DIRS, DOWNLOADS.rstrip("/"))


@dataclass(frozen=True)
class RecentFile:
    path: str
    modified: int
    size: int
    photo: bool

    @property
    def name(self):
        return PurePosixPath(self.path).name


def valid_image_bytes(raw):
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 12:
        return None
    if raw.startswith(PNG_SIGNATURE):
        return ".png"
    if raw.startswith(JPEG_SIGNATURE):
        return ".jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    return None


def sanitize_local_filename(name):
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", str(name or "")).strip(" .")
    if not cleaned or cleaned in (".", ".."):
        raise ValueError("Tên tệp nhận từ điện thoại không hợp lệ.")
    return cleaned[:180]


def _inside_allowed_roots(path_str, allowed_roots):
    if not path_str or "\x00" in path_str or not path_str.startswith("/"):
        return False
    pure = PurePosixPath(path_str)
    if ".." in pure.parts:
        return False
    parent = str(pure.parent)
    return any(parent == root.rstrip("/") for root in allowed_roots)


def _parse_file_listing(listing_text, allowed_roots, allowed_exts):
    candidates = []
    for raw_line in (listing_text or "").splitlines():
        parts = raw_line.split("\t", 2)
        if len(parts) != 3:
            continue
        mtime_str, size_str, remote_path = parts
        try:
            mtime = int(mtime_str)
            size = int(size_str)
        except ValueError:
            continue
        if size <= 0 or not _inside_allowed_roots(remote_path, allowed_roots):
            continue
        name = PurePosixPath(remote_path).name
        lower = name.lower()
        if not name or name.startswith(".") or any(lower.endswith(ext) for ext in TEMP_EXTS):
            continue
        if allowed_exts and not any(lower.endswith(ext) for ext in allowed_exts):
            continue
        candidates.append((mtime, remote_path, size))
    return sorted(candidates, key=lambda item: (item[0], item[1]), reverse=True)


def parse_latest_entry(listing_text, allowed_roots, *, allowed_exts=None, max_bytes=PULL_MAX_BYTES):
    candidates = _parse_file_listing(listing_text, allowed_roots, allowed_exts)
    if not candidates:
        raise RuntimeError("Không tìm thấy tệp phù hợp trên điện thoại.")
    _mtime, newest_path, newest_size = candidates[0]
    if newest_size > max_bytes:
        limit_mb = max(1, max_bytes // (1024 * 1024))
        raise RuntimeError(f"Tệp mới nhất vượt giới hạn an toàn ({limit_mb} MB).")
    return newest_path, newest_size


def _publish_with_unique_name(source, directory, name):
    stem, suffix = os.path.splitext(name)
    if re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", name.split(".")[0].rstrip()):
        stem = "_" + stem
    index = 1
    while True:
        filename = (stem if index == 1 else f"{stem} ({index})") + suffix
        target = directory / filename
        try:
            if os.name == "nt":
                source.rename(target)
            else:
                os.link(source, target)
        except FileExistsError:
            index += 1
        else:
            return target


def safe_link(text):
    if not 0 < len(text) <= 8192 or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError("Nhập một URL HTTP hoặc HTTPS hợp lệ.")
    parsed = urlsplit(text)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Chỉ mở địa chỉ HTTP hoặc HTTPS hợp lệ trên Android.")
    return text


def checked_package(name):
    if not PACKAGE_NAME.fullmatch(name):
        raise ValueError("Tên gói ứng dụng Android không hợp lệ.")
    return name


class AndroidActions:
    def __init__(self, adb, serial):
        self.adb, self.serial = adb, serial

    def run(self, *args, timeout=8):
        return self.adb.run(*args, serial=self.serial, timeout=timeout)

    def shell(self, *args, timeout=8):
        # ADB shell passes one command string to Android's shell.
        return self.run("shell", shlex.join(args), timeout=timeout)

    def open_link(self, text):
        result = self.shell("am", "start", "-a", "android.intent.action.VIEW", "-d", safe_link(text))
        if "Error:" in result:
            raise RuntimeError("Android không tìm được ứng dụng để mở liên kết.")

    def screenshot(self):
        result = subprocess.run(
            self.adb.command("exec-out", "screencap", "-p", serial=self.serial),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            env=self.adb.env, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode or not result.stdout.startswith(PNG_SIGNATURE):
            raise RuntimeError("Android không trả về ảnh chụp màn hình.")
        return result.stdout

    def push(self, path, *, picture=False):
        source = Path(path).resolve(strict=True)
        if not source.is_file():
            raise ValueError("Chọn một tệp để gửi sang Android.")
        directory = PICTURES if picture else DOWNLOADS
        target = directory + source.name
        self.shell("mkdir", "-p", directory)
        self.run("push", str(source), target, timeout=120)
        self.scan(target)
        return target

    def scan(self, target):
        self.shell("am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                   "-d", "file://" + quote(target))

    def push_batch_entry(self, path, cancelled):
        source = Path(path).resolve(strict=True)
        if not source.is_file():
            raise ValueError("Chọn một tệp để gửi sang Android.")
        if cancelled.is_set():
            return False
        self.shell("mkdir", "-p", DOWNLOADS)
        temporary = self.shell("mktemp", DOWNLOADS + ".vietdesk-XXXXXXXX.part")
        if not re.fullmatch(re.escape(DOWNLOADS) + r"\.vietdesk-[a-zA-Z0-9]+\.part", temporary):
            raise RuntimeError("Android chưa tạo được tệp tạm.")
        try:
            self.run("push", str(source), temporary, timeout=120)
            if cancelled.is_set():
                return False
            for index in range(1, 1001):
                name = source.name if index == 1 else f"{source.stem} ({index}){source.suffix}"
                target = DOWNLOADS + name
                status = self.run("shell", "if [ ! -e " + shlex.quote(target) + " ] && [ ! -L "
                                  + shlex.quote(target) + " ]; then mv -nT " + shlex.quote(temporary)
                                  + " " + shlex.quote(target) + " && [ ! -e " + shlex.quote(temporary)
                                  + " ] && printf saved; fi")
                if status == "saved":
                    try:
                        self.scan(target)
                    except (OSError, RuntimeError, subprocess.SubprocessError):
                        pass
                    return True
                if cancelled.is_set():
                    return False
            raise RuntimeError("Không tìm được tên trống cho tệp trên Android.")
        finally:
            try:
                self.shell("rm", "-f", temporary, timeout=3)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                pass

    def preview_photo(self, entry, cancelled):
        from io import BytesIO

        from PIL import Image, ImageOps

        limit = 20 * 1024 * 1024
        if cancelled.is_set() or not entry.photo or not 0 < entry.size <= limit:
            return None
        if self.shell("stat", "-c", "%Y\t%s", entry.path).split() != [str(entry.modified), str(entry.size)]:
            return None
        script = "[ ! -L " + shlex.quote(entry.path) + " ] && " + shlex.join(
            ("head", "-c", str(limit + 1), entry.path)
        )
        reply = subprocess.run(self.adb.command("exec-out", script, serial=self.serial), capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                               env=self.adb.env, check=True)
        if cancelled.is_set() or len(reply.stdout) != entry.size:
            return None
        with Image.open(BytesIO(reply.stdout)) as image:
            if image.width * image.height > 45_000_000:
                return None
            image.thumbnail((360, 220))
            output = BytesIO()
            ImageOps.exif_transpose(image).convert("RGBA").save(output, "PNG")
            return output.getvalue()

    def _upload_bytes(self, raw, directory, filename, error_message):
        self.shell("mkdir", "-p", directory)
        target = directory + filename
        pending = target + ".part"
        upload = "cat > " + shlex.quote(pending) + " && " + shlex.join(("mv", "-f", pending, target))
        try:
            subprocess.run(self.adb.command("shell", "-T", upload, serial=self.serial),
                           input=raw, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=True, env=self.adb.env, timeout=20,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as error:
            try:
                self.shell("rm", "-f", pending, timeout=3)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                pass
            raise RuntimeError(error_message) from error
        self.scan(target)
        return target

    def send_vietqr(self, png, filename):
        if not re.fullmatch(r"VietQR-[0-9]+\.png", filename) or not png.startswith(PNG_SIGNATURE):
            raise ValueError("Ảnh vùng chọn không hợp lệ.")
        return self._upload_bytes(png, PICTURES, filename, "Không gửi được ảnh VietQR sang Android.")

    def send_clipboard_image(self, png, filename=None):
        if filename is None:
            filename = f"Clip-{int(time.time() * 1000)}.png"
        if not re.fullmatch(r"Clip-[0-9]+\.png", filename) or not png.startswith(PNG_SIGNATURE):
            raise ValueError("Ảnh Clipboard không hợp lệ.")
        return self._upload_bytes(png, PICTURES, filename, "Không gửi được ảnh Clipboard sang Android.")

    def _list_recent(self, directories, limit=30):
        quoted_dirs = " ".join(shlex.quote(d.rstrip("/")) for d in directories)
        script = (
            f"for d in {quoted_dirs}; do "
            "[ -d \"$d\" ] || continue; "
            f"ls -1t \"$d\" 2>/dev/null | head -n {int(limit)} | while IFS= read -r f; do "
            "[ -f \"$d/$f\" ] && [ ! -L \"$d/$f\" ] && stat -c '%Y\t%s\t%n' \"$d/$f\" 2>/dev/null; "
            "done; done; printf '.\\n'"
        )
        return self.run("shell", script, timeout=12)

    def recent_files(self, cancelled):
        files = []
        for photo, roots, extensions, max_bytes in (
            (True, RECENT_PHOTO_DIRS, PHOTO_EXTS, PHOTO_MAX_BYTES),
            (False, RECENT_DOWNLOAD_DIRS, None, PULL_MAX_BYTES),
        ):
            if cancelled.is_set():
                break
            listing = self._list_recent(roots)
            files.extend(RecentFile(path, modified, size, photo)
                         for modified, path, size in _parse_file_listing(listing, roots, extensions)
                         if size <= max_bytes)
        return sorted(files, key=lambda entry: (entry.modified, entry.path), reverse=True)

    def pull_recent_files(self, entries, dest_dir, cancelled):
        saved, failed = 0, []
        for entry in entries:
            if cancelled.is_set():
                break
            try:
                metadata = self.shell("stat", "-c", "%Y\t%s", entry.path, timeout=8)
                if metadata.split() != [str(entry.modified), str(entry.size)]:
                    failed.append(entry)
                    continue
                if cancelled.is_set():
                    break
                path = self.pull_file(entry.path, dest_dir, keep_existing=True,
                                      expected_size=entry.size, cancelled=cancelled)
                if path is not None:
                    saved += 1
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                failed.append(entry)
        return saved, failed

    def pull_file(self, remote_path, dest_dir, *, keep_existing=False, expected_size=None, cancelled=None):
        dest = Path(dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        local_name = sanitize_local_filename(PurePosixPath(remote_path).name)
        with TemporaryDirectory(dir=dest, prefix=".vietdesk-") as staging:
            part_path = Path(staging) / "download.part"
            self.run("pull", remote_path, str(part_path), timeout=120)
            size = part_path.stat().st_size if part_path.is_file() else 0
            if size <= 0 or (expected_size is not None and expected_size != size):
                raise RuntimeError("Android không trả về tệp hợp lệ.")
            if cancelled is not None and cancelled.is_set():
                return None
            if keep_existing:
                return _publish_with_unique_name(part_path, dest, local_name)
            final_path = dest / local_name
            os.replace(part_path, final_path)
            return final_path

    def pull_latest_photo(self, dest_dir, max_bytes=PHOTO_MAX_BYTES):
        listing = self._list_recent(PHOTO_DIRS)
        remote_path, _ = parse_latest_entry(listing, PHOTO_DIRS, allowed_exts=PHOTO_EXTS, max_bytes=max_bytes)
        local_path = self.pull_file(remote_path, dest_dir)
        raw = local_path.read_bytes()
        if not valid_image_bytes(raw):
            local_path.unlink(missing_ok=True)
            raise RuntimeError("Tệp ảnh mới nhất trên điện thoại không đúng định dạng hỗ trợ.")
        return local_path, raw

    def pull_latest_download(self, dest_dir, max_bytes=PULL_MAX_BYTES):
        listing = self._list_recent(DOWNLOAD_DIRS)
        remote_path, _ = parse_latest_entry(listing, DOWNLOAD_DIRS, max_bytes=max_bytes)
        return self.pull_file(remote_path, dest_dir)

    def install_apk(self, path):
        source = Path(path).resolve(strict=True)
        if not source.is_file() or source.suffix.lower() != ".apk":
            raise ValueError("Chọn một tệp .apk hợp lệ.")
        if "Success" not in self.run("install", str(source), timeout=120):
            raise RuntimeError("Android chưa xác nhận cài đặt APK.")

    def packages(self):
        return sorted({line[8:] for line in self.shell("pm", "list", "packages", "-3").splitlines()
                       if line.startswith("package:") and PACKAGE_NAME.fullmatch(line[8:])})

    def ring(self):
        self.shell("input", "keyevent", "KEYCODE_WAKEUP")
        result = self.shell("cmd", "notification", "post", "-t", "VietDesk",
                            "vietdesk-find", "Tìm điện thoại từ VietDesk")
        if "Error:" in result or "Exception" in result:
            raise RuntimeError("Android không cho phép gửi thông báo tìm điện thoại.")
