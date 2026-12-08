"""Regression tests for the Windows rollout without a connected phone."""

from io import BytesIO
import shlex
import subprocess
import threading
import unittest
from unittest.mock import Mock, patch

from vietdesk.actions import AndroidActions, safe_link
from vietdesk.app import App, Device
from vietdesk.preview import _watch_input_permission, command
from vietdesk.session import WATCHDOG_INTERVAL, WATCHDOG_RETRY_DELAY, Session
from vietdesk.settings import get_profile, update_profile


class WatchdogTests(unittest.TestCase):
    def test_transport_loss_marks_closed_notifies_once_before_cleanup(self):
        serial = "192.168.1.25:31111"
        adb = Mock()
        adb.run.side_effect = [
            f"List of devices attached\n{serial}\tdevice",
            subprocess.TimeoutExpired(["adb", "shell", "true"], 2.5),
            f"List of devices attached\n{serial}\tdevice",
            subprocess.TimeoutExpired(["adb", "shell", "true"], 2.5),
        ]
        notified = []
        session = Session(adb, serial, None,
                          lambda event, detail: notified.append((event, detail, session.closed.is_set())))
        session.process = Mock()
        session.process.poll.return_value = None
        session.closed.wait = Mock(return_value=False)
        session._cleanup = Mock(side_effect=lambda: notified.append(("cleanup", True)))
        session._watchdog()
        session._handle_loss()
        self.assertEqual(notified, [
            ("lost", "ADB không phản hồi sau khi kiểm tra lại. Đã trả điều khiển về laptop.", True),
            ("cleanup", True),
        ])
        self.assertEqual(adb.run.call_args.args, ("shell", "true"))
        self.assertEqual(adb.run.call_args.kwargs["serial"], serial)

    def test_watchdog_recovers_from_an_isolated_adb_failure(self):
        for serial in ("USB-fixture", "192.0.2.25:31111"):
            with self.subTest(serial=serial):
                adb = Mock()
                devices = f"List of devices attached\n{serial}\tdevice"
                timeout = subprocess.TimeoutExpired(["adb", "shell", "true"], 2.5)
                adb.run.side_effect = [devices, timeout, devices, "", devices, timeout]
                session = Session(adb, serial, None, Mock())
                session.process = Mock()
                session.process.poll.return_value = None
                session.closed.wait = Mock(side_effect=[False, False, False, True])

                session._watchdog()

                self.assertFalse(session.closed.is_set())
                session.notify.assert_not_called()
                self.assertEqual([call.args[0] for call in session.closed.wait.call_args_list], [
                    WATCHDOG_INTERVAL, WATCHDOG_RETRY_DELAY, WATCHDOG_INTERVAL, WATCHDOG_RETRY_DELAY,
                ])

    def test_watchdog_closes_immediately_if_scrcpy_has_exited(self):
        session = Session(Mock(), "USB-fixture", None, Mock())
        session.process = Mock()
        session.process.poll.return_value = 1
        session.closed.wait = Mock(return_value=False)
        session._cleanup = Mock()

        session._watchdog()

        self.assertTrue(session.closed.is_set())
        session.adb.run.assert_not_called()
        session.notify.assert_called_once_with(
            "lost", "Tiến trình scrcpy đã kết thúc. Đã trả điều khiển về laptop."
        )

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
        self.assertIn("--keyboard=sdk", argv)
        self.assertIn("--no-mouse-hover", argv)
        self.assertIn("--mouse-bind=bhsn:++++", argv)
        self.assertNotIn("--no-control", argv)
        self.assertIn("--turn-screen-off", argv)
        self.assertIn("--stay-awake", argv)
        self.assertIn("--no-clipboard-autosync", argv)
        app = command("scrcpy.exe", "redmi", autosync=True, package="com.example.chat")
        self.assertIn("--new-display=1080x2400/420", app)
        self.assertIn("--start-app=com.example.chat", app)
        self.assertNotIn("--no-clipboard-autosync", app)
        with self.assertRaises(ValueError):
            command("scrcpy.exe", "redmi", package="foo;id")

    def test_preview_diagnostics_reports_permission_denial_only_once(self):
        stderr = BytesIO(b"fixture: startup\nrequires INJECT_EVENTS permission\nrequires INJECT_EVENTS permission\n")
        blocked = Mock()
        _watch_input_permission(stderr, blocked)
        blocked.set.assert_called_once_with()
        self.assertTrue(stderr.closed)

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

    def test_paired_host_dialog_can_hide_and_reopen_without_revoking(self):
        app = App.__new__(App)
        app.host_dialog = Mock()
        app.host_panel = Mock()
        app.host_panel.paired.return_value = True
        app.close_host_panel = Mock()

        app.dismiss_host_dialog()
        app.open_host_panel()

        app.host_dialog.withdraw.assert_called_once_with()
        app.host_dialog.deiconify.assert_called_once_with()
        app.host_dialog.lift.assert_called_once_with()
        app.close_host_panel.assert_not_called()

    def test_dismissing_an_unused_host_invitation_revokes_it(self):
        app = App.__new__(App)
        app.host_dialog = Mock()
        app.host_panel = Mock()
        app.host_panel.paired.return_value = False
        app.close_host_panel = Mock()

        app.dismiss_host_dialog()

        app.host_dialog.withdraw.assert_not_called()
        app.close_host_panel.assert_called_once_with()


