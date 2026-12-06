"""Windows drop shelf and selection overlay for on-demand phone actions."""

import ctypes as c
from ctypes import wintypes as w
import tkinter as tk
from tkinter import filedialog, ttk

from .win_input import list_monitors, resolve_portal_monitor
from .win_window import u

shell = c.WinDLL("shell32")
comctl = c.WinDLL("comctl32")
SUBCLASS = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM, c.c_size_t, c.c_size_t)
comctl.SetWindowSubclass.argtypes = (w.HWND, SUBCLASS, c.c_size_t, c.c_size_t)
comctl.RemoveWindowSubclass.argtypes = (w.HWND, SUBCLASS, c.c_size_t)
comctl.DefSubclassProc.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
comctl.DefSubclassProc.restype = c.c_ssize_t
shell.DragAcceptFiles.argtypes = (w.HWND, w.BOOL)
shell.DragQueryFileW.argtypes = (w.HANDLE, w.UINT, w.LPWSTR, w.UINT)
shell.DragQueryFileW.restype = w.UINT
shell.DragFinish.argtypes = (w.HANDLE,)
u.SetWindowPos.argtypes = (w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT)


def _position(window, x, y, width, height):
    window.update_idletasks()
    u.GetParent.argtypes = (w.HWND,)
    u.GetParent.restype = w.HWND
    hwnd = u.GetParent(window.winfo_id()) or window.winfo_id()
    u.SetWindowPos(hwnd, w.HWND(-1), x, y, width, height, 0x0010)
    return hwnd


class DropShelf:
    def __init__(self, app):
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.title("Kệ trao đổi hai chiều · VietDesk")
        self.window.wm_attributes("-topmost", True)
        body = ttk.Frame(self.window, padding=10)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="PC → Điện thoại: Dán liên kết hoặc kéo thả tệp vào kệ").pack(anchor="w")
        self.link = ttk.Entry(body, width=42)
        self.link.pack(fill="x", pady=6)
        self.link.bind("<Return>", self._open)
        row_out = ttk.Frame(body)
        row_out.pack(fill="x")
        ttk.Button(row_out, text="Mở link", command=self._open).pack(side="left")
        ttk.Button(row_out, text="Chọn tệp", command=self._choose).pack(side="left", padx=4)
        if hasattr(app, "send_clipboard_image"):
            ttk.Button(row_out, text="Đẩy ảnh Clipboard", command=app.send_clipboard_image).pack(side="left", padx=(0, 4))
        ttk.Button(row_out, text="Khoanh VietQR", command=app.select_vietqr).pack(side="left")
        if hasattr(app, "pull_latest_photo") or hasattr(app, "pull_latest_download"):
            ttk.Separator(body, orient="horizontal").pack(fill="x", pady=8)
            ttk.Label(body, text="Điện thoại → PC: Lấy nhanh mục vừa chụp / vừa tải").pack(anchor="w")
            row_in = ttk.Frame(body)
            row_in.pack(fill="x", pady=(4, 0))
            if hasattr(app, "pull_latest_photo"):
                ttk.Button(row_in, text="Lấy ảnh mới nhất", command=app.pull_latest_photo).pack(side="left")
            if hasattr(app, "pull_latest_download"):
                ttk.Button(row_in, text="Lấy tệp Download mới", command=app.pull_latest_download).pack(side="left", padx=4)
        self.window.update_idletasks()
        width, height = self.window.winfo_reqwidth() + 20, self.window.winfo_reqheight() + 40
        side = app.side.get()
        monitor, _ = resolve_portal_monitor(list_monitors(), app.monitor_device, side)
        if monitor:
            x = monitor.left + 12 if side == "left" else monitor.right - width - 12
            y = monitor.top + round((monitor.bottom - monitor.top) * app.portal_top.get() / 100)
        else:
            x, y = self.window.winfo_rootx(), self.window.winfo_rooty()
        self.hwnd = _position(self.window, x, y, width, height)
        self.callback = SUBCLASS(self._message)
        self.accepts_drop = bool(comctl.SetWindowSubclass(self.hwnd, self.callback, 1, 0))
        if self.accepts_drop:
            shell.DragAcceptFiles(self.hwnd, True)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

    def _open(self, _event=None):
        self.app.open_link(self.link.get().strip())

    def _choose(self):
        source = filedialog.askopenfilename(parent=self.window)
        if source:
            self.app.send_file(source)

    def _message(self, hwnd, message, wparam, lparam, subclass_id, data):
        if message == 0x0233:
            try:
                if shell.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0) == 1:
                    length = shell.DragQueryFileW(wparam, 0, None, 0)
                    name = c.create_unicode_buffer(length + 1)
                    if shell.DragQueryFileW(wparam, 0, name, len(name)):
                        self.app.root.after_idle(self.app.send_file, name.value)
                else:
                    self.app.root.after_idle(self.app.status.set, "Hãy thả từng tệp một.")
            finally:
                shell.DragFinish(wparam)
            return 0
        return comctl.DefSubclassProc(hwnd, message, wparam, lparam)

    def close(self):
        if self.accepts_drop:
            shell.DragAcceptFiles(self.hwnd, False)
            comctl.RemoveWindowSubclass(self.hwnd, self.callback, 1)
        self.app.shelf = None
        self.window.destroy()


def select_region(root, finished):
    cursor = w.POINT()
    u.GetCursorPos(c.byref(cursor))
    monitors = list_monitors()
    if not monitors:
        finished(None)
        return
    mon = next((m for m in monitors if m.left <= cursor.x < m.right and m.top <= cursor.y < m.bottom), monitors[0])
    overlay = tk.Toplevel(root)
    overlay.overrideredirect(True)
    overlay.wm_attributes("-alpha", 0.35)
    canvas = tk.Canvas(overlay, background="black", cursor="crosshair", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    _position(overlay, mon.left, mon.top, mon.right - mon.left, mon.bottom - mon.top)
    canvas.create_text(20, 20, anchor="nw", text="Kéo quanh mã VietQR · Esc để hủy", fill="white")
    start = None

    def begin(event):
        nonlocal start
        start = event.x, event.y

    def drag(event):
        if start:
            canvas.delete("selection")
            canvas.create_rectangle(*start, event.x, event.y, outline="white", width=3, tags="selection")

    def end(event=None):
        bounds = None
        if event is not None and start:
            x, y = min(start[0], event.x), min(start[1], event.y)
            width, height = abs(start[0] - event.x), abs(start[1] - event.y)
            if width >= 12 and height >= 12:
                bounds = (mon.left + x, mon.top + y, width, height)
        overlay.destroy()
        root.after(130, finished, bounds)

    canvas.bind("<Button-1>", begin)
    canvas.bind("<B1-Motion>", drag)
    canvas.bind("<ButtonRelease-1>", end)
    overlay.bind("<Escape>", lambda _: end())
    overlay.grab_set()
    overlay.focus_force()
