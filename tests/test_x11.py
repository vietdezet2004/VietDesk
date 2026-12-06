import os
import queue
import threading
import time
import unittest


@unittest.skipUnless(os.environ.get("VIETDESK_TEST_X11") == "1", "Requires an isolated Xvfb display.")
class X11Smoke(unittest.TestCase):
    def test_enters_at_edge_and_releases_with_f12(self):
        from Xlib import X, XK, display
        from Xlib.ext import xtest
        from vietdesk.x11_input import X11Input

        class StubSession:
            closed = threading.Event()
            events = queue.Queue()

            def post(self, *event):
                self.events.put(event)

        session = StubSession()
        notices = queue.Queue()
        client = display.Display()
        root = client.screen().root
        screen = root.get_geometry()
        root.warp_pointer(screen.width // 2, screen.height // 2)
        client.sync()
        capture = X11Input(session, "right", lambda *notice: notices.put(notice), portal_start=0.35)
        try:
            time.sleep(0.15)
            capture.suspend_for_preview(True)
            capture.switch()
            root.warp_pointer(screen.width - 1, screen.height // 2)
            client.sync()
            with self.assertRaises(queue.Empty):
                notices.get(timeout=0.3)
            capture.suspend_for_preview(False)
            root.warp_pointer(screen.width // 2, screen.height // 2)
            client.sync()
            time.sleep(0.1)
            root.warp_pointer(screen.width - 1, screen.height // 2)
            client.sync()
            self.assertEqual(notices.get(timeout=3), ("capture", True))
            key = client.keysym_to_keycode(XK.string_to_keysym("F12"))
            xtest.fake_input(client, X.KeyPress, key)
            client.sync()
            self.assertEqual(notices.get(timeout=3), ("capture", False))
            xtest.fake_input(client, X.KeyRelease, key)
            client.sync()
            queued = list(session.events.queue)
            self.assertIn(("release",), queued)
        finally:
            capture.close()
            capture.worker.join(timeout=2)
            client.close()
