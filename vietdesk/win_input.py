"""Windows capture in a message-loop thread, with no socket I/O in hooks."""

import ctypes as c
from ctypes import wintypes as w
import threading
import time

from .keys import SCAN, EXTENDED
from .gestures import PORTAL_DELAY, Portal, Shake, inside_portal

u = c.WinDLL("user32", use_last_error=True)
k = c.WinDLL("kernel32", use_last_error=True)
LRESULT = c.c_ssize_t
HOOK = c.WINFUNCTYPE(LRESULT, c.c_int, w.WPARAM, w.LPARAM)
u.SetWindowsHookExW.argtypes = (c.c_int, HOOK, w.HINSTANCE, w.DWORD)
u.SetWindowsHookExW.restype = w.HANDLE
u.CallNextHookEx.argtypes = (w.HANDLE, c.c_int, w.WPARAM, w.LPARAM)
u.CallNextHookEx.restype = LRESULT
u.UnhookWindowsHookEx.argtypes = (w.HANDLE,)
u.PostThreadMessageW.argtypes = (w.DWORD, w.UINT, w.WPARAM, w.LPARAM)
u.SetThreadDpiAwarenessContext.argtypes = (c.c_void_p,)
u.SetThreadDpiAwarenessContext.restype = c.c_void_p
u.MonitorFromPoint.argtypes = (w.POINT, w.DWORD)
u.MonitorFromPoint.restype = w.HANDLE
u.SetTimer.argtypes = (w.HWND, c.c_size_t, w.UINT, c.c_void_p)
u.SetTimer.restype = c.c_size_t
u.KillTimer.argtypes = (w.HWND, c.c_size_t)
k.GetModuleHandleW.argtypes = (w.LPCWSTR,)
k.GetModuleHandleW.restype = w.HMODULE


