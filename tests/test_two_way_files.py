"""Unit tests for Stage 7: two-way latest file/photo pull and image clipboard conversion."""

from pathlib import Path
import struct
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch

from vietdesk.actions import (
    AndroidActions,
    DOWNLOAD_DIRS,
    PHOTO_DIRS,
    PHOTO_EXTS,
    PHOTO_MAX_BYTES,
    PNG_SIGNATURE,
    RecentFile,
    parse_latest_entry,
    sanitize_local_filename,
    valid_image_bytes,
)


def _tiny_png():
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    scanline = b"\x00\xff\x00\x00\x00\xff\x00"  # 2x1 RGB: red, green
    return (
        PNG_SIGNATURE
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(scanline))
        + chunk(b"IEND", b"")
    )


class LatestEntryParsingTests(unittest.TestCase):
    def test_picks_newest_valid_photo_across_folders_and_ignores_temp_or_traversal(self):
        listing = "\n".join([
            "1700000100\t150000\t/sdcard/DCIM/Camera/IMG_001.jpg",
            "1700000999\t4096\t/sdcard/DCIM/Camera/.hidden.jpg",
            "1700000998\t8192\t/sdcard/DCIM/Camera/incomplete.jpg.part",
            "1700000997\t8192\t/sdcard/DCIM/Camera/../../etc/passwd.jpg",
            "1700000500\t220000\t/sdcard/Pictures/Screenshots/Ảnh chụp màn hình 2026.png",
        ])
        chosen, size = parse_latest_entry(listing, PHOTO_DIRS, allowed_exts=PHOTO_EXTS)
        self.assertEqual(chosen, "/sdcard/Pictures/Screenshots/Ảnh chụp màn hình 2026.png")
        self.assertEqual(size, 220000)

    def test_enforces_max_bytes_limit_on_newest_candidate(self):
        listing = "1700000200\t50000000\t/sdcard/Download/movie.mp4\n"
        with self.assertRaises(RuntimeError):
            parse_latest_entry(listing, DOWNLOAD_DIRS, max_bytes=10 * 1024 * 1024)

    def test_filename_sanitization_and_image_signatures(self):
        self.assertEqual(sanitize_local_filename('Hóa đơn: <2026>|?.pdf'), "Hóa đơn_ _2026___.pdf")
        with self.assertRaises(ValueError):
            sanitize_local_filename("..")
        self.assertEqual(valid_image_bytes(_tiny_png()), ".png")
        self.assertEqual(valid_image_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 16), ".jpg")
        self.assertEqual(valid_image_bytes(b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 8), ".webp")
        self.assertIsNone(valid_image_bytes(b"not-an-image-at-all"))


class PullAndClipboardUploadTests(unittest.TestCase):
    def test_pull_latest_photo_validates_signature_and_saves_atomically(self):
        png = _tiny_png()
        adb = Mock()

        def fake_run(*args, **_kwargs):
            if args[0] == "shell":
                return "1700000800\t128\t/sdcard/DCIM/Camera/IMG_2026.png\n"
            if args[0] == "pull":
                Path(args[2]).write_bytes(png)
                return "1 file pulled"
            return ""

        adb.run.side_effect = fake_run
        actions = AndroidActions(adb, "redmi")
        with tempfile.TemporaryDirectory() as tmp:
            saved_path, raw = actions.pull_latest_photo(tmp)
            self.assertEqual(saved_path.name, "IMG_2026.png")
            self.assertEqual(raw, png)
            self.assertTrue(saved_path.is_file())

    def test_send_clipboard_image_uploads_png_and_scans_mediastore(self):
        png = _tiny_png()
        adb = Mock()
        adb.env = {}
        adb.command.return_value = ["adb", "shell", "-T", "upload"]
        actions = AndroidActions(adb, "redmi")
        with patch("vietdesk.actions.subprocess.run") as run_mock:
            target = actions.send_clipboard_image(png, "Clip-12345.png")
        self.assertEqual(target, "/sdcard/Pictures/VietDesk/Clip-12345.png")
        self.assertEqual(run_mock.call_args.kwargs["input"], png)


