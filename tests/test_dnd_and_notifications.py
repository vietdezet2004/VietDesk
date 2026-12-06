"""Unit tests for Stage 11: Auto DND guard, Notification parser, Smart OTP, and clipboard sequence clear."""

import sys
import unittest
from unittest.mock import Mock, patch

from vietdesk.app import App
from vietdesk.dnd import DndGuard
from vietdesk.notifications import (
    NotificationPoller,
    extract_otp,
    parse_notifications,
)


class AutoDndGuardTests(unittest.TestCase):
    def test_enables_and_restores_dnd_only_when_originally_off(self):
        adb = Mock()
        adb.run.return_value = "0\n"
        guard = DndGuard()
        self.assertTrue(guard.enter(adb, "redmi"))
        self.assertTrue(guard.active)
        adb.run.assert_any_call("shell", "cmd notification set_dnd priority", serial="redmi", timeout=4)

        self.assertTrue(guard.exit())
        self.assertFalse(guard.active)
        adb.run.assert_any_call("shell", "cmd notification set_dnd off", serial="redmi", timeout=4)

    def test_preserves_existing_user_dnd_without_turning_it_off_on_exit(self):
        adb = Mock()
        adb.run.return_value = "1\n"  # User already enabled DND before presentation
        guard = DndGuard()
        self.assertFalse(guard.enter(adb, "redmi"))
        self.assertFalse(guard.active)
        self.assertFalse(guard.exit(adb, "redmi"))
        self.assertEqual(adb.run.call_count, 1)


class NotificationAndSmartOtpTests(unittest.TestCase):
    def test_parses_typed_and_plain_notifications_skipping_ongoing_and_system(self):
        dump = """
  NotificationRecord(0x01: pkg=com.android.systemui key=0|com.android.systemui|1|null|1000)
    flags=0x00000000 postTime=1700000001
    android.title=String (System)
    android.text=String (Ignored)
  NotificationRecord(0x02: pkg=com.zing.zalo key=0|com.zing.zalo|10|null|10234)
    flags=0x00000042 postTime=1700000002
    android.title=String (Cuộc gọi đang diễn ra)
    android.text=String (Ongoing service)
  NotificationRecord(0x03: pkg=com.zing.zalo key=0|com.zing.zalo|11|chat|10234)
    flags=0x00000010 postTime=1700000100
    extras={
      android.title=String (Nhóm Đồ Án)
      android.text=String ( Tối nay 8h họp nhé )
    }
  NotificationRecord(0x04: pkg=com.google.android.apps.messaging key=0|sms|99|null|10111)
    flags=0x00000010 postTime=1700000200
    android.title=Vietcombank
    android.text=Quý khách chuyển 500000 VND. Mã OTP xác thực giao dịch là 482910 (hiệu lực 60 giây).
"""
        poller = NotificationPoller()
        # First poll primes state without firing historical notifications
        fresh0, otp0, _ = poller.process_dump(dump.split("NotificationRecord(0x03:")[0])
        self.assertEqual(fresh0, [])
        self.assertIsNone(otp0)

        # Second poll sees the two new user notifications and extracts the right OTP (not 500000 VND or 60 giây!)
        fresh1, otp1, warn_redacted = poller.process_dump(dump)
        self.assertEqual(len(fresh1), 2)
        self.assertEqual(fresh1[0].title, "Nhóm Đồ Án")
        self.assertEqual(fresh1[1].package, "com.google.android.apps.messaging")
        self.assertEqual(otp1, "482910")
        self.assertFalse(warn_redacted)

        # Re-polling identical dump produces nothing
        fresh2, otp2, _ = poller.process_dump(dump)
        self.assertEqual(fresh2, [])
        self.assertIsNone(otp2)

    def test_otp_extractor_avoids_false_positives_and_detects_redacted_dumps(self):
        self.assertIsNone(extract_otp("Ngân hàng", "Biến động số dư +1500000 VND lúc 18:30 năm 2026"))
        self.assertEqual(extract_otp("Google", "G-839201 is your Google verification code."), "839201")
        self.assertEqual(extract_otp("Zalo", "Ma xac nhan dang nhap Zalo cua ban: 7391"), "7391")

        redacted_dump = """
  NotificationRecord(0x09: pkg=com.zing.zalo key=0|zalo|55|null|10234)
    flags=0x00000010 postTime=1700000500
    android.title=REDACTED
    android.text=REDACTED
"""
        items = parse_notifications(redacted_dump)
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0].redacted)

    def test_windows_notification_contains_no_title_body_or_otp(self):
        app = App.__new__(App)
        app.tray = Mock()
        app.status = Mock()
        app._apply_polled_notifications(True, None, False)
        app.tray.notify_balloon.assert_called_once_with("VietDesk", "Có thông báo mới trên điện thoại.")
        app._apply_polled_notifications(True, "123456", False)
        self.assertEqual(app.latest_otp, "123456")
        self.assertNotIn("123456", str(app.status.set.call_args))
        self.assertNotIn("123456", str(app.tray.notify_balloon.call_args))