class ConfirmTargetTests(unittest.TestCase):
    def _qr_app(self):
        app = App.__new__(App)
        app.cancel = threading.Event()
        app.saved = {}
        app.host_after_pair = False
        app.status = Mock()
        app._hide_qr = Mock()
        app._qr_feedback = Mock()
        app._apply_saved_profile = Mock()
        app.show_desk_page = Mock()
        app.use_device = Mock()
        return app

    def test_dashboard_pairing_opens_host_without_starting_scrcpy(self):
        app = self._qr_app()
        app.host_after_pair = True
        app.adb = Mock()
        app.pairing = Mock()
        app._open_host_for = Mock()
        phone = Device("demo-fixture", "Android", "adb-demo-qr")

        app._show_pairing_result((phone.guid, phone), from_qr=True)

        app._open_host_for.assert_called_once_with(app.adb, phone)
        app.use_device.assert_not_called()
        self.assertFalse(app.host_after_pair)

    def test_verified_qr_starts_the_session_without_changing_page(self):
        app = self._qr_app()
        phone = Device("192.168.1.20:32100", "Demo Phone", "adb-demo-qr")
        app._show_pairing_result(("adb-demo-qr", phone), from_qr=True)
        self.assertIs(app.current, phone)
        app._apply_saved_profile.assert_called_once_with("adb-demo-qr")
        app.use_device.assert_called_once_with(from_qr=True)
        app.show_desk_page.assert_not_called()

    def test_qr_with_a_different_identity_offers_recovery_without_control(self):
        app = self._qr_app()
        phone = Device("192.168.1.20:32100", "Demo Phone", "adb-demo-other")
        with patch("vietdesk.settings.write"):
            app._show_pairing_result(("adb-demo-qr", phone), from_qr=True)
        self.assertIsNone(app.current)
        self.assertEqual(app._qr_feedback.call_args.kwargs.get("action"), "recovery")
        app.use_device.assert_not_called()
        app.show_desk_page.assert_not_called()

    def test_cancelling_qr_blocks_a_verified_result_that_arrives_late(self):
        app = self._qr_app()
        phone = Device("192.168.1.20:32100", "Demo Phone", "adb-demo-qr")
        app.cancel.set()
        app._show_pairing_result(("adb-demo-qr", phone), from_qr=True)
        app.use_device.assert_not_called()
        app._apply_saved_profile.assert_not_called()

    def test_remembered_address_cannot_start_control_without_device_identity(self):
        for reported_guid in ("", "adb-other-phone", "adb-expected-phone"):
            with self.subTest(reported_guid=reported_guid):
                app = App.__new__(App)
                address = "192.168.1.20:32100"
                app.saved = update_profile({}, "adb-expected-phone", last_endpoint=address)
                app.selected_saved_guid = ""
                app.busy = False
                app.session = app.preview_process = None
                app.cancel = threading.Event()
                app.status = Mock()
                app._apply_saved_profile = Mock()
                app._resolve = Mock(return_value=None)
                app._start_adb = Mock()
                app._start_adb.return_value.connected_usb.return_value = []
                app._start_adb.return_value.discovered_endpoint.return_value = ""
                app._start_adb.return_value.connect.return_value = address
                app._start_adb.return_value.run.side_effect = ("Android fixture", reported_guid)
                app._show_pair_recovery = Mock()
                app._show_pairing_result = Mock()
                app.use_device = Mock()
                app._submit = lambda work, done: done(work())
                app.connect_saved()
                if reported_guid == "adb-expected-phone":
                    app.use_device.assert_called_once_with()
                else:
                    app.use_device.assert_not_called()
                    app._show_pair_recovery.assert_called_once_with()

    def test_reconnect_uses_selected_profile_at_new_discovered_address(self):
        app = App.__new__(App)
        old_address, new_address = "192.168.1.20:32100", "192.168.1.25:45700"
        saved = update_profile({}, "adb-first-phone", last_endpoint=old_address)
        app.saved = update_profile(saved, "adb-second-phone")
        app.selected_saved_guid = "adb-first-phone"
        app.busy = False
        app.session = app.preview_process = None
        app.cancel = threading.Event()
        app.status = Mock()
        app._apply_saved_profile = Mock()
        app._resolve = Mock(side_effect=RuntimeError("mDNS fixture"))
        adb = Mock()
        adb.connected_usb.return_value = []
        adb.discovered_endpoint.return_value = new_address
        adb.connect.return_value = new_address
        adb.run.side_effect = ("Android fixture", "adb-first-phone")
        app._start_adb = Mock(return_value=adb)
        app._show_pairing_result = Mock()
        app.use_device = Mock()
        app._submit = lambda work, done: done(work())

        app.connect_saved()

        app._apply_saved_profile.assert_called_once_with("adb-first-phone")
        adb.discovered_endpoint.assert_called_once_with("adb-first-phone")
        adb.connect.assert_called_once_with(new_address)
        adb.pair.assert_not_called()
        app.use_device.assert_called_once_with()

    def test_disconnected_profile_drops_stale_transport_and_keeps_preferences(self):
        app = App.__new__(App)
        app.saved = update_profile({}, "adb-first-phone", side="left")
        app.current = Device("192.168.1.20:32100", "Android fixture", "adb-first-phone")
        app._release_saved_device()
        self.assertIsNone(app.current)
        self.assertEqual(app.selected_saved_guid, "adb-first-phone")
        self.assertEqual(get_profile(app.saved, app.selected_saved_guid)["side"], "left")

    def test_usb_switch_refuses_to_pick_first_of_multiple_phones(self):
        app = App.__new__(App)
        app.cancel = threading.Event()
        app.status = Mock()
        app._start_adb = Mock()
        app._start_adb.return_value.connected_usb.return_value = ["demo-usb-1", "demo-usb-2"]
        app._submit = Mock()
        app.bridge_usb_wifi()
        work, _ = app._submit.call_args.args
        with self.assertRaises(RuntimeError):
            work()
        app._start_adb.return_value.bridge_usb_to_wifi.assert_not_called()
