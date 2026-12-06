"""Regression tests for the Windows rollout without a connected phone."""

import shlex
import subprocess
import threading
import unittest
from unittest.mock import Mock

from vietdesk.actions import AndroidActions, safe_link
from vietdesk.app import App
from vietdesk.preview import command
from vietdesk.session import Session
from vietdesk.settings import get_profile


class WatchdogTests(unittest.TestCase):
    def test_transport_loss_marks_closed_notifies_once_before_cleanup(self):
        serial = "192.168.1.25:31111"
        adb = Mock()
        adb.run.side_effect = [
            f"List of devices attached\n{serial}\tdevice",
            subprocess.TimeoutExpired(["adb", "shell", "true"], 2.5),
        ]
        notified = []
        session = Session(adb, serial, None,
                          lambda event, _: notified.append((event, session.closed.is_set())))
        session.process = Mock()
        session.process.poll.return_value = None
        session.closed.wait = Mock(return_value=False)
        session._cleanup = Mock(side_effect=lambda: notified.append(("cleanup", True)))
        session._watchdog()
        session._handle_loss()
        self.assertEqual(notified, [("lost", True), ("cleanup", True)])
        self.assertEqual(adb.run.call_args.args, ("shell", "true"))
        self.assertEqual(adb.run.call_args.kwargs["serial"], serial)

    def test_watchdog_does_not_touch_adb_after_normal_close(self):
        adb = Mock()
        session = Session(adb, "phone", None, None)
        session.close()
        thread = threading.Thread(target=session._watchdog)
        thread.start()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        adb.run.assert_not_called()

    def test_pause_drops_pending_shared_clipboard_writes(self):
        session = Session(None, "phone", None, None)
        session.clipboard_set("old")
        session.post("key", 4, True)
        session.set_clipboard_paused(True)
        session.clipboard_set("new")
        self.assertEqual(list(session.events), [("key", 4, True)])

    def test_pause_cancels_queued_read_and_compose(self):
        session = Session(None, "phone", None, None)
        session.clipboard_get()
        session.paste_text("synthetic compose message")
        session.set_clipboard_paused(True)
        self.assertIsNone(session.clip_request)
        self.assertFalse(session.events)
        with self.assertRaises(RuntimeError):
            session.paste_text("synthetic private message")
        session.set_clipboard_paused(False)
        session.clipboard_get()
        self.assertEqual(session.events[0][0], "clipboard_read")

    def test_paused_compose_hotkey_does_not_leave_portal_blocked(self):
        app = App.__new__(App)
        app.session = Session(None, "phone", None, None)
        app.compose = None
        app.capture = Mock()
        app.status = Mock()
        app.clip_paused_var = Mock()
        app.clip_paused_var.get.return_value = True
        app.open_compose()
        app.capture.block_portal.clear.assert_called_once_with()
        self.assertIsNone(app.compose)


class ActionsTests(unittest.TestCase):
    def test_url_and_shell_arguments_preserve_query_without_execution(self):
        adb = Mock()
        adb.run.return_value = "Starting: Intent"
        phone = AndroidActions(adb, "redmi")
        link = "https://example.com/?a=1&b=';echo-test'"
        phone.open_link(link)
        args = adb.run.call_args.args
        self.assertEqual(args[0], "shell")
        self.assertEqual(shlex.split(args[1]),
                         ["am", "start", "-a", "android.intent.action.VIEW", "-d", link])
        self.assertEqual(adb.run.call_args.kwargs["serial"], "redmi")
        for invalid in ("file:///private", "javascript:alert(1)", "https://host\nwhoami", "https://a:b@host"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                safe_link(invalid)

    def test_media_scanner_uses_one_quoted_uri(self):
        adb = Mock()
        phone = AndroidActions(adb, "redmi")
        phone.scan("/sdcard/Download/VietDesk/a & b '#.png")
        args = shlex.split(adb.run.call_args.args[1])
        self.assertEqual(args[-1], "file:///sdcard/Download/VietDesk/a%20%26%20b%20%27%23.png")

    def test_preview_uses_supported_flags_and_validated_virtual_display_package(self):
        argv = command("scrcpy.exe", "redmi", screen_off=True)
        self.assertIn("--mouse=sdk", argv)
        self.assertIn("--turn-screen-off", argv)
        self.assertIn("--stay-awake", argv)
        self.assertIn("--no-clipboard-autosync", argv)
        app = command("scrcpy.exe", "redmi", autosync=True, package="com.example.chat")
        self.assertIn("--new-display=1080x2400/420", app)
        self.assertIn("--start-app=com.example.chat", app)
        self.assertNotIn("--no-clipboard-autosync", app)
        with self.assertRaises(ValueError):
            command("scrcpy.exe", "redmi", package="foo;id")

    def test_new_device_does_not_share_clipboard_before_opt_in(self):
        self.assertFalse(get_profile({}, "adb-fresh-phone")["shared_clipboard"])


class TrayOptionsTests(unittest.TestCase):
    def test_menu_reflects_laptop_lock_and_clipboard_pause(self):
        app = App.__new__(App)
        app.current, app.session, app.preview_process, app.busy = object(), object(), None, False
        app.mouse_locked_var = Mock()
        app.mouse_locked_var.get.return_value = True
        app.shared_clip_var = Mock()
        app.shared_clip_var.get.return_value = True
        app.clip_paused_var = Mock()
        app.clip_paused_var.get.return_value = True
        app.on_clipboard_pause_changed = Mock()
        app.on_mouse_lock_changed = Mock()
        options = dict(app.tray_options())
        options["Mở khóa chuột ở laptop"]()
        options["Tiếp tục Clipboard chung"]()
        app.mouse_locked_var.set.assert_called_once_with(False)
        app.clip_paused_var.set.assert_called_once_with(False)
        app.on_mouse_lock_changed.assert_called_once_with()
        app.on_clipboard_pause_changed.assert_called_once_with()
        app.busy = True
        options = dict(app.tray_options())
        self.assertIsNone(options["Ngắt kết nối"])
        self.assertIsNone(options["Tiếp tục Clipboard chung"])
