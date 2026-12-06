"""Windows capture in a message-loop thread, with no socket I/O in hooks."""

import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass
import threading
import time

from .keys import SCAN, EXTENDED
from .gestures import PORTAL_DELAY, PORTAL_START, Portal, Shake, inside_portal

u = c.WinDLL("user32", use_last_error=True)
k = c.WinDLL("kernel32", use_last_error=True)
LRESULT = c.c_ssize_t
HOOK = c.WINFUNCTYPE(LRESULT, c.c_int, w.WPARAM, w.LPARAM)
MONITORENUMPROC = c.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, c.POINTER(w.RECT), w.LPARAM)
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
u.EnumDisplayMonitors.argtypes = (w.HDC, c.POINTER(w.RECT), MONITORENUMPROC, w.LPARAM)
u.EnumDisplayMonitors.restype = w.BOOL
u.SetTimer.argtypes = (w.HWND, c.c_size_t, w.UINT, c.c_void_p)
u.SetTimer.restype = c.c_size_t
u.KillTimer.argtypes = (w.HWND, c.c_size_t)
k.GetModuleHandleW.argtypes = (w.LPCWSTR,)
k.GetModuleHandleW.restype = w.HMODULE

WM_APP_SWITCH = 0x8001
WM_APP_RECONFIG = 0x8002


