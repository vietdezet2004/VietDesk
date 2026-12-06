import queue
import socket
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from vietdesk import settings
from vietdesk.app import describe_connection_stage
from vietdesk.session import Session


class SettingsProfileTests(unittest.TestCase):
    def test_saves_and_restores_layout_per_phone_without_losing_other_devices(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / "settings.json"
            with patch("vietdesk.settings.location", return_value=cfg_file):
                state = settings.update_profile(
                    {},
                    "adb-redmi-k70",
                    model="Redmi K70 Pro",
                    monitor=r"\\.\DISPLAY2",
                    side="left",
                    portal_top=24,
                    portal_delay=190,
                    shared_clipboard=True,
                )
                state = settings.update_profile(
                    state,
                    "adb-second-phone",
                    model="Pixel",
                    monitor=r"\\.\DISPLAY1",
                    side="right",
                    portal_top=35,
                    portal_delay=140,
                    shared_clipboard=False,
                )
                settings.write(state)
                loaded = settings.read()

        self.assertEqual(settings.active_guid(loaded), "adb-second-phone")
        redmi = settings.get_profile(loaded, "adb-redmi-k70")
        self.assertEqual(redmi["model"], "Redmi K70 Pro")
        self.assertEqual(redmi["monitor"], r"\\.\DISPLAY2")
        self.assertEqual(redmi["side"], "left")
        self.assertEqual(redmi["portal_top"], 24)
        self.assertEqual(redmi["portal_delay"], 190)
        self.assertTrue(redmi["shared_clipboard"])

        pixel = settings.get_profile(loaded, "adb-second-phone")
        self.assertFalse(pixel["shared_clipboard"])

    def test_supports_legacy_single_device_settings_format(self):
        legacy = {"guid": "adb-legacy-1", "model": "Redmi Note"}
        self.assertEqual(settings.active_guid(legacy), "adb-legacy-1")
        profile = settings.get_profile(legacy)
        self.assertEqual(profile["model"], "Redmi Note")
        self.assertEqual(profile["side"], "right")
        self.assertEqual(profile["portal_top"], 70)
        self.assertFalse(profile["shared_clipboard"])

    def test_profile_write_keeps_only_configuration_and_explicit_opt_ins(self):
        raw = {
            "guid": "adb-test-phone",
            "qr_token": "demo-pairing-token",
            "devices": {
                "adb-test-phone": {
                    "notif_sync": True,
                    "shared_clipboard": "false",
                    "last_endpoint": "192.168.1.44:32100",
                    "clipboard": "fixture-text",
                },
                "invalid-id": {"model": "ignored"},
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / "settings.json"
            with patch("vietdesk.settings.location", return_value=cfg_file):
                settings.write(raw)
                stored = cfg_file.read_text(encoding="utf-8")
                profile = settings.get_profile(settings.read())
        for value in ("demo-pairing-token", "fixture-text", "invalid-id"):
            self.assertNotIn(value, stored)
        self.assertTrue(profile["notif_sync"])
        self.assertFalse(profile["shared_clipboard"])
        self.assertEqual(profile["last_endpoint"], "192.168.1.44:32100")


class StageGuidanceTests(unittest.TestCase):
    def test_distinguishes_paired_connected_and_controlling_with_actionable_steps(self):
        stage, _, hint = describe_connection_stage(
            connected=False, active=False, paired_only=True
        )
        self.assertIn("Đã ghép", stage)
        self.assertIn("IP:cổng kết nối", hint)

        stage, _, hint = describe_connection_stage(
            connected=False, active=False, current_model="Redmi K70 Pro"
        )
        self.assertIn("Đã ghép", stage)
        self.assertIn("Dùng thiết bị này", hint)

        stage, _, hint = describe_connection_stage(
            connected=False, active=False, current_model="Redmi K70 Pro", session_failed=True
        )
        self.assertIn("Đã ghép", stage)
        self.assertIn("Gỡ lỗi USB (Cài đặt bảo mật)", hint)

        stage, _, hint = describe_connection_stage(
            connected=True, active=False, current_model="Redmi K70 Pro", mouse_locked=True
        )
        self.assertIn("Đã kết nối", stage)
        self.assertIn("Khóa chuột", stage)
        self.assertIn("Clipboard chung vẫn hoạt động", hint)

        stage, _, hint = describe_connection_stage(
            connected=True, active=False, current_model="Redmi K70 Pro", monitor_missing=True
        )
        self.assertIn("Đã kết nối", stage)
        self.assertIn("Tạm dừng cổng mép", stage)
        self.assertIn("Clipboard chung vẫn hoạt động", hint)

        stage, _, _ = describe_connection_stage(
            connected=True, active=True, current_model="Redmi K70 Pro"
        )
        self.assertEqual(stage, "Đang điều khiển · Redmi K70 Pro")


class SharedClipboardSessionTests(unittest.TestCase):
    def test_autosync_receives_vietnamese_multiline_suppresses_echo_and_honors_pause(self):
        events = queue.Queue()
        desktop, phone = socket.socketpair()
        phone.settimeout(2)
        session = Session(
            None, "", None, lambda event, value: events.put((event, value)), clipboard_autosync=True
        )
        session.socket = desktop
        session.stream = desktop.makefile("rb")
        sender = threading.Thread(target=session._send)
        receiver = threading.Thread(target=session._listen)
        sender.start()
        receiver.start()
        try:
            # 1. Outbound copy from laptop -> echoed back with CRLF by Android should be suppressed.
            outbound = "Xin chào Redmi K70 Pro\nDòng thứ hai"
            session.clipboard_set(outbound, quiet=True)
            _ = phone.recv(1024)
            echo_bytes = "Xin chào Redmi K70 Pro\r\nDòng thứ hai".encode("utf-8")
            phone.sendall(struct.pack(">BI", 0, len(echo_bytes)) + echo_bytes)

            # 2. Genuine new copy from Android arrives as clipboard_auto.
            incoming = "Nội dung từ Zalo\ncó dấu tiếng Việt đầy đủ".encode("utf-8")
            phone.sendall(struct.pack(">BI", 0, len(incoming)) + incoming)
            self.assertEqual(events.get(timeout=2), ("clipboard_auto", incoming.decode("utf-8")))

            # 3. Pausing shared clipboard blocks both incoming and outgoing transfers.
            session.set_clipboard_paused(True)
            session.clipboard_set("OTP 123456", quiet=True)
            with session.clip_lock:
                session._quiet_sequences.add(777)
            otp_from_phone = b"999888"
            phone.sendall(
                struct.pack(">BI", 0, len(otp_from_phone)) + otp_from_phone + struct.pack(">BQ", 1, 777)
            )
            self.assertEqual(events.get(timeout=2), ("clipboard_ack", 777))

            # Resume and send a fresh Android copy to prove earlier paused OTP was dropped.
            session.set_clipboard_paused(False)
            resumed = "Đã bật lại an toàn".encode("utf-8")
            phone.sendall(struct.pack(">BI", 0, len(resumed)) + resumed)
            self.assertEqual(events.get(timeout=2), ("clipboard_auto", "Đã bật lại an toàn"))
        finally:
            session.close()
            phone.close()
            sender.join(2)
            receiver.join(2)


@unittest.skipUnless(sys.platform == "win32", "Windows-only monitor and clipboard helpers.")
class WindowsMonitorAndClipboardTests(unittest.TestCase):
    def test_monitor_resolution_pauses_when_saved_external_display_is_unplugged(self):
        from vietdesk.win_input import MonitorDescriptor, resolve_portal_monitor
        from vietdesk.win_clipboard import normalize_for_windows

        laptop = MonitorDescriptor(r"\\.\DISPLAY1", "Màn hình 1", 0, 0, 1920, 1080, True)
        external = MonitorDescriptor(r"\\.\DISPLAY2", "Màn hình 2", 1920, 0, 4480, 1440, False)

        chosen, status = resolve_portal_monitor([laptop, external], r"\\.\DISPLAY2", "right")
        self.assertEqual((chosen, status), (external, "ok"))

        # Unplugging DISPLAY2 must report 'missing' rather than silently jumping to DISPLAY1.
        chosen_after_unplug, status_after_unplug = resolve_portal_monitor([laptop], r"\\.\DISPLAY2", "right")
        self.assertIsNone(chosen_after_unplug)
        self.assertEqual(status_after_unplug, "missing")

        # Auto mode selects outermost monitor on the requested side.
        auto_right, auto_status = resolve_portal_monitor([laptop, external], "", "right")
        self.assertEqual((auto_right, auto_status), (external, "ok"))
        self.assertEqual(normalize_for_windows("dòng 1\ndòng 2\r\ndòng 3"), "dòng 1\r\ndòng 2\r\ndòng 3")
