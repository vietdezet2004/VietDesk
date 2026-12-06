"""VietDesk user interface. ADB starts only after an explicit pairing or connect action."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
import os
from queue import Empty, SimpleQueue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

import qrcode

from .adb import Adb, PAIRING, endpoint, qr_invitation
from .runtime import runtime
from .session import Session
from . import settings


@dataclass(frozen=True)
class Device:
    serial: str
    model: str
    guid: str = ""


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("VietDesk")
        self.root.minsize(560, 590)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vietdesk-setup")
        self.inbox = SimpleQueue()
        self.busy = False
        self.cancel = threading.Event()
        self.qr = None
        self.adb = None
        self.current = None
        self.session = None
        self.capture = None
        self.preview_process = None
        self.generation = 0
        self.active = False
        self.quitting = False
        self.saved = settings.read()
        self.hud = None
        self.compose = None
        self.wayland = sys.platform == "linux" and (
            os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY")))
        self.status = tk.StringVar(value="Chọn cách ghép nối từ Gỡ lỗi không dây trên điện thoại.")
        self.device_label = tk.StringVar(value="Chưa chọn thiết bị")
        self.side = tk.StringVar(value="right")
        self.portal_top = tk.DoubleVar(value=30)
        self.portal_delay = tk.DoubleVar(value=160)
        self._layout()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.after(55, self._poll)

    def _layout(self):
        self.root.columnconfigure(0, weight=1)
        panel = ttk.Frame(self.root, padding=16)
        panel.grid(sticky="nsew")
        panel.columnconfigure(0, weight=1)
        ttk.Label(panel, text="VietDesk", font=("TkDefaultFont", 20, "bold")).grid(sticky="w")
        ttk.Label(panel, text="Chuột, bàn phím và clipboard qua Wi-Fi").grid(sticky="w", pady=(0, 10))
        actions = ttk.Frame(panel)
        actions.grid(sticky="ew", pady=(0, 7))
        self.remembered_button = ttk.Button(actions, text="Kết nối lại điện thoại", command=self.connect_saved)
        self.remembered_button.pack(side="left")
        self.drawer = ttk.Button(actions, text="Ghép máy mới", command=self.toggle_pairing)
        self.drawer.pack(side="left", padx=7)
        pairing = self.pairing = ttk.LabelFrame(panel, text="Ghép nối Android", padding=10)
        pairing.grid(sticky="ew")
        pairing.columnconfigure(1, weight=1)
        self.qr_button = ttk.Button(pairing, text="Hiện QR ghép nối", command=self.show_qr)
        self.qr_button.grid(row=0, column=0, sticky="w")
        self.cancel_button = ttk.Button(pairing, text="Hủy QR", command=self.cancel_qr, state="disabled")
        self.cancel_button.grid(row=0, column=1, sticky="w", padx=8)
        self.qr_display = ttk.Label(pairing, text="")
        self.qr_display.grid(row=1, column=0, columnspan=2)
        self.qr_display.grid_remove()
        ttk.Label(pairing, text="Dùng QR: để trống các ô và bấm Hiện QR ghép nối.\n"
                  "Dùng mã sáu số: lấy IP, cổng và mã đang hiện trên điện thoại.",
                  wraplength=480).grid(row=2, column=0, columnspan=2, sticky="w", pady=(7, 4))
        self.pair_address = self._entry(pairing, "IP:cổng ghép", 3)
        self.pair_code = self._entry(pairing, "Mã sáu số", 4, show="•")
        self.connect_address = self._entry(pairing, "IP:cổng kết nối", 5)
        self.pair_button = ttk.Button(pairing, text="Ghép bằng mã", command=self.pair_by_code)
        self.pair_button.grid(row=6, column=0, sticky="w", pady=(5, 0))
        self.connect_button = ttk.Button(pairing, text="Kết nối thiết bị đã ghép", command=self.connect_known)
        self.connect_button.grid(row=6, column=1, sticky="w", pady=(5, 0), padx=8)
        self.find_button = ttk.Button(pairing, text="Nhận điện thoại đang kết nối", command=self.find_connected)
        self.find_button.grid(row=7, column=0, columnspan=2, sticky="w", pady=(5, 0))
        if settings.valid_guid(self.saved.get("guid")):
            pairing.grid_remove()

        target = ttk.LabelFrame(panel, text="Thiết bị và thao tác", padding=10)
        target.grid(sticky="ew", pady=(8, 0))
        ttk.Label(target, textvariable=self.device_label, font=("TkDefaultFont", 10, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        self.left = ttk.Radiobutton(target, text="Mép trái", variable=self.side, value="left")
        self.right = ttk.Radiobutton(target, text="Mép phải", variable=self.side, value="right")
        if not self.wayland:
            self.left.grid(row=1, column=0, sticky="w")
            self.right.grid(row=1, column=1, sticky="w")
        self.confirm = ttk.Button(target, text="Dùng thiết bị này", command=self.use_device)
        self.confirm.grid(row=2, column=0, sticky="w", pady=(4, 6))
        self.switch = ttk.Button(target, text="Chuyển chuột sang Android", command=self.switch_input)
        self.switch.grid(row=2, column=1, sticky="w", padx=6)
        self.stop = ttk.Button(target, text="Dừng phiên", command=self.stop_session)
        self.stop.grid(row=2, column=2, sticky="w")
        self.send = ttk.Button(target, text="Gửi clipboard sang Android", command=self.send_clipboard)
        self.get = ttk.Button(target, text="Lấy clipboard từ Android", command=self.get_clipboard)
        if not self.wayland:
            self.send.grid(row=3, column=0, columnspan=2, sticky="w")
            self.get.grid(row=3, column=2, sticky="w")
        portal = ttk.LabelFrame(panel, text="Cổng mép màn hình", padding=8)
        if not self.wayland:
            portal.grid(sticky="ew", pady=(8, 0))
        portal.columnconfigure(1, weight=1)
        self.portal_map = tk.Canvas(portal, height=70, width=148, background="#edf2f8", highlightthickness=0)
        self.portal_map.grid(row=0, column=0, rowspan=3, padx=(0, 10))
        self.portal_slider = ttk.Scale(portal, from_=10, to=40, variable=self.portal_top, command=self.draw_portal)
        self.portal_slider.grid(row=0, column=1, sticky="ew")
        self.portal_label = ttk.Label(portal)
        self.portal_label.grid(row=1, column=1, sticky="w")
        self.resistance = ttk.Scale(portal, from_=80, to=300, variable=self.portal_delay, command=self.draw_portal)
        self.resistance.grid(row=2, column=1, sticky="ew")
        self.side.trace_add("write", self.draw_portal)
        self.draw_portal()
        help_text = ("Wayland dùng cửa sổ điều khiển scrcpy. Clipboard thủ công: Alt+C và Alt+V." if self.wayland
                     else "Lắc nhanh chuột trái–phải hoặc bấm F12 để về. F8 soạn nhanh. Ctrl+Alt+C/V lấy/gửi clipboard.")
        ttk.Label(panel, text=help_text, wraplength=530).grid(sticky="w", pady=(8, 0))
        ttk.Separator(panel).grid(sticky="ew", pady=7)
        ttk.Label(panel, textvariable=self.status, wraplength=530).grid(sticky="w")
        self._update()

    def toggle_pairing(self):
        if self.pairing.winfo_ismapped():
            self.pairing.grid_remove()
        else:
            self.pairing.grid()

    def draw_portal(self, *_):
        c = self.portal_map
        c.delete("all")
        left = self.side.get() == "left"
        x0, x1 = (40, 143) if left else (5, 108)
        c.create_rectangle(x0, 7, x1, 63, fill="#ffffff", outline="#91a4be")
        c.create_text((x0 + x1) / 2, 35, text="Laptop", fill="#17253a")
        start = round(self.portal_top.get())
        y = 7 + 56 * start / 100
        end = y + 56 * 0.55
        edge = x0 if left else x1
        c.create_line(edge, y, edge, end, width=3, fill="#237b69")
        x = 8 if left else 115
        c.create_rectangle(x, y, x + 25, end, fill="#3970d5", outline="")
        self.portal_label.configure(text=f"Vùng dọc {start}%–{start + 55}% · giữ mép {round(self.portal_delay.get())} ms")

    @staticmethod
    def _entry(panel, label, row, **options):
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", pady=2)
        entry = ttk.Entry(panel, **options)
        entry.grid(row=row, column=1, sticky="ew", padx=8, pady=2)
        return entry

    def _update(self):
        connected = bool(self.session or self.preview_process)
        for widget in (self.qr_button, self.pair_button, self.connect_button, self.find_button,
                       self.left, self.right, self.portal_slider, self.resistance):
            widget.configure(state="disabled" if self.busy or connected else "normal")
        has_saved = settings.valid_guid(self.saved.get("guid"))
        label = str(self.saved.get("model", "Android"))[:32]
        self.remembered_button.configure(text=f"Kết nối lại {label}" if has_saved else "Kết nối lại điện thoại",
                                         state="normal" if has_saved and not connected and not self.busy else "disabled")
        self.confirm.configure(state="normal" if self.current and not connected and not self.busy else "disabled")
        self.switch.configure(state="normal" if self.capture else "disabled")
        self.switch.configure(text="Trả chuột về laptop" if self.active else "Chuyển chuột sang Android")
        self.stop.configure(state="normal" if connected and not self.busy else "disabled")
        for widget in (self.send, self.get):
            widget.configure(state="normal" if self.session and not self.busy else "disabled")

    def _submit(self, work, done):
        if self.busy or self.quitting:
            return
        self.busy = True
        self._update()
        future = self.executor.submit(work)
        future.add_done_callback(lambda completed: self.inbox.put(("task", (done, completed))))

    def _poll(self):
        while True:
            try:
                event, value = self.inbox.get_nowait()
            except Empty:
                break
            if event == "task":
                done, future = value
                self.busy = False
                try:
                    done(future.result())
                except (RuntimeError, OSError, ValueError, ImportError, subprocess.TimeoutExpired) as error:
                    self.status.set(str(error))
                    if self.qr:
                        self._hide_qr()
                self._update()
                continue
            generation, detail = value
            if generation != self.generation:
                continue
            if event == "capture":
                self.active = detail
                self.status.set("Đang điều khiển Android · Lắc chuột hoặc F12 để về." if detail else "Chuột và bàn phím đã về laptop.")
                self._show_hud("android" if detail else "ready", self.status.get())
            elif event == "compose":
                self.open_compose()
            elif event == "send_clipboard":
                self.send_clipboard()
            elif event == "get_clipboard":
                self.get_clipboard()
            elif event == "clipboard":
                if detail:
                    self.root.clipboard_clear()
                    self.root.clipboard_append(detail)
                    self.status.set("Đã lấy văn bản từ Android. Bạn có thể dán trên laptop.")
                    if self.active:
                        self._show_hud("android", "Đã lấy clipboard từ Android · Lắc chuột để về")
                else:
                    self.status.set("Android không trả về văn bản. Clipboard laptop vẫn như cũ.")
            elif event == "lost":
                self.status.set(detail)
                self._forget_running()
                self._show_hud("lost", "Mất Wi-Fi · Chuột đã về laptop")
            elif event == "input_error":
                if self.capture:
                    self.capture.close()
                    self.capture = None
                self.status.set(detail)
            else:
                self.status.set(detail)
                if event == "status" and self.active:
                    self._show_hud("android", detail)
            self._update()
        if self.preview_process and self.preview_process.poll() is not None:
            self.preview_process = None
            self.status.set("Cửa sổ điều khiển scrcpy đã đóng.")
            self._update()
        self.root.after(35 if self.active else 80, self._poll)

    def _start_adb(self):
        if not self.adb:
            executable, _, _ = runtime()
            self.adb = Adb(executable)
        self.adb.start()
        return self.adb

    def _show_pairing_result(self, device):
        self._hide_qr()
        self.current = device
        if device:
            self.device_label.set(f"{device.model} · {device.serial}")
            self.status.set("Kiểm tra đúng điện thoại rồi chọn Dùng thiết bị này.")
        elif self.cancel.is_set():
            self.status.set("Đã hủy QR. Bạn có thể nhập mã sáu số.")
        else:
            self.status.set("Chưa xác định được thiết bị. Nếu Android đã báo kết nối, bấm Nhận điện thoại đang kết nối.")

    def _resolve(self, adb, guid, until):
        while guid and time.monotonic() < until and not self.cancel.is_set():
            serial = adb.resolve(guid)
            if serial:
                return self._device(adb, serial)
            self.cancel.wait(0.4)
        return None

    @staticmethod
    def _device(adb, serial):
        name = adb.run("shell", "getprop", "ro.product.model", serial=serial)
        guid = ""
        with suppress(RuntimeError, OSError, subprocess.TimeoutExpired):
            candidate = adb.run("shell", "getprop", "persist.adb.wifi.guid", serial=serial, timeout=4)
            if settings.valid_guid(candidate):
                guid = candidate
        return Device(serial, name[:100] or "Android", guid)

    def connect_saved(self):
        guid = self.saved.get("guid")
        if not settings.valid_guid(guid):
            return
        self.cancel.clear()
        self.status.set("Đang tìm lại điện thoại đã lưu qua Wi-Fi…")

        def work():
            return self._resolve(self._start_adb(), guid, time.monotonic() + 7)

        def done(device):
            if not device or device.guid != guid:
                self.status.set("Chưa nhận ra đúng điện thoại đã lưu. Kiểm tra Wi-Fi và Gỡ lỗi không dây.")
                return
            self._show_pairing_result(device)
            self.use_device()

        self._submit(work, done)

    def show_qr(self):
        name, password, data = qr_invitation()
        qr = qrcode.QRCode(box_size=1, border=4)
        qr.add_data(data)
        lines = qr.get_matrix()
        image = tk.PhotoImage(width=len(lines), height=len(lines))
        image.put(" ".join("{" + " ".join("#000000" if value else "#ffffff" for value in row) + "}" for row in lines))
        self.qr = image.zoom(4)
        self.qr_display.configure(image=self.qr)
        self.qr_display.grid()
        self.cancel_button.configure(state="normal")
        self.cancel.clear()
        self.status.set("Quét bằng mục Ghép nối thiết bị bằng mã QR trong Gỡ lỗi không dây.")

        def work():
            adb = self._start_adb()
            until = time.monotonic() + 100
            while time.monotonic() < until and not self.cancel.is_set():
                matches = [service for service in adb.services() if service.kind == PAIRING and service.name == name]
                if self.cancel.is_set():
                    break
                if len(matches) == 1:
                    guid = adb.pair(matches[0].address, password)
                    return self._resolve(adb, guid, time.monotonic() + 7)
                self.cancel.wait(0.55)
            return None

        self._submit(work, self._show_pairing_result)

    def _hide_qr(self):
        self.qr_display.configure(image="")
        self.qr_display.grid_remove()
        self.qr = None
        self.cancel_button.configure(state="disabled")

    def cancel_qr(self):
        self.cancel.set()
        self._hide_qr()
        self.status.set("Đang hủy phiên QR…")

    def pair_by_code(self):
        pair_address = self.pair_address.get().strip()
        code = self.pair_code.get().strip()
        if not pair_address:
            self.status.set("Điền IP:cổng trong hộp thoại Ghép nối bằng mã trên điện thoại.")
            self.pair_address.focus_set()
            return
        if not re.fullmatch(r"[0-9]{6}", code):
            self.status.set("Còn thiếu mã sáu số hợp lệ. Lấy mã trong cùng hộp thoại với IP:cổng ghép.")
            self.pair_code.focus_set()
            return
        try:
            address = endpoint(pair_address)
        except ValueError:
            self.status.set("Ô IP:cổng ghép chưa hợp lệ. Lấy địa chỉ trong hộp thoại có mã sáu số.")
            self.pair_address.focus_set()
            return
        direct = None
        if self.connect_address.get().strip():
            try:
                direct = endpoint(self.connect_address.get())
            except ValueError:
                self.status.set("Ô IP:cổng kết nối chưa hợp lệ. Lấy địa chỉ trên trang chính Gỡ lỗi không dây.")
                self.connect_address.focus_set()
                return
        if direct and direct.split(":")[0] != address.split(":")[0]:
            self.status.set("Hai địa chỉ IP đang khác nhau. Kiểm tra các cổng trên cùng một điện thoại.")
            self.connect_address.focus_set()
            return
        self.pair_code.delete(0, tk.END)
        self.cancel.clear()
        self.status.set("Đang ghép nối với địa chỉ điện thoại đã nhập…")

        def work():
            adb = self._start_adb()
            guid = adb.pair(address, code)
            if direct and guid:
                verified = self._resolve(adb, guid, time.monotonic() + 4)
                if verified:
                    return verified
            if direct and direct.split(":")[0] == address.split(":")[0]:
                return self._device(adb, adb.connect(direct))
            return self._resolve(adb, guid, time.monotonic() + 6)

        self._submit(work, self._show_pairing_result)

    def connect_known(self):
        try:
            address = endpoint(self.connect_address.get())
        except ValueError:
            self.status.set("Nút này cần ô IP:cổng kết nối từ trang chính Gỡ lỗi không dây. Nếu chưa ghép, dùng QR hoặc Ghép bằng mã.")
            self.connect_address.focus_set()
            return
        self.cancel.clear()
        self.status.set("Đang kết nối với địa chỉ đã nhập…")

        def work():
            adb = self._start_adb()
            return self._device(adb, adb.connect(address))

        self._submit(work, self._show_pairing_result)

    def find_connected(self):
        self.cancel.clear()
        self.status.set("Đang tìm điện thoại đã kết nối qua Wi-Fi…")

        def work():
            adb = self._start_adb()
            deadline = time.monotonic() + 6
            while not self.cancel.is_set() and time.monotonic() < deadline:
                connected = adb.connected_wireless()
                if connected:
                    return [self._device(adb, serial) for serial in connected]
                self.cancel.wait(0.45)
            return []

        def done(devices):
            if len(devices) == 1:
                self._show_pairing_result(devices[0])
            elif not devices:
                self.status.set("Chưa thấy điện thoại đã kết nối. Kiểm tra Gỡ lỗi không dây hoặc thử quét QR.")
            else:
                picker = tk.Toplevel(self.root)
                picker.title("Chọn điện thoại")
                picker.transient(self.root)
                picker.grab_set()
                ttk.Label(picker, text="Có nhiều điện thoại. Chọn đúng máy của bạn.", padding=10).pack()

                def choose(device):
                    picker.destroy()
                    self._show_pairing_result(device)
                    self._update()

                for device in devices:
                    ttk.Button(picker, text=f"{device.model} · {device.serial}", command=lambda d=device: choose(d)).pack(
                        fill="x", padx=10, pady=3)
                ttk.Button(picker, text="Hủy", command=picker.destroy).pack(pady=8)

        self._submit(work, done)

    def use_device(self):
        if not self.current or self.busy:
            return
        serial = self.current.serial
        side = self.side.get()
        self.generation += 1
        generation = self.generation

        def notify(name, value):
            self.inbox.put((name, (generation, value)))

        def work():
            executable, server, scrcpy = runtime()
            if self.wayland:
                env = self.adb.env | {"ADB": str(executable), "ADB_SERVER_SOCKET": f"tcp:127.0.0.1:{self.adb.port}",
                                      "SCRCPY_SERVER_PATH": str(server)}
                self.preview_process = subprocess.Popen(
                    [str(scrcpy), "--serial=" + serial, "--no-video", "--no-audio", "--mouse=uhid",
                     "--keyboard=uhid", "--no-clipboard-autosync", "--window-title=VietDesk - Android"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
                return None
            if sys.platform == "win32":
                from .win_input import WindowsInput as Capture
            else:
                from .x11_input import X11Input as Capture
            session = Session(self.adb, serial, server, notify)
            session.start()
            self.session = session
            return Capture

        def done(controller):
            if controller:
                if not self.session or self.session.closed.is_set():
                    self.status.set("Android đã ngắt phiên. Kiểm tra kết nối rồi mở lại.")
                    return
                self.capture = controller(self.session, side, notify,
                                          self.portal_top.get() / 100, self.portal_delay.get() / 1000)
            self.status.set("Sẵn sàng. Đẩy chuột qua mép đã chọn hoặc bấm nút chuyển." if controller
                            else "Dùng cửa sổ điều khiển scrcpy để thao tác Android.")
            if settings.valid_guid(self.current.guid):
                self.saved = {"guid": self.current.guid, "model": self.current.model}
                with suppress(OSError):
                    settings.write(self.saved)
                self.pairing.grid_remove()
            if controller:
                self._show_hud("ready")

        self._submit(work, done)

    def switch_input(self):
        if self.capture:
            self.capture.switch()

    def _show_hud(self, state, message=""):
        if sys.platform != "win32":
            return
        try:
            if self.hud is None:
                from .hud import WindowsHud
                self.hud = WindowsHud(self.root)
            self.hud.show(state, self.side.get(), self.portal_top.get() / 100, message)
        except (OSError, tk.TclError):
            return

    def open_compose(self):
        if not self.session or self.compose:
            return
        dialog = self.compose = tk.Toplevel(self.root)
        dialog.title("Soạn nhanh tiếng Việt")
        dialog.attributes("-topmost", True)
        panel = ttk.Frame(dialog, padding=12)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="Soạn văn bản trên laptop rồi dán vào ô đang mở trên Android.",
                  wraplength=390).pack(anchor="w")
        text = tk.Text(panel, height=4, width=45, wrap="word")
        text.pack(fill="both", expand=True, pady=8)
        note = tk.StringVar(value="Enter để gửi · Shift+Enter xuống dòng · Esc để đóng.")
        ttk.Label(panel, textvariable=note, wraplength=390).pack(anchor="w")

        def close():
            self.compose = None
            if self.capture:
                self.capture.block_portal.clear()
            dialog.destroy()

        def send():
            if not self.session or self.session.closed.is_set():
                note.set("Android đã ngắt kết nối. Bạn vẫn có thể sao chép nội dung đang soạn.")
                return
            try:
                self.session.paste_text(text.get("1.0", "end-1c"))
            except (ValueError, UnicodeError):
                note.set("Hãy nhập văn bản nằm trong giới hạn clipboard của phiên.")
                return
            close()
            self.status.set("Đã gửi văn bản và thao tác dán sang Android.")

        def enter(event):
            if event.state & 1:
                return None
            send()
            return "break"

        ttk.Button(panel, text="Gửi và dán", command=send).pack(anchor="e", pady=(7, 0))
        text.bind("<Return>", enter)
        dialog.bind("<Escape>", lambda _: close())
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.update_idletasks()
        dialog.geometry(f"+{max(0, (dialog.winfo_screenwidth() - dialog.winfo_width()) // 2)}+"
                        f"{max(0, (dialog.winfo_screenheight() - dialog.winfo_height()) // 3)}")
        dialog.grab_set()
        text.focus_force()

    def send_clipboard(self):
        if not self.session:
            return
        try:
            self.session.clipboard_set(self.root.clipboard_get())
            self.status.set("Đang gửi văn bản đã chọn sang Android…")
        except (tk.TclError, ValueError) as error:
            self.status.set("Clipboard laptop không có văn bản." if isinstance(error, tk.TclError) else str(error))

    def get_clipboard(self):
        session = self.session
        if not session:
            return
        try:
            session.clipboard_get()
        except RuntimeError as error:
            self.status.set(str(error))
            return
        self.status.set("Đang lấy clipboard từ Android…")

        def timeout():
            if self.session is session and session.expire_clipboard_request():
                self.status.set("Android chưa trả clipboard. Mở khóa điện thoại hoặc khởi động lại phiên trước khi thử lại.")

        self.root.after(4000, timeout)

    def _forget_running(self):
        if self.capture:
            self.capture.close()
            self.capture = None
        self.active = False
        session, window = self.session, self.preview_process
        self.session = self.preview_process = None
        return session, window

    @staticmethod
    def _close_running(session, window):
        if session:
            session.close()
        if window and window.poll() is None:
            window.terminate()
            try:
                window.wait(timeout=3)
            except subprocess.TimeoutExpired:
                window.kill()

    def stop_session(self):
        self.generation += 1
        running = self._forget_running()
        if self.hud:
            self.hud.close()
        self._submit(lambda: self._close_running(*running), lambda _: self.status.set("Đã dừng phiên điều khiển."))

    def quit(self):
        if self.quitting:
            return
        self.quitting = True
        self.cancel.set()
        if self.capture:
            self.capture.close()

        def cleanup():
            self._close_running(self.session, self.preview_process)
            if self.adb:
                self.adb.close()

        self.executor.submit(cleanup)
        self.executor.shutdown(wait=False)
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()