class MouseEvent(c.Structure):
    _fields_ = [("point", w.POINT), ("data", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class KeyEvent(c.Structure):
    _fields_ = [("vk", w.DWORD), ("scan", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class MonitorInfoEx(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("area", w.RECT),
        ("work", w.RECT),
        ("flags", w.DWORD),
        ("device", w.WCHAR * 32),
    ]


u.GetMonitorInfoW.argtypes = (w.HANDLE, c.POINTER(MonitorInfoEx))


@dataclass(frozen=True)
class MonitorDescriptor:
    device: str
    label: str
    left: int
    top: int
    right: int
    bottom: int
    primary: bool


def monitor_area(x, y):
    info = MonitorInfoEx(size=c.sizeof(MonitorInfoEx))
    if u.GetMonitorInfoW(u.MonitorFromPoint(w.POINT(x, y), 2), c.byref(info)):
        return info.area
    return None


def list_monitors():
    """Enumerate active Windows monitors in Per-Monitor DPI v2 physical coordinates."""
    previous = u.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    raw_items = []

    def callback(hmonitor, _hdc, _lprect, _lparam):
        info = MonitorInfoEx(size=c.sizeof(MonitorInfoEx))
        if u.GetMonitorInfoW(hmonitor, c.byref(info)):
            raw_items.append((
                info.device,
                info.area.left,
                info.area.top,
                info.area.right,
                info.area.bottom,
                bool(info.flags & 1),
            ))
        return True

    proc = MONITORENUMPROC(callback)
    try:
        u.EnumDisplayMonitors(None, None, proc, 0)
    finally:
        if previous:
            u.SetThreadDpiAwarenessContext(previous)

    raw_items.sort(key=lambda item: (not item[5], item[1], item[2]))
    result = []
    for index, (device, left, top, right, bottom, primary) in enumerate(raw_items, start=1):
        role = "Chính" if primary else "Phụ"
        label = f"Màn hình {index} ({role} · {right - left}×{bottom - top})"
        result.append(MonitorDescriptor(device, label, left, top, right, bottom, primary))
    return result


def resolve_portal_monitor(monitors, monitor_device="", side="right"):
    """Select the configured monitor or report 'missing' when an external monitor was unplugged."""
    if not monitors:
        return None, "none"
    if monitor_device:
        for item in monitors:
            if item.device == monitor_device:
                return item, "ok"
        return None, "missing"
    if side == "left":
        chosen = min(monitors, key=lambda m: (m.left, not m.primary))
    else:
        chosen = max(monitors, key=lambda m: (m.right, m.primary))
    return chosen, "ok"


class WindowsInput:
    SHORTCUTS = {0x77: "compose", 0x78: "send_clipboard", 0x79: "get_clipboard", 0x7B: "return"}

    def __init__(self, session, side, notify, portal_start=PORTAL_START, portal_delay=PORTAL_DELAY,
                 monitor_device="", locked=False, test_mode=False):
        self._cfg_lock = threading.Lock()
        self.session = session
        self.side = side
        self.notify = notify
        self.monitor_device = monitor_device or ""
        self.locked = bool(locked)
        self.test_mode = bool(test_mode)
        self.active = False
        self.last_x = None
        self.anchor = None
        self.original = None
        self.target_monitor = None
        self.monitor_status = "ok"
        self.refresh_at = 0
        self.thread_id = None
        self.swallowed = set()
        self.modifiers = set()
        self.buttons = 0
        self.shake = Shake()
        self.portal = Portal(portal_start, portal_delay)
        self.portal_timer = 0
        self.rearm_at = 0
        self.last_probe_notice = (None, 0.0)
        self.wheel = 0
        self.stop_requested = threading.Event()
        self.block_portal = threading.Event()
        self.preview_open = threading.Event()
        self.worker = threading.Thread(target=self._run, daemon=True, name="vietdesk-win-input")
        self.worker.start()

    def close(self):
        self.stop_requested.set()
        if self.thread_id:
            u.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)

    def switch(self):
        if self.thread_id:
            u.PostThreadMessageW(self.thread_id, WM_APP_SWITCH, 0, 0)

    def set_session(self, session):
        with self._cfg_lock:
            self.session = session
        if self.thread_id:
            u.PostThreadMessageW(self.thread_id, WM_APP_RECONFIG, 0, 0)

    def suspend_for_preview(self, suspended):
        if suspended:
            self.preview_open.set()
        else:
            self.preview_open.clear()
        if self.thread_id:
            u.PostThreadMessageW(self.thread_id, WM_APP_RECONFIG, 0, 0)

    def configure(self, side, portal_start, portal_delay, monitor_device=""):
        with self._cfg_lock:
            self.side = side
            self.portal.start = portal_start
            self.portal.delay = portal_delay
            self.monitor_device = monitor_device or ""
            self.portal.since = None
        if self.thread_id:
            u.PostThreadMessageW(self.thread_id, WM_APP_RECONFIG, 0, 0)

    def set_locked(self, locked):
        with self._cfg_lock:
            self.locked = bool(locked)
            self.portal.since = None
        if self.thread_id:
            u.PostThreadMessageW(self.thread_id, WM_APP_RECONFIG, 0, 0)

    def set_test_mode(self, enabled):
        with self._cfg_lock:
            self.test_mode = bool(enabled)
            self.portal.since = None
            self.last_probe_notice = (None, 0.0)
        if self.thread_id:
            u.PostThreadMessageW(self.thread_id, WM_APP_RECONFIG, 0, 0)

    def _refresh_monitors(self, now):
        with self._cfg_lock:
            wanted = self.monitor_device
            side = self.side
        chosen, status = resolve_portal_monitor(list_monitors(), wanted, side)
        prev = self.monitor_status
        self.target_monitor = chosen
        self.monitor_status = status
        self.refresh_at = now + 1.0
        if status != prev:
            if status == "missing":
                if self.active:
                    self._exit()
                self.notify("monitor_state", "missing")
            elif prev == "missing" and status == "ok":
                self.notify("monitor_state", "restored")

    def _session_ready(self):
        session = self.session
        return session is not None and not session.closed.is_set()

    def _dragging_or_modified(self):
        return any(u.GetAsyncKeyState(vk) & 0x8000 for vk in (1, 2, 4, 16, 17, 18, 91, 92))

    def _enter(self, x, y):
        if self.test_mode or self.locked or self.preview_open.is_set() or self.monitor_status != "ok":
            return
        if not self._session_ready() or self._dragging_or_modified():
            return
        self.original = x, y
        mon = self.target_monitor
        if mon is not None:
            m_width = mon.right - mon.left
            inset = min(180, max(32, m_width // 8))
            anchor_x = x - inset if x > mon.left + m_width // 2 else x + inset
        else:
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
        if self.session is not None:
            self.session.post("release")
        if self.original:
            x, y = self.original
            x += 20 if self.side == "left" else -20
            u.SetCursorPos(x, y)
        self.last_x = None
        self.notify("capture", False)

    def _edge_zone(self, x, y):
        """Classify cursor position at target monitor edge: 'portal', 'corner', or None."""
        mon = self.target_monitor
        if mon is None or not (mon.top <= y < mon.bottom):
            return None
        at_edge = (mon.left <= x <= mon.left + 2) if self.side == "left" else (mon.right - 3 <= x <= mon.right)
        if not at_edge:
            return None
        if inside_portal(y, mon.top, mon.bottom, self.portal.start):
            return "portal"
        return "corner"

    def _emit_probe(self, kind, now):
        prev_kind, prev_at = self.last_probe_notice
        cooldown = 0.55 if kind == "triggered" else 0.85
        if kind == prev_kind and now - prev_at < cooldown:
            return
        self.last_probe_notice = (kind, now)
        self.notify("portal_probe", kind)

    def _portal_tick(self):
        point = w.POINT()
        now = time.monotonic()
        if self.active or self.preview_open.is_set() or self.block_portal.is_set() or not u.GetCursorPos(c.byref(point)):
            self.portal.since = None
            return
        if not self.test_mode and (self.locked or not self._session_ready()):
            self.portal.since = None
            return
        if self._dragging_or_modified():
            self.portal.since = None
            return
        zone = self._edge_zone(point.x, point.y)
        if self.portal.update(zone == "portal", False, now):
            if self.test_mode:
                self.rearm_at = now + 0.45
                self._emit_probe("triggered", now)
            else:
                self._enter(point.x, point.y)
        elif self.portal.since is not None:
            remaining = self.portal.delay - (now - self.portal.since)
            self.portal_timer = u.SetTimer(None, 0, max(10, round(remaining * 1000) + 5), None)

    def _shortcut(self, command):
        if command in ("return", "compose", "select_vietqr"):
            if command in ("compose", "select_vietqr"):
                self.block_portal.set()
            self._exit()
        if command != "return":
            self.notify(command, None)

    def _mouse(self, code, message, ptr):
        if code < 0:
            return u.CallNextHookEx(None, code, message, ptr)
        ev = c.cast(ptr, c.POINTER(MouseEvent)).contents
        x, y = ev.point.x, ev.point.y
        if self.active and not self._session_ready():
            self._exit()
        if not self.active:
            if message == 0x0200 and not (ev.flags & 1):
                now = time.monotonic()
                if now >= self.refresh_at:
                    self._refresh_monitors(now)
                outward = self.last_x is not None and (x < self.last_x if self.side == "left" else x > self.last_x)
                self.last_x = x
                can_probe = self.test_mode or (not self.locked and self._session_ready())
                if (
                    can_probe
                    and self.monitor_status == "ok"
                    and now >= self.rearm_at
                    and not self.block_portal.is_set()
                    and not self.preview_open.is_set()
                ):
                    zone = self._edge_zone(x, y)
                    if zone == "portal" and self._dragging_or_modified():
                        zone = None
                    if self.test_mode and zone == "corner":
                        self._emit_probe("corner", now)
                    was_waiting = self.portal.since is not None
                    if self.portal.update(zone == "portal", outward, now):
                        if self.test_mode:
                            self.rearm_at = now + 0.45
                            self._emit_probe("triggered", now)
                        else:
                            self._enter(x, y)
                    if not was_waiting and self.portal.since is not None and not self.portal_timer:
                        self.portal_timer = u.SetTimer(None, 0, round(self.portal.delay * 1000) + 5, None)
                    if self.active:
                        return 1
                else:
                    self.portal.since = None
            elif message in (0x0201, 0x0204, 0x0207):
                self.portal.since = None
            return u.CallNextHookEx(None, code, message, ptr)
        if ev.flags & 1:
            return u.CallNextHookEx(None, code, message, ptr)
        session = self.session
        if session is None:
            self._exit()
            return u.CallNextHookEx(None, code, message, ptr)
        if message == 0x0200:
            dx, dy = x - self.anchor[0], y - self.anchor[1]
            if dx or dy:
                if not self.buttons and self.shake.move(dx, dy):
                    self._exit()
                else:
                    session.post("move", dx, dy)
        elif message == 0x020A:
            self.wheel += c.c_short(ev.data >> 16).value
            steps = int(self.wheel / 120)
            if steps:
                self.wheel -= steps * 120
                session.post("wheel", steps)
        elif message in (0x0201, 0x0202, 0x0204, 0x0205):
            mask = 1 << ((message - 0x0201) // 3)
            down = message in (0x0201, 0x0204)
            self.buttons = self.buttons | mask if down else self.buttons & ~mask
            self.shake.reset()
            session.post("button", mask, down)
        elif message == 0x0207 and not self.buttons:
            session.post("navigation", "home")
        elif message == 0x020B and not self.buttons:
            session.post("navigation", "back" if ev.data >> 16 == 1 else "recent")
        return 1

    def _keyboard(self, code, message, ptr):
        if code < 0:
            return u.CallNextHookEx(None, code, message, ptr)
        ev = c.cast(ptr, c.POINTER(KeyEvent)).contents
        if self.active and not self._session_ready():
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
        if self.active and down and ev.vk in (0x43, 0x44, 0x50, 0x51, 0x52, 0x53, 0x56) and (
            self.modifiers.intersection({224, 228}) and self.modifiers.intersection({226, 230})
        ):
            shortcut = {
                0x43: "get_clipboard",
                0x44: "pull_latest_photo",
                0x50: "send_clipboard_image",
                0x51: "select_vietqr",
                0x52: "toggle_record",
                0x53: "screenshot",
                0x56: "send_clipboard",
            }[ev.vk]
        if self.active and down and shortcut:
            self.swallowed.add(ev.vk)
            self._shortcut(shortcut)
            return 1
        if self.active:
            if usage and self.session is not None:
                self.session.post("key", usage, down)
            return 1
        return u.CallNextHookEx(None, code, message, ptr)

    def _apply_reconfig(self):
        self._refresh_monitors(time.monotonic())
        if self.preview_open.is_set():
            self.portal.since = None
        if self.active and (self.locked or self.test_mode or self.preview_open.is_set()
                            or self.monitor_status != "ok" or not self._session_ready()):
            self._exit()

    def _run(self):
        from .win_window import HiddenWindow

        u.SetThreadDpiAwarenessContext(c.c_void_p(-4))  # Per-monitor aware v2.
        msg = w.MSG()
        u.PeekMessageW(c.byref(msg), None, 0, 0, 0)
        self.thread_id = k.GetCurrentThreadId()
        self._refresh_monitors(time.monotonic())
        mouse, keyboard = HOOK(self._mouse), HOOK(self._keyboard)
        handle = k.GetModuleHandleW(None)
        hooks = [u.SetWindowsHookExW(14, mouse, handle, 0), u.SetWindowsHookExW(13, keyboard, handle, 0)]
        window = None
        try:
            if not all(hooks):
                self.notify("input_error", "Windows không cấp quyền nhận chuột hoặc bàn phím.")
                return
            def display_message(hwnd, message, wparam, lparam):
                if message in (0x007E, 0x0219):  # WM_DISPLAYCHANGE, WM_DEVICECHANGE
                    self.portal.since = None
                    previous = self.target_monitor
                    self._apply_reconfig()
                    if self.active and self.target_monitor != previous:
                        self._exit()
                    self.notify("display_change", None)
                return u.DefWindowProcW(hwnd, message, wparam, lparam)

            try:
                window = HiddenWindow(display_message)
            except OSError:
                # Cursor movement still checks the current monitor configuration.
                pass
            while not self.stop_requested.is_set() and u.GetMessageW(c.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0113 and msg.wParam == self.portal_timer:
                    u.KillTimer(None, self.portal_timer)
                    self.portal_timer = 0
                    self._portal_tick()
                elif msg.message == WM_APP_RECONFIG:
                    self._apply_reconfig()
                elif msg.message == WM_APP_SWITCH:
                    if self.active:
                        self._exit()
                    elif not self.test_mode and not self.locked:
                        self._refresh_monitors(time.monotonic())
                        point = w.POINT()
                        if u.GetCursorPos(c.byref(point)):
                            self._enter(point.x, point.y)
                u.TranslateMessage(c.byref(msg))
                u.DispatchMessageW(c.byref(msg))
        finally:
            if window:
                window.close()
            if self.portal_timer:
                u.KillTimer(None, self.portal_timer)
            self._exit()
            for hook in hooks:
                if hook:
                    u.UnhookWindowsHookEx(hook)