@unittest.skipUnless(sys.platform == "win32", "Windows clipboard sequence check.")
class ClipboardSequenceClearTests(unittest.TestCase):
    def test_private_write_refuses_to_publish_payload_when_a_marker_fails(self):
        from vietdesk import win_clipboard as clipboard

        with patch.object(clipboard.u, "OpenClipboard", return_value=True), \
             patch.object(clipboard.u, "EmptyClipboard", return_value=True), \
             patch.object(clipboard.u, "CloseClipboard", return_value=True), \
             patch.object(clipboard, "_alloc_bytes", side_effect=(100, 101, 102, 103)), \
             patch.object(clipboard.k, "GlobalFree"), \
             patch.object(clipboard.u, "SetClipboardData", side_effect=(True, False)) as publish:
            self.assertIsNone(clipboard.write_unicode_clipboard("demo-only"))
        self.assertEqual([call.args[0] for call in publish.call_args_list],
                         [clipboard.FMT_EXCLUDE_MONITOR, clipboard.FMT_CAN_HISTORY])

    def test_manual_send_uses_privacy_filtered_read(self):
        app = App.__new__(App)
        app.session = Mock()
        app.status = Mock()
        app.root = Mock()
        app.clip_paused_var = Mock()
        app.clip_paused_var.get.return_value = False
        with patch("vietdesk.win_clipboard.read_unicode_clipboard", return_value=None) as read:
            app.send_clipboard()
        read.assert_called_once_with(owner=app.root.winfo_id.return_value)
        app.root.clipboard_get.assert_not_called()
        app.session.clipboard_set.assert_not_called()

    def test_private_image_is_not_read_for_transfer(self):
        from vietdesk import win_images

        with patch.object(win_images.u, "OpenClipboard", return_value=True), \
             patch.object(win_images.u, "CloseClipboard"), \
             patch.object(win_images, "clipboard_is_private", return_value=True), \
             patch.object(win_images.u, "GetClipboardData") as read_data:
            self.assertIsNone(win_images.read_clipboard_png())
        read_data.assert_not_called()

    def test_only_clears_clipboard_when_sequence_matches(self):
        from vietdesk import win_clipboard

        with patch.object(win_clipboard.u, "GetClipboardSequenceNumber", return_value=42), \
             patch.object(win_clipboard.u, "OpenClipboard", return_value=True), \
             patch.object(win_clipboard.u, "EmptyClipboard", return_value=True) as empty_mock, \
             patch.object(win_clipboard.u, "CloseClipboard", return_value=True):
            self.assertFalse(win_clipboard.clear_clipboard_if_sequence(99))
            empty_mock.assert_not_called()
            self.assertTrue(win_clipboard.clear_clipboard_if_sequence(42))
            empty_mock.assert_called_once()
