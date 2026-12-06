import struct
import unittest

from vietdesk import protocol
from vietdesk.gestures import Portal, Shake, inside_portal
from vietdesk.session import Session


class GestureTests(unittest.TestCase):
    def test_portal_ignores_top_and_bottom_corners(self):
        # Default portal: short quarter-height segment near the bottom (70%–95%).
        self.assertFalse(inside_portal(10, 0, 1080))
        self.assertFalse(inside_portal(520, 0, 1080))
        self.assertTrue(inside_portal(800, 0, 1080))
        self.assertTrue(inside_portal(1020, 0, 1080))
        self.assertFalse(inside_portal(1070, 0, 1080))
        self.assertTrue(inside_portal(-200, -1080, 0))
        # A custom start still yields a quarter-height span.
        self.assertTrue(inside_portal(520, 0, 1080, start=0.30))
        self.assertFalse(inside_portal(700, 0, 1080, start=0.30))

    def test_portal_requires_outward_movement_and_dwell(self):
        portal = Portal(start=0.30, delay=0.16)
        self.assertFalse(portal.update(True, False, 1))
        self.assertFalse(portal.update(True, True, 2))
        self.assertFalse(portal.update(True, False, 2.15))
        self.assertTrue(portal.update(True, False, 2.17))
        self.assertFalse(portal.update(True, True, 3))
        self.assertFalse(portal.update(False, False, 3.10))
        self.assertFalse(portal.update(True, False, 3.18))

    def test_shake_requires_short_alternating_strokes(self):
        gesture = Shake()
        for timestamp, dx in [(1.04, 38), (1.12, -42), (1.20, 40)]:
            self.assertFalse(gesture.move(dx, 1, timestamp))
        self.assertTrue(gesture.move(-39, 0, 1.29))
        for index in range(20):
            self.assertFalse(gesture.move(45, 0, 3 + 0.035 * index))
        gesture.reset()
        for index in range(20):
            self.assertFalse(gesture.move((-1)**index * 3, 12, 5 + 0.035 * index))


class AndroidActionsTests(unittest.TestCase):
    def test_navigation_releases_the_hid_usage(self):
        press, release = protocol.navigate("recent")[:6], protocol.navigate("recent")[6:]
        self.assertEqual(press, protocol.report(protocol.NAVIGATION, b"\x04"))
        self.assertEqual(release, protocol.report(protocol.NAVIGATION, b"\0"))

    def test_composed_vietnamese_set_then_paste_is_one_ordered_action(self):
        session = Session(None, "", None, None)
        session.paste_text("Mình đến rồi")
        name, data, _ = session.events.popleft()
        self.assertEqual(name, "clipboard_write")
        kind, sequence, paste, length = struct.unpack(">BQBI", data[:14])
        self.assertEqual((kind, sequence, paste), (9, 1, 0))
        self.assertEqual(data[14:14 + length].decode("utf-8"), "Mình đến rồi")
        self.assertEqual(data[14 + length:], protocol.keyboard({224, 25}) + protocol.keyboard(set()))
