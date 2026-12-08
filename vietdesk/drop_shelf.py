"""Windows drop shelf and selection overlay for on-demand phone actions."""

import ctypes as c
from ctypes import wintypes as w
from collections import deque
from base64 import b64encode
from datetime import datetime
import subprocess
from threading import Event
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
        self.file_picker = None
        self.batch = None
        self.batch_busy = False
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
        ttk.Button(row_out, text="Chọn tệp…", command=self._choose).pack(side="left", padx=4)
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
            ttk.Button(body, text="Chọn từ điện thoại…", command=self._pick_files).pack(anchor="w", pady=(6, 0))
        batch_row = ttk.Frame(body)
        batch_row.pack(fill="x", pady=(6, 0))
        self.batch_status = tk.StringVar(self.window)
        ttk.Label(batch_row, textvariable=self.batch_status, wraplength=230).pack(side="left", fill="x", expand=True)
        self.retry = ttk.Button(batch_row, text="Gửi tiếp / thử lại", command=self._retry, state="disabled")
        self.retry.pack(side="right")
        self.stop = ttk.Button(batch_row, text="Dừng", command=self.pause_batch, state="disabled")
        self.stop.pack(side="right")
        self.discard = ttk.Button(batch_row, text="Bỏ lô", command=self._discard_batch, state="disabled")
        self.discard.pack(side="right")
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
        paths = filedialog.askopenfilenames(parent=self.window)
        if paths:
            self._send(paths)

    def _identity(self):
        device = self.app.current
        if device and self.app.adb and (self.app.session or self.app.preview_process):
            return device.guid or device.serial
        return ""

    def _send(self, paths):
        if self.batch_busy or (self.batch and (self.batch.pending or self.batch.failed)):
            self.batch_status.set("Hoàn thành hoặc dừng lô tệp đang chờ trước.")
            return
        if len(paths) == 1:
            self.app.send_file(paths[0])
            return
        device = self._identity()
        if not device:
            self.batch_status.set("Kết nối điện thoại trước khi gửi tệp.")
            return
        self.batch = _FileBatch(device, self.app.current.model, paths)
        self.discard.configure(state="normal")
        self._next_file()

    def _next_file(self):
        batch = self.batch
        suffix = f"{batch.sent}/{batch.total} · {batch.model}"
        if batch.cancelled.is_set() or self._identity() != batch.device:
            self.batch_status.set(f"Đã dừng · {suffix}")
            self.stop.configure(state="disabled")
            self.retry.configure(state="normal" if batch.pending or batch.failed else "disabled")
            return
        if not batch.pending:
            self.batch_status.set(suffix + (f" · {len(batch.failed)} tệp lỗi" if batch.failed else " · Hoàn tất"))
            self.stop.configure(state="disabled")
            self.retry.configure(state="normal" if batch.failed else "disabled")
            return
        path = batch.pending.popleft()
        self.batch_busy = True
        self.batch_status.set(suffix)
        self.stop.configure(state="normal")
        self.retry.configure(state="disabled")
        self.discard.configure(state="disabled")

        def work(phone):
            try:
                return phone.push_batch_entry(path, batch.cancelled)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                return None

        def done(result):
            if self.batch is not batch:
                return
            self.batch_busy = False
            self.discard.configure(state="normal")
            if result:
                batch.sent += 1
            elif self._identity() != batch.device or result is False:
                batch.pending.appendleft(path)
            else:
                batch.failed.append(path)
            self._next_file()

        self.app.browse_phone_files(work, done)

    def pause_batch(self, discard=False):
        if self.batch:
            self.batch.cancelled.set()
            if discard:
                self.batch = None
                self.batch_busy = False
            elif not self.batch_busy:
                self._next_file()

    def _retry(self):
        batch = self.batch
        if not batch or self.batch_busy or self._identity() != batch.device:
            self.batch_status.set("Kết nối lại đúng điện thoại của lô tệp này.")
            return
        batch.pending.extend(batch.failed)
        batch.failed.clear()
        batch.cancelled.clear()
        self._next_file()

    def _discard_batch(self):
        if not self.batch_busy:
            self.pause_batch(discard=True)
            self.batch_status.set("")
            for button in (self.stop, self.retry, self.discard):
                button.configure(state="disabled")

    def _pick_files(self):
        if self.file_picker:
            self.file_picker.window.lift()
        else:
            self.file_picker = PhoneFiles(self)
            self.file_picker.load()

    def close_file_picker(self):
        if self.file_picker:
            self.file_picker.close()

    def _message(self, hwnd, message, wparam, lparam, subclass_id, data):
        if message == 0x0233:
            try:
                paths = []
                for index in range(shell.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)):
                    length = shell.DragQueryFileW(wparam, index, None, 0)
                    name = c.create_unicode_buffer(length + 1)
                    if shell.DragQueryFileW(wparam, index, name, len(name)):
                        paths.append(name.value)
                if paths:
                    self.app.root.after_idle(lambda: self._send(paths) if self.app.shelf is self else None)
            finally:
                shell.DragFinish(wparam)
            return 0
        return comctl.DefSubclassProc(hwnd, message, wparam, lparam)

    def close(self):
        self.close_file_picker()
        self.pause_batch(discard=True)
        if self.accepts_drop:
            shell.DragAcceptFiles(self.hwnd, False)
            comctl.RemoveWindowSubclass(self.hwnd, self.callback, 1)
        self.app.shelf = None
        self.window.destroy()