class MouseEvent(c.Structure):
    _fields_ = [("point", w.POINT), ("data", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class KeyEvent(c.Structure):
    _fields_ = [("vk", w.DWORD), ("scan", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class MonitorInfo(c.Structure):
    _fields_ = [("size", w.DWORD), ("area", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


u.GetMonitorInfoW.argtypes = (w.HANDLE, c.POINTER(MonitorInfo))


def monitor_area(x, y):
    info = MonitorInfo(size=c.sizeof(MonitorInfo))
    if u.GetMonitorInfoW(u.MonitorFromPoint(w.POINT(x, y), 2), c.byref(info)):
        return info.area
    return None


class WindowsInput:
    SHORTCUTS = {0x77: "compose", 0x78: "send_clipboard", 0x79: "get_clipboard", 0x7B: "return"}

    def __init__(self, session, side, notify, portal_start=0.30, portal_delay=PORTAL_DELAY):
        self.session, self.side, self.notify = session, side, notify
        self.active = False
        self.last_x = None
        self.anchor = None
        self.original = None
        self.bounds = (0, 0)
        self.refresh_at = 0
        self.thread_id = None
        self.swallowed = set()
        self.modifiers = set()
        self.buttons = 0
        self.shake = Shake()
        self.portal = Portal(portal_start, portal_delay)
        self.portal_timer = 0
        self.rearm_at = 0
        self.wheel = 0
        self.stop_requested = threading.Event()
        self.block_portal = threading.Event()
        self.worker = threading.Thread(target=self._run, daemon=True, name="vietdesk-win-input")
        self.worker.start()

    def close(self):
        self.stop_requested.set()
        if self.thread_id:
            u.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)

    def switch(self):
        if self.thread_id:
            u.PostThreadMessageW(self.thread_id, 0x8001, 0, 0)

    def _enter(self, x, y):
        if self.session.closed.is_set() or any(u.GetAsyncKeyState(vk) & 0x8000 for vk in (1, 2, 4, 16, 17, 18, 91, 92)):
            return
        self.original = x, y
        width = u.GetSystemMetrics(78)
        left = u.GetSystemMetrics(76)
        inset = min(180, max(32, width // 8))
        anchor_x = x - inset if x > left + width // 2 else x + inset
        if not u.SetCursorPos(anchor_x, y):
            return
        point = w.POINT()
        if not u.GetCursorPos(c.byref(point)):
            return
        self.anchor = point.x, point.y
        self.active = True
        self.buttons = 0
        self.modifiers.clear()
        self.shake.reset()
        self.wheel = 0
        self.notify("capture", True)

    def _exit(self):
        if not self.active:
            return
        self.active = False
        self.rearm_at = time.monotonic() + 0.28
        self.portal.since = None
        self.session.post("release")
        if self.original:
            x, y = self.original
            x += 20 if self.side == "left" else -20
            u.SetCursorPos(x, y)
        self.last_x = None
        self.notify("capture", False)

    def _at_portal(self, x, y):
        left, right = self.bounds
        at_edge = x <= left + 1 if self.side == "left" else x >= right - 1
        if not at_edge:
            return False
        area = monitor_area(x, y)
        return area is not None and inside_portal(y, area.top, area.bottom, self.portal.start)

    def _portal_tick(self):
        point = w.POINT()
        now = time.monotonic()
        if self.active or self.block_portal.is_set() or not u.GetCursorPos(c.byref(point)):
            self.portal.since = None
            return
        if self.portal.update(self._at_portal(point.x, point.y), False, now):
            self._enter(point.x, point.y)
        elif self.portal.since is not None:
            remaining = self.portal.delay - (now - self.portal.since)
            self.portal_timer = u.SetTimer(None, 0, max(10, round(remaining * 1000) + 5), None)

    def _shortcut(self, command):
        if command in ("return", "compose"):
            if command == "compose":
                self.block_portal.set()
            self._exit()
        if command != "return":
            self.notify(command, None)

    def _mouse(self, code, message, ptr):
        if code < 0:
            return u.CallNextHookEx(None, code, message, ptr)
        ev = c.cast(ptr, c.POINTER(MouseEvent)).contents
        x, y = ev.point.x, ev.point.y
        if self.active and self.session.closed.is_set():
            self._exit()
        if not self.active:
            if message == 0x0200 and not (ev.flags & 1):
                now = time.monotonic()
                if now >= self.refresh_at:
                    left = u.GetSystemMetrics(76)
                    self.bounds = left, left + u.GetSystemMetrics(78) - 1
                    self.refresh_at = now + 1
                outward = self.last_x is not None and (x < self.last_x if self.side == "left" else x > self.last_x)
                self.last_x = x
                if now >= self.rearm_at and not self.session.closed.is_set() and not self.block_portal.is_set():
                    was_waiting = self.portal.since is not None
                    if self.portal.update(self._at_portal(x, y), outward, now):
                        self._enter(x, y)
                    if not was_waiting and self.portal.since is not None and not self.portal_timer:
                        self.portal_timer = u.SetTimer(None, 0, round(self.portal.delay * 1000) + 5, None)
                    if self.active:
                        return 1
            elif message in (0x0201, 0x0204, 0x0207):
                self.portal.since = None
            return u.CallNextHookEx(None, code, message, ptr)
        if ev.flags & 1:
            return u.CallNextHookEx(None, code, message, ptr)
        if message == 0x0200:
            dx, dy = x - self.anchor[0], y - self.anchor[1]
            if dx or dy:
                if not self.buttons and self.shake.move(dx, dy):
                    self._exit()
                else:
                    self.session.post("move", dx, dy)
        elif message == 0x020A:
            self.wheel += c.c_short(ev.data >> 16).value
            steps = int(self.wheel / 120)
            if steps:
                self.wheel -= steps * 120
                self.session.post("wheel", steps)
        elif message in (0x0201, 0x0202, 0x0204, 0x0205):
            mask = 1 << ((message - 0x0201) // 3)
            down = message in (0x0201, 0x0204)
            self.buttons = self.buttons | mask if down else self.buttons & ~mask
            self.shake.reset()
            self.session.post("button", mask, down)
        elif message == 0x0207 and not self.buttons:
            self.session.post("navigation", "home")
        elif message == 0x020B and not self.buttons:
            self.session.post("navigation", "back" if ev.data >> 16 == 1 else "recent")
        return 1

    def _keyboard(self, code, message, ptr):
        if code < 0:
            return u.CallNextHookEx(None, code, message, ptr)
        ev = c.cast(ptr, c.POINTER(KeyEvent)).contents
        if self.active and self.session.closed.is_set():
            self._exit()
        if ev.flags & 16:
            return u.CallNextHookEx(None, code, message, ptr)
        down = not ev.flags & 128
        usage = (EXTENDED if ev.flags & 1 else SCAN).get(ev.scan)
        if self.active and usage in (224, 226, 228, 230):
            if down:
                self.modifiers.add(usage)
            else:
                self.modifiers.discard(usage)
        if ev.vk in self.swallowed:
            if not down:
                self.swallowed.discard(ev.vk)
            return 1
        shortcut = self.SHORTCUTS.get(ev.vk)
        if self.active and down and ev.vk in (0x43, 0x56) and (
            self.modifiers.intersection({224, 228}) and self.modifiers.intersection({226, 230})
        ):
            shortcut = "get_clipboard" if ev.vk == 0x43 else "send_clipboard"
        if self.active and down and shortcut:
            self.swallowed.add(ev.vk)
            self._shortcut(shortcut)
            return 1
        if self.active:
            if usage:
                self.session.post("key", usage, down)
            return 1
        return u.CallNextHookEx(None, code, message, ptr)

    def _run(self):
        u.SetThreadDpiAwarenessContext(c.c_void_p(-4))  # Per-monitor aware v2.
        msg = w.MSG()
        u.PeekMessageW(c.byref(msg), None, 0, 0, 0)
        self.thread_id = k.GetCurrentThreadId()
        mouse, keyboard = HOOK(self._mouse), HOOK(self._keyboard)
        handle = k.GetModuleHandleW(None)
        hooks = [u.SetWindowsHookExW(14, mouse, handle, 0), u.SetWindowsHookExW(13, keyboard, handle, 0)]
        try:
            if not all(hooks):
                self.notify("input_error", "Windows không cấp quyền nhận chuột hoặc bàn phím.")
                return
            while not self.stop_requested.is_set() and u.GetMessageW(c.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0113 and msg.wParam == self.portal_timer:
                    u.KillTimer(None, self.portal_timer)
                    self.portal_timer = 0
                    self._portal_tick()
                elif msg.message == 0x8001:
                    if self.active:
                        self._exit()
                    else:
                        point = w.POINT()
                        if u.GetCursorPos(c.byref(point)):
                            self._enter(point.x, point.y)
                u.TranslateMessage(c.byref(msg))
                u.DispatchMessageW(c.byref(msg))
        finally:
            if self.portal_timer:
                u.KillTimer(None, self.portal_timer)
            self._exit()
            for hook in hooks:
                if hook:
                    u.UnhookWindowsHookEx(hook)