class RecentFilesTests(unittest.TestCase):
    def test_lists_eligible_items_from_both_categories_without_pulling(self):
        adb = Mock()
        adb.run.side_effect = [
            "\n".join((
                f"30\t{PHOTO_MAX_BYTES + 1}\t/sdcard/DCIM/Camera/large.png",
                "10\t15\t/sdcard/DCIM/Camera/Ảnh 1.png",
                "40\t15\t/sdcard/DCIM/Camera/partial.png.part",
            )),
            "20\t30\t/sdcard/Download/VietDesk/Document.pdf",
        ]
        entries = AndroidActions(adb, "fixture").recent_files(Event())
        self.assertEqual([(entry.name, entry.photo) for entry in entries],
                         [("Document.pdf", False), ("Ảnh 1.png", True)])
        self.assertEqual([call.args[0] for call in adb.run.call_args_list], ["shell", "shell"])
        self.assertTrue(all(call.kwargs["serial"] == "fixture" for call in adb.run.call_args_list))

    def test_saves_three_selected_photos_without_overwriting_and_reports_changed_items(self):
        entries = [
            RecentFile(f"/sdcard/DCIM/Camera/Photo {index}.png", 10, 3, True)
            for index in range(4)
        ]
        adb = Mock()

        def fake_run(*args, **_kwargs):
            if args[0] == "shell":
                return "11\t3" if "Photo 1.png" in args[1] else "10\t3"
            Path(args[2]).write_bytes(b"new")

        adb.run.side_effect = fake_run
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / "Photo 0.png").write_bytes(b"existing")
            (dest / "Photo 0 (2).png").write_bytes(b"existing")
            result = AndroidActions(adb, "fixture").pull_recent_files(entries, dest, Event())
            self.assertEqual(result, (3, [entries[1]]))
            self.assertEqual({path.name: path.read_bytes() for path in dest.iterdir()}, {
                "Photo 0.png": b"existing",
                "Photo 0 (2).png": b"existing",
                "Photo 0 (3).png": b"new",
                "Photo 2.png": b"new",
                "Photo 3.png": b"new",
            })

    def test_cancellation_during_pull_discards_staged_file_and_skips_remaining_items(self):
        cancelled = Event()
        adb = Mock()

        def fake_run(*args, **_kwargs):
            if args[0] == "shell":
                return "10\t3"
            Path(args[2]).write_bytes(b"new")
            cancelled.set()

        adb.run.side_effect = fake_run
        entries = [RecentFile(f"/sdcard/Download/Example {index}.pdf", 10, 3, False)
                   for index in range(2)]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(AndroidActions(adb, "fixture").pull_recent_files(entries, tmp, cancelled), (0, []))
            self.assertEqual(list(Path(tmp).iterdir()), [])
        self.assertEqual(adb.run.call_count, 2)


@unittest.skipUnless(sys.platform == "win32", "Windows-only DIB and GDI+ image tests.")
class WindowsDibConversionTests(unittest.TestCase):
    def test_dib_32bit_and_24bit_roundtrip_through_gdiplus(self):
        from vietdesk.win_images import _image_to_dib_and_png, dib_to_png

        png = _tiny_png()
        dib32, out_png = _image_to_dib_and_png(png)
        self.assertEqual(out_png, png)
        reencoded = dib_to_png(dib32)
        self.assertTrue(reencoded.startswith(PNG_SIGNATURE))
        dib_again, _ = _image_to_dib_and_png(reencoded)
        self.assertEqual(dib_again, dib32)

        # 24-bit bottom-up DIB with 4-byte row padding (width=1 -> 3 bytes + 1 pad byte)
        header24 = struct.pack("<IiiHHIIiiII", 40, 1, 1, 1, 24, 0, 4, 0, 0, 0, 0)
        pixel24 = b"\x10\x20\x30\x00"  # BGR=(0x10, 0x20, 0x30) + pad
        png24 = dib_to_png(header24 + pixel24)
        dib_from_24, _ = _image_to_dib_and_png(png24)
        self.assertEqual(dib_from_24[-4:-1], b"\x10\x20\x30")
