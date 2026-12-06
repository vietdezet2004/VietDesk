"""Ubuntu Xorg input capture. Wayland does not use global X11 grabs."""

import select
import threading
import time
from Xlib import X, display

from .keys import SCAN, EVDEV_EXTENDED
from .gestures import PORTAL_START, Portal, Shake, inside_portal


class X11Input:
    SHORTCUTS = {65: "compose", 66: "send_clipboard", 67: "get_clipboard", 69: "return"}

    def __init__(self, session, side, notify, portal_start=PORTAL_START, portal_delay=0.16,
                 monitor_device="", locked=False, test_mode=False):
        self.session, self.side, self.notify = session, side, notify
        self.monitor_device = monitor_device
        self.locked = bool(locked)
        self.test_mode = bool(test_mode)
        self.active = False
        self.halt = threading.Event()
        self.toggle = threading.Event()
        self.block_portal = threading.Event()
        self.preview_open = threading.Event()
        self.buttons = 0
        self.portal = Portal(portal_start, portal_delay)
        self.shake = Shake()
        self.rearm_at = 0
        self.swallowed = set()
        self.worker = threading.Thread(target=self._run, daemon=True, name="vietdesk-x11-input")
        self.worker.start()

    def close(self):
        self.halt.set()

    def switch(self):
        self.toggle.set()

    def set_session(self, session):
        self.session = session

    def suspend_for_preview(self, suspended):
        if suspended:
            self.preview_open.set()
        else:
            self.preview_open.clear()
        self.portal.since = None

    def configure(self, side, portal_start, portal_delay, monitor_device=""):
        self.side = side
        self.portal.start = portal_start
        self.portal.delay = portal_delay
        self.monitor_device = monitor_device
        self.portal.since = None

    def set_locked(self, locked):
        self.locked = bool(locked)
        self.portal.since = None
        if self.locked and self.active:
            self.toggle.set()

    def set_test_mode(self, enabled):
        self.test_mode = bool(enabled)
        self.portal.since = None
        if self.test_mode and self.active:
            self.toggle.set()

    def _enter(self, pointer):
        if self.preview_open.is_set():
            return
        if pointer.mask & (X.ShiftMask | X.ControlMask | X.Mod1Mask | X.Mod4Mask |
                           X.Button1Mask | X.Button2Mask | X.Button3Mask):
            return
        grabbed = self.root.grab_pointer(False, X.ButtonPressMask | X.ButtonReleaseMask | X.PointerMotionMask,
                                        X.GrabModeAsync, X.GrabModeAsync, X.NONE, X.NONE, X.CurrentTime)
        if grabbed != X.GrabSuccess:
            return
        grabbed = self.root.grab_keyboard(False, X.GrabModeAsync, X.GrabModeAsync, X.CurrentTime)
        if grabbed != X.GrabSuccess:
            self.display.ungrab_pointer(X.CurrentTime)
            self.display.flush()
            return
        self.original = pointer.root_x, pointer.root_y
        geometry = self.root.get_geometry()
        step = min(180, max(32, geometry.width // 8))
        x = pointer.root_x + step if pointer.root_x < geometry.width // 2 else pointer.root_x - step
        self.root.warp_pointer(x, pointer.root_y)
        point = self.root.query_pointer()
        self.anchor = point.root_x, point.root_y
        self.last_position = self.anchor
        self.active = True
        self.buttons = 0
        self.shake.reset()
        self.swallowed.clear()
        self.notify("capture", True)

    def _exit(self):
        if not self.active:
            return
        self.active = False
        self.rearm_at = time.monotonic() + 0.28
        self.portal.since = None
        self.session.post("release")
        self.display.ungrab_keyboard(X.CurrentTime)
        self.display.ungrab_pointer(X.CurrentTime)
        x, y = self.original
        self.root.warp_pointer(x + (20 if self.side == "left" else -20), y)
        self.display.flush()
        self.last_x = None
        self.notify("capture", False)

    def _run(self):
        self.last_x = None
        self.display = None
        try:
            self.display = display.Display()
            self.root = self.display.screen().root
            self.geometry = self.root.get_geometry()
            next_geometry = 0
            while not self.halt.is_set() and not self.session.closed.is_set():
                switch = self.toggle.is_set()
                if switch:
                    self.toggle.clear()
                if self.active:
                    if switch or self.preview_open.is_set():
                        self._exit()
                        continue
                    while self.active and self.display.pending_events():
                        self._event(self.display.next_event())
                    if self.active and self.last_position != self.anchor:
                        self.root.warp_pointer(*self.anchor)
                        self.display.flush()
                        self.last_position = self.anchor
                    select.select([self.display.fileno()], [], [], 0.02)
                else:
                    if time.monotonic() >= next_geometry:
                        self.geometry = self.root.get_geometry()
                        next_geometry = time.monotonic() + 1
                    point = self.root.query_pointer()
                    x = point.root_x
                    at_edge = x <= 1 if self.side == "left" else x >= self.geometry.width - 2
                    outward = self.last_x is not None and (x < self.last_x if self.side == "left" else x > self.last_x)
                    self.last_x = x
                    now = time.monotonic()
                    eligible = (
                        not self.locked
                        and not self.test_mode
                        and not self.block_portal.is_set()
                        and not self.preview_open.is_set()
                        and now >= self.rearm_at
                        and at_edge
                        and inside_portal(point.root_y, 0, self.geometry.height, self.portal.start)
                    )
                    if (switch or self.portal.update(eligible, outward, now)) and point.same_screen:
                        self._enter(point)
                    self.halt.wait(0.02)
        except (OSError, display.error.DisplayError):
            self.notify("input_error", "Không truy cập được phiên Xorg.")
        finally:
            if self.display:
                try:
                    self._exit()
                finally:
                    self.display.close()

    def _shortcut(self, command):
        if command in ("return", "compose"):
            if command == "compose":
                self.block_portal.set()
            self._exit()
        if command != "return":
            self.notify(command, None)

    def _event(self, event):
        if event.type == X.MotionNotify:
            dx, dy = event.root_x - self.last_position[0], event.root_y - self.last_position[1]
            self.last_position = event.root_x, event.root_y
            if dx or dy:
                if not self.buttons and self.shake.move(dx, dy):
                    self._exit()
                else:
                    self.session.post("move", dx, dy)
        elif event.type in (X.KeyPress, X.KeyRelease):
            usage = EVDEV_EXTENDED.get(event.detail - 8, SCAN.get(event.detail - 8))
            pressed = event.type == X.KeyPress
            if usage in self.swallowed:
                if not pressed:
                    self.swallowed.discard(usage)
                return
            shortcut = self.SHORTCUTS.get(usage)
            mods = X.ControlMask | X.Mod1Mask
            if usage in (6, 25) and event.state & mods == mods:
                shortcut = "get_clipboard" if usage == 6 else "send_clipboard"
            if shortcut and pressed:
                self.swallowed.add(usage)
                self._shortcut(shortcut)
            elif usage:
                self.session.post("key", usage, pressed)
        elif event.type in (X.ButtonPress, X.ButtonRelease):
            down = event.type == X.ButtonPress
            if event.detail in (4, 5) and down:
                self.session.post("wheel", 1 if event.detail == 4 else -1)
            elif event.detail in (1, 3):
                mask = (1, 4, 2)[event.detail - 1]
                self.buttons = self.buttons | mask if down else self.buttons & ~mask
                self.shake.reset()
                self.session.post("button", mask, down)
            elif event.detail in (2, 8, 9) and down and not self.buttons:
                self.session.post("navigation", {2: "home", 8: "back", 9: "recent"}[event.detail])
