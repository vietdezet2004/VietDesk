"""Small Windows overlays that never activate or catch mouse clicks."""

import ctypes as c
from ctypes import wintypes as w
import tkinter as tk

from . import theme
from .gestures import PORTAL_SPAN
from .win_input import list_monitors, monitor_area, resolve_portal_monitor, u


u.GetAncestor.argtypes = (w.HWND, w.UINT)
u.GetAncestor.restype = w.HWND
u.GetWindowLongPtrW.argtypes = (w.HWND, c.c_int)
u.GetWindowLongPtrW.restype = c.c_ssize_t
u.SetWindowLongPtrW.argtypes = (w.HWND, c.c_int, c.c_ssize_t)
u.SetWindowLongPtrW.restype = c.c_ssize_t
u.SetWindowPos.argtypes = (w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT)
u.SetLayeredWindowAttributes.argtypes = (w.HWND, w.DWORD, w.BYTE, w.DWORD)
u.GetPhysicalCursorPos.argtypes = (c.POINTER(w.POINT),)


class WindowsHud:
    COLORS = {
        "ready": theme.ACCENT,
        "android": theme.ACCENT_HOVER,
        "locked": theme.MUTED,
        "paused": theme.MUTED,
        "test": theme.ACCENT,
        "test_hit": theme.TEXT,
        "lost": theme.DANGER,
    }

    def __init__(self, root):
        self.root = root
        self.bar = self._window()
        self.pill = self._window()
        self.label = tk.Label(self.pill, background=theme.SURFACE, foreground=theme.TEXT,
                              padx=12, pady=6, font=("TkDefaultFont", 9, "bold"))
        self.label.pack()
        self.hide_timer = None
        self.laser = None
        self.laser_timer = None

    def _window(self):
        window = tk.Toplevel(self.root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        return window

    def _native_show(self, window, x, y, width, height):
        window.update_idletasks()
        child = window.winfo_id()
        hwnd = u.GetAncestor(child, 2) or child
        extended = u.GetWindowLongPtrW(hwnd, -20)
        # Layered + transparent + no-activate + tool window.
        u.SetWindowLongPtrW(hwnd, -20, extended | 0x00080020 | 0x08000080)
        u.SetLayeredWindowAttributes(hwnd, 0, 235, 2)
        if window.state() == "withdrawn":
            window.deiconify()
        u.SetWindowPos(hwnd, w.HWND(-1), x, y, width, height, 0x0010 | 0x0040)

    def show(self, state, side, top, message="", monitor_device=""):
        previous = u.SetThreadDpiAwarenessContext(c.c_void_p(-4))
        try:
            chosen, status = resolve_portal_monitor(list_monitors(), monitor_device, side)
            if chosen is not None:
                left, m_top, right, bottom = chosen.left, chosen.top, chosen.right, chosen.bottom
            else:
                if status == "missing":
                    self._native_hide(self.bar)
                point = w.POINT()
                if not u.GetPhysicalCursorPos(c.byref(point)):
                    return
                area = monitor_area(point.x, point.y)
                if area is None:
                    return
                left, m_top, right, bottom = area.left, area.top, area.right, area.bottom

            height = bottom - m_top
            color = self.COLORS.get(state, theme.ACCENT)
            if status != "missing":
                self.bar.configure(background=color)
                bar_w = 5 if state in ("test", "test_hit") else 3
                x = left if side == "left" else right - bar_w
                self._native_show(self.bar, x, m_top + round(height * top), bar_w, round(height * PORTAL_SPAN))
            if self.hide_timer:
                self.root.after_cancel(self.hide_timer)
                self.hide_timer = None
            if message:
                self.label.configure(text=message, highlightthickness=1, highlightbackground=color)
                self.pill.update_idletasks()
                width = min(self.label.winfo_reqwidth(), right - left - 16)
                self._native_show(self.pill, left + (right - left - width) // 2,
                                  bottom - 86, width, self.label.winfo_reqheight())
            if state not in ("android", "test"):
                self.hide_timer = self.root.after(1600, self.close if state == "lost" else self._hide_pill)
        finally:
            if previous:
                u.SetThreadDpiAwarenessContext(previous)

    def _native_hide(self, window):
        hwnd = u.GetAncestor(window.winfo_id(), 2) or window.winfo_id()
        u.ShowWindow(hwnd, 0)

    def _hide_pill(self):
        self.hide_timer = None
        self._native_hide(self.pill)

    def show_laser(self, x, y):
        if self.laser is None:
            self.laser = self._window()
            self.laser.configure(background=theme.DANGER)
        if self.laser_timer:
            self.root.after_cancel(self.laser_timer)
        self._native_show(self.laser, x, y, 12, 12)
        hwnd = u.GetAncestor(self.laser.winfo_id(), 2) or self.laser.winfo_id()
        import ctypes.wintypes as types

        gdi = c.WinDLL("gdi32")
        gdi.CreateEllipticRgn.restype = types.HRGN
        gdi.DeleteObject.argtypes = (types.HGDIOBJ,)
        u.SetWindowRgn.argtypes = (types.HWND, types.HRGN, types.BOOL)
        region = gdi.CreateEllipticRgn(0, 0, 12, 12)
        if region and not u.SetWindowRgn(hwnd, region, True):
            gdi.DeleteObject(region)
        self.laser_timer = self.root.after(350, self.hide_laser)

    def hide_laser(self):
        if self.laser_timer:
            self.root.after_cancel(self.laser_timer)
            self.laser_timer = None
        if self.laser:
            self._native_hide(self.laser)

    def close(self):
        if self.hide_timer:
            self.root.after_cancel(self.hide_timer)
            self.hide_timer = None
        self._native_hide(self.pill)
        self._native_hide(self.bar)