class _FileBatch:
    def __init__(self, device, model, paths):
        self.device, self.model = device, model
        self.total, self.sent = len(paths), 0
        self.pending, self.failed = deque(paths), []
        self.cancelled = Event()


class PhoneFiles:
    def __init__(self, shelf):
        self.shelf = shelf
        self.app = shelf.app
        self.cancelled = Event()
        self.preview_cancel = None
        self.entries = {}
        self.working = False
        self.window = window = tk.Toplevel(shelf.window)
        window.title("Chọn từ điện thoại · VietDesk")
        window.transient(shelf.window)
        window.minsize(460, 280)
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.bind("<Escape>", lambda _: self.close())
        body = ttk.Frame(window, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Ảnh và tệp tải xuống gần đây").pack(anchor="w", pady=(0, 6))
        table = ttk.Frame(body)
        table.pack(fill="both", expand=True)
        self.tree = tree = ttk.Treeview(table, columns=("name", "source", "date", "size"),
                                       show="headings", selectmode="extended", height=12)
        for column, title, width in (("name", "Tên", 240), ("source", "Mục", 82),
                                     ("date", "Ngày sửa", 125), ("size", "Dung lượng", 85)):
            tree.heading(column, text=title)
            tree.column(column, width=width, minwidth=65, stretch=column == "name")
        scroll = ttk.Scrollbar(table, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        tree.bind("<<TreeviewSelect>>", self._update_buttons)
        self.status = tk.StringVar(window)
        ttk.Label(body, textvariable=self.status, wraplength=430).pack(anchor="w", pady=7)
        buttons = ttk.Frame(body)
        buttons.pack(fill="x")
        self.reload = ttk.Button(buttons, text="Tải lại", command=self.load)
        self.reload.pack(side="left")
        self.preview = ttk.Button(buttons, text="Xem ảnh", command=self.preview_selected)
        self.preview.pack(side="left", padx=4)
        self.preview_area = ttk.Label(body)
        ttk.Button(buttons, text="Đóng", command=self.close).pack(side="right")
        self.save = ttk.Button(buttons, text="Lưu vào máy tính…", command=self.save_selected)
        self.save.pack(side="right", padx=6)
        self._update_buttons()

    def _update_buttons(self, _event=None):
        self.reload.configure(state="disabled" if self.working else "normal")
        can_save = not self.working and bool(self.tree.selection())
        self.save.configure(state="normal" if can_save else "disabled")
        entries = self.tree.selection()
        photo = len(entries) == 1 and entries[0] in self.entries and self.entries[entries[0]].photo
        self.preview.configure(state="normal" if not self.working and photo else "disabled")
        if _event:
            self._clear_preview()

    def _clear_preview(self):
        if self.preview_cancel:
            self.preview_cancel.set()
            self.preview_cancel = None
        self.preview_area.configure(image="")
        self.preview_area.image = None
        self.preview_area.pack_forget()

    def preview_selected(self):
        rows = self.tree.selection()
        if not self._ready() or len(rows) != 1:
            return
        entry = self.entries.get(rows[0])
        if not entry or not entry.photo:
            return
        self._clear_preview()
        cancel = self.preview_cancel = Event()
        self.status.set("Đang tải ảnh xem trước…")

        def work(phone):
            try:
                return phone.preview_photo(entry, cancel)
            except (OSError, RuntimeError, ValueError, ImportError, subprocess.SubprocessError):
                return None

        def done(data):
            if cancel.is_set() or self.cancelled.is_set():
                return
            if data:
                image = tk.PhotoImage(master=self.window, data=b64encode(data))
                self.preview_area.image = image
                self.preview_area.configure(image=image)
                self.preview_area.pack(pady=4)
                self.status.set("Đã tải ảnh xem trước.")
            else:
                self.status.set("Chưa xem được ảnh này. Ảnh xem trước hỗ trợ tệp tới 20 MB.")

        self.app.browse_phone_files(work, done)

    def _ready(self):
        if self.cancelled.is_set() or self.working:
            return False
        if self.app.busy:
            self.status.set("VietDesk đang xử lý tác vụ khác. Hãy thử lại sau.")
            return False
        if not (self.app.current and self.app.adb and (self.app.session or self.app.preview_process)):
            self.status.set("Kết nối điện thoại trước khi chọn tệp.")
            return False
        return True

    def _set_working(self, working, message):
        self.working = working
        self.status.set(message)
        self._update_buttons()

    def load(self):
        if not self._ready():
            return
        self._clear_preview()
        self.tree.delete(*self.tree.get_children())
        self.entries.clear()
        self._set_working(True, "Đang đọc danh sách từ điện thoại…")

        def work(phone):
            try:
                return phone.recent_files(self.cancelled)
            except (RuntimeError, OSError, subprocess.SubprocessError):
                return None

        self.app.browse_phone_files(work, self._show_files)

    def _show_files(self, entries):
        if self.cancelled.is_set():
            return
        if entries is None:
            self._set_working(False, "Không đọc được danh sách. Kiểm tra kết nối rồi bấm Tải lại.")
            return
        for entry in entries:
            try:
                date = datetime.fromtimestamp(entry.modified).strftime("%d/%m/%Y %H:%M")
            except (OSError, OverflowError, ValueError):
                date = "—"
            size = (f"{entry.size / 1024:.1f} KB" if entry.size < 1024 ** 2
                    else f"{entry.size / 1024 ** 2:.1f} MB")
            row = self.tree.insert("", "end", values=(entry.name, "Ảnh" if entry.photo else "Tải xuống", date, size))
            self.entries[row] = entry
        self._set_working(False, "Giữ Ctrl hoặc Shift để chọn nhiều mục." if entries else "Không có mục phù hợp.")
        if entries:
            self.tree.focus_set()

    def save_selected(self):
        if not self._ready():
            return
        rows = self.tree.selection()
        if not rows:
            return
        dest = filedialog.askdirectory(parent=self.window, mustexist=True, title="Chọn thư mục lưu tệp")
        if not dest or not self._ready():
            return
        entries = [self.entries[row] for row in rows]
        self._set_working(True, f"Đang lưu {len(entries)} mục…")

        def done(result):
            if self.cancelled.is_set():
                return
            saved, failed = result
            self.tree.selection_set(*(row for row in rows if self.entries[row] in failed))
            message = f"Đã lưu {saved}/{len(entries)} mục."
            if failed:
                message += " Các mục chưa lưu vẫn được chọn. Có thể tải lại danh sách hoặc chọn thư mục khác."
            self._set_working(False, message)

        self.app.browse_phone_files(lambda phone: phone.pull_recent_files(entries, dest, self.cancelled), done)

    def close(self):
        self.cancelled.set()
        self._clear_preview()
        self.shelf.file_picker = None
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
