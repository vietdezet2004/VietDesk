"""A hidden top-level Win32 window owned by the caller's message loop."""

import ctypes as c
from ctypes import wintypes as w
from uuid import uuid4

from .win_clipboard import WNDCLASSW, WNDPROC, k, u

u.UnregisterClassW.argtypes = (w.LPCWSTR, w.HINSTANCE)


class HiddenWindow:
    def __init__(self, callback):
        self.name = "VietDesk_" + uuid4().hex
        self.instance = k.GetModuleHandleW(None)
        self.proc = WNDPROC(callback)
        kind = WNDCLASSW()
        kind.lpfnWndProc = self.proc
        kind.hInstance = self.instance
        kind.lpszClassName = self.name
        if not u.RegisterClassW(c.byref(kind)):
            raise c.WinError(c.get_last_error())
        self.handle = u.CreateWindowExW(0, self.name, "VietDesk", 0, 0, 0, 0, 0,
                                       None, None, self.instance, None)
        if not self.handle:
            error = c.WinError(c.get_last_error())
            u.UnregisterClassW(self.name, self.instance)
            raise error

    def close(self):
        if self.handle:
            u.DestroyWindow(self.handle)
            u.UnregisterClassW(self.name, self.instance)
            self.handle = None
