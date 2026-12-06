"""VietDesk's notification-area icon, owned by the Tk message loop."""

import ctypes as c
from ctypes import wintypes as w

from .win_window import HiddenWindow, u

WM_TRAY = 0x8040


class IconData(c.Structure):
    _fields_ = [
        ("size", w.DWORD), ("window", w.HWND), ("id", w.UINT), ("flags", w.UINT),
        ("message", w.UINT), ("icon", w.HICON), ("tip", w.WCHAR * 128),
        ("state", w.DWORD), ("state_mask", w.DWORD), ("info", w.WCHAR * 256),
        ("version", w.UINT), ("title", w.WCHAR * 64), ("info_flags", w.DWORD),
        ("guid", c.c_byte * 16), ("balloon", w.HICON),
    ]


shell = c.WinDLL("shell32", use_last_error=True)
shell.Shell_NotifyIconW.argtypes = (w.DWORD, c.POINTER(IconData))
shell.Shell_NotifyIconW.restype = w.BOOL
u.RegisterWindowMessageW.argtypes = (w.LPCWSTR,)
u.LoadIconW.argtypes = (w.HINSTANCE, c.c_void_p)
u.LoadIconW.restype = w.HICON
u.SetForegroundWindow.argtypes = (w.HWND,)
u.PostMessageW.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
u.CreatePopupMenu.restype = w.HMENU
u.DestroyMenu.argtypes = (w.HMENU,)
u.AppendMenuW.argtypes = (w.HMENU, w.UINT, c.c_size_t, w.LPCWSTR)
u.TrackPopupMenu.argtypes = (w.HMENU, w.UINT, c.c_int, c.c_int, c.c_int, w.HWND, c.c_void_p)
u.RegisterHotKey.argtypes = (w.HWND, c.c_int, w.UINT, w.UINT)
u.UnregisterHotKey.argtypes = (w.HWND, c.c_int)


class WindowsTray:
    def __init__(self, show, options, defer):
        self.show = show
        self.options = options
        self.defer = defer
        self.shortcuts = {}
        self.taskbar_created = u.RegisterWindowMessageW("TaskbarCreated")
        self.window = HiddenWindow(self._message)
        self.data = IconData(size=c.sizeof(IconData), window=self.window.handle,
                             id=1, flags=7, message=WM_TRAY, icon=u.LoadIconW(None, 32512), tip="VietDesk")
        if not shell.Shell_NotifyIconW(0, c.byref(self.data)):
            self.window.close()
            raise OSError("Windows không tạo được biểu tượng khay VietDesk.")

    def add_shortcut(self, key, callback):
        if u.RegisterHotKey(self.window.handle, key, 0x4003, key):  # Ctrl+Alt, no repeat.
            self.shortcuts[key] = callback

    def _message(self, hwnd, message, wparam, lparam):
        if message == 0x0312 and wparam in self.shortcuts:
            self.defer(self.shortcuts[wparam])
            return 0
        if message == WM_TRAY:
            if lparam == 0x0203:
                self.defer(self.show)
            elif lparam == 0x0205:
                self.defer(self._menu)
            return 0
        if message == self.taskbar_created and hasattr(self, "data"):
            if not shell.Shell_NotifyIconW(0, c.byref(self.data)):
                self.defer(self.show)
            return 0
        return u.DefWindowProcW(hwnd, message, wparam, lparam)

    def _menu(self):
        options = self.options()
        menu = u.CreatePopupMenu()
        if not menu:
            return
        hwnd = self.window.handle
        try:
            for index, (label, callback) in enumerate(options, 1):
                u.AppendMenuW(menu, 0 if callback else 3, index, label)
            cursor = w.POINT()
            if not u.GetCursorPos(c.byref(cursor)):
                return
            u.SetForegroundWindow(hwnd)
            selected = u.TrackPopupMenu(menu, 0x0102, cursor.x, cursor.y, 0, hwnd, None)
            u.PostMessageW(hwnd, 0, 0, 0)
        finally:
            u.DestroyMenu(menu)
        if selected and options[selected - 1][1]:
            self.defer(options[selected - 1][1])

    def update_tooltip(self, text):
        self.data.flags = 7
        self.data.tip = (text or "VietDesk")[:127]
        shell.Shell_NotifyIconW(1, c.byref(self.data))

    def notify_balloon(self, title, message):
        self.data.flags = 7 | 0x00000010
        self.data.title = (title or "VietDesk")[:63]
        self.data.info = (message or "")[:255]
        self.data.info_flags = 1
        try:
            shell.Shell_NotifyIconW(1, c.byref(self.data))
        finally:
            self.data.flags = 7
            self.data.title = ""
            self.data.info = ""
            self.data.info_flags = 0

    def close(self):
        for key in self.shortcuts:
            u.UnregisterHotKey(self.window.handle, key)
        shell.Shell_NotifyIconW(2, c.byref(self.data))
        self.window.close()
