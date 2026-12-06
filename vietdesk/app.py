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


def describe_connection_stage(
    *,
    connected: bool,
    active: bool,
    current_model: str = "",
    saved_model: str = "",
    has_saved: bool = False,
    paired_only: bool = False,
    session_failed: bool = False,
    mouse_locked: bool = False,
    monitor_missing: bool = False,
    test_mode: bool = False,
):
    """Build clear stage badge ('Đã ghép' / 'Đã kết nối' / 'Đang điều khiển') and missing-step guidance."""
    name = current_model or saved_model or "điện thoại"
    if connected and active:
        return (
            f"Đang điều khiển · {name}",
            "#1d4ed8",
            "Chuột và bàn phím đang gửi sang điện thoại. Lắc nhanh chuột trái–phải hoặc bấm F12 để quay về laptop.",
        )
    if connected:
        if monitor_missing:
            return (
                f"Đã kết nối · Tạm dừng cổng mép ({name})",
                "#b45309",
                "Màn hình đã chọn cho cổng mép vừa ngắt kết nối nên chuyển chuột tự tạm dừng. "
                "Clipboard chung vẫn hoạt động. Hãy cắm lại màn hình ngoài hoặc chọn màn hình khác.",
            )
        if test_mode:
            return (
                f"Đã kết nối · Đang thử cổng mép ({name})",
                "#0f766e",
                "Rê chuột chạm vào đoạn cổng mép để kiểm tra vị trí kích hoạt — chuột vẫn giữ nguyên ở Windows.",
            )
        if mouse_locked:
            return (
                f"Đã kết nối · Khóa chuột ở laptop ({name})",
                "#b45309",
                "Đã tạm khóa cổng mép để kéo cửa sổ, làm Excel hoặc chơi game. Clipboard chung vẫn hoạt động.",
            )
        return (
            f"Đã kết nối · Sẵn sàng ({name})",
            "#15803d",
            "Đẩy chuột vào cổng mép đã chọn để sang điện thoại. Nếu sang điện thoại mà con trỏ không di chuyển "
            "trên Redmi/HyperOS, hãy bật thêm 'Gỡ lỗi USB (Cài đặt bảo mật)' trong Tùy chọn nhà phát triển.",
        )
    if session_failed and (current_model or has_saved):
        return (
            f"Đã ghép · Thiếu quyền điều khiển ({name})",
            "#b45309",
            "Laptop đã thấy điện thoại nhưng chưa mở được kênh chuột/phím. Bước còn thiếu: mở khóa màn hình Redmi "
            "và bật cả 'Gỡ lỗi không dây' lẫn 'Gỡ lỗi USB (Cài đặt bảo mật)' trong Tùy chọn nhà phát triển, rồi bấm Dùng thiết bị này.",
        )
    if current_model:
        return (
            f"Đã ghép · Chờ bật điều khiển ({current_model})",
            "#a16207",
            "Đã xác nhận kết nối ADB với điện thoại nhưng phiên điều khiển chưa chạy. "
            "Bước còn thiếu: bấm nút 'Dùng thiết bị này' bên dưới để bật chuột, phím và clipboard chung.",
        )
    if paired_only:
        return (
            "Đã ghép · Chưa có cổng điều khiển",
            "#a16207",
            "Redmi đã báo Đã ghép nối, nhưng Wi-Fi chặn tự tìm cổng điều khiển. "
            "Bước còn thiếu: nhập địa chỉ IP:cổng ở trang chính Gỡ lỗi không dây (khác cổng ghép 6 số) vào ô 'IP:cổng kết nối' rồi bấm 'Kết nối thiết bị đã ghép'.",
        )
    if has_saved:
        return (
            f"Đã ghép ({saved_model}) · Chưa kết nối",
            "#a16207",
            f"Đã lưu ghép nối với {saved_model}, nhưng hiện chưa nối phiên Wi-Fi. "
            f"Bước còn thiếu: bật Gỡ lỗi không dây trên điện thoại (cùng mạng Wi-Fi) rồi bấm 'Kết nối lại {saved_model}'.",
        )
    if test_mode:
        return (
            "Chưa ghép nối · Đang thử cổng mép",
            "#0f766e",
            "Đang thử đoạn mép kích hoạt ngay trên Windows. Chuột luôn giữ ở máy tính.",
        )
    return (
        "Chưa ghép nối",
        "#475569",
        "Mở Tùy chọn nhà phát triển → Gỡ lỗi không dây trên điện thoại, sau đó bấm 'Hiện QR ghép nối' để bắt đầu.",
    )


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("VietDesk")
        self.root.minsize(600, 680)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vietdesk-setup")
        self.inbox = SimpleQueue()
        self.busy = False
        self.cancel = threading.Event()
        self.qr = None
        self.adb = None
        self.current = None
        self.session = None
        self.capture = None
        self.clip_sync = None
        self.preview_process = None
        self.generation = 0
        self.active = False
        self.quitting = False
        self.paired_only = False
        self.session_failed = False
        self.monitor_missing = False
        self.probe_highlight = None
        self.saved = settings.read()
        self.hud = None
        self.compose = None
        self.wayland = sys.platform == "linux" and (
            os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY")))

        initial_profile = settings.get_profile(self.saved)
        self.status = tk.StringVar(value="Sẵn sàng thiết lập kết nối với điện thoại.")
        self.stage_var = tk.StringVar()
        self.hint_var = tk.StringVar()
        self.device_label = tk.StringVar(value="Chưa chọn thiết bị")
        self.clip_state_var = tk.StringVar()
        self.side = tk.StringVar(value=initial_profile["side"])
        self.monitor_device = initial_profile["monitor"]
        self.monitor_choice = tk.StringVar()
        self.monitor_items = []
        self.portal_top = tk.DoubleVar(value=initial_profile["portal_top"])
        self.portal_delay = tk.DoubleVar(value=initial_profile["portal_delay"])
        self.shared_clip_var = tk.BooleanVar(value=initial_profile["shared_clipboard"])
        self.clip_paused_var = tk.BooleanVar(value=False)
        self.mouse_locked_var = tk.BooleanVar(value=False)
        self.test_mode_var = tk.BooleanVar(value=False)

        self._layout()
        self._refresh_monitor_choices(preserve_saved=True)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.after(55, self._poll)

    def _layout(self):
        self.root.columnconfigure(0, weight=1)
        panel = ttk.Frame(self.root, padding=14)
        panel.grid(sticky="nsew")
        panel.columnconfigure(0, weight=1)

        header = ttk.Frame(panel)
        header.grid(sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="VietDesk", font=("TkDefaultFont", 18, "bold")).grid(row=0, column=0, sticky="w")
        self.stage_badge = tk.Label(
            header, textvariable=self.stage_var, background="#475569", foreground="#ffffff",
            padx=10, pady=4, font=("TkDefaultFont", 9, "bold"),
        )
        self.stage_badge.grid(row=0, column=1, sticky="e")
        ttk.Label(panel, text="Chuột, bàn phím và Clipboard chung qua Wi-Fi nội bộ").grid(sticky="w", pady=(2, 6))

        guide_box = ttk.LabelFrame(panel, text="Trạng thái & bước tiếp theo", padding=8)
        guide_box.grid(sticky="ew", pady=(0, 8))
        ttk.Label(guide_box, textvariable=self.device_label, font=("TkDefaultFont", 10, "bold")).grid(sticky="w")
        ttk.Label(guide_box, textvariable=self.hint_var, wraplength=555).grid(sticky="w", pady=(3, 0))

        actions = ttk.Frame(panel)
        actions.grid(sticky="ew", pady=(0, 6))
        self.remembered_button = ttk.Button(actions, text="Kết nối lại điện thoại", command=self.connect_saved)
        self.remembered_button.pack(side="left")
        self.confirm = ttk.Button(actions, text="Dùng thiết bị này", command=self.use_device)
        self.confirm.pack(side="left", padx=6)
        self.stop = ttk.Button(actions, text="Dừng phiên", command=self.stop_session)
        self.stop.pack(side="left")
        self.drawer = ttk.Button(actions, text="Ghép / đổi máy", command=self.toggle_pairing)
        self.drawer.pack(side="right")

        pairing = self.pairing = ttk.LabelFrame(panel, text="Ghép nối Gỡ lỗi không dây", padding=10)
        pairing.grid(sticky="ew", pady=(0, 8))
        pairing.columnconfigure(1, weight=1)
        self.qr_button = ttk.Button(pairing, text="Hiện QR ghép nối", command=self.show_qr)
        self.qr_button.grid(row=0, column=0, sticky="w")
        self.cancel_button = ttk.Button(pairing, text="Hủy QR", command=self.cancel_qr, state="disabled")
        self.cancel_button.grid(row=0, column=1, sticky="w", padx=8)
        self.qr_display = ttk.Label(pairing, text="")
        self.qr_display.grid(row=1, column=0, columnspan=2, pady=4)
        self.qr_display.grid_remove()
        ttk.Label(
            pairing,
            text="Quét QR trong Gỡ lỗi không dây, hoặc nhập địa chỉ/mã 6 số nếu Wi-Fi chặn tự tìm thiết bị.",
            wraplength=530,
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 4))
        self.pair_address = self._entry(pairing, "IP:cổng ghép", 3)
        self.pair_code = self._entry(pairing, "Mã sáu số", 4, show="•")
        self.connect_address = self._entry(pairing, "IP:cổng kết nối", 5)
        pair_btns = ttk.Frame(pairing)
        pair_btns.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.pair_button = ttk.Button(pair_btns, text="Ghép bằng mã", command=self.pair_by_code)
        self.pair_button.pack(side="left")
        self.connect_button = ttk.Button(pair_btns, text="Kết nối thiết bị đã ghép", command=self.connect_known)
        self.connect_button.pack(side="left", padx=6)
        self.find_button = ttk.Button(pair_btns, text="Nhận điện thoại đang kết nối", command=self.find_connected)
        self.find_button.pack(side="left")
        if settings.active_guid(self.saved):
            pairing.grid_remove()

        clip_box = ttk.LabelFrame(panel, text="Clipboard chung hai chiều (Văn bản & Tiếng Việt)", padding=10)
        if not self.wayland:
            clip_box.grid(sticky="ew", pady=(0, 8))
        clip_box.columnconfigure(0, weight=1)
        toggles_row = ttk.Frame(clip_box)
        toggles_row.grid(row=0, column=0, sticky="ew")
        self.shared_clip_check = ttk.Checkbutton(
            toggles_row,
            text="Bật Clipboard chung cho điện thoại này",
            variable=self.shared_clip_var,
            command=self.on_clipboard_mode_changed,
        )
        self.shared_clip_check.pack(side="left")
        self.pause_clip_check = ttk.Checkbutton(
            toggles_row,
            text="Tạm dừng khi chép OTP / mật khẩu",
            variable=self.clip_paused_var,
            command=self.on_clipboard_pause_changed,
        )
        self.pause_clip_check.pack(side="left", padx=(14, 0))
        ttk.Label(clip_box, textvariable=self.clip_state_var, wraplength=545).grid(
            row=1, column=0, sticky="w", pady=(5, 6)
        )
        manual_clip = ttk.Frame(clip_box)
        manual_clip.grid(row=2, column=0, sticky="w")
        self.send = ttk.Button(manual_clip, text="Gửi clipboard ngay", command=self.send_clipboard)
        self.send.pack(side="left")
        self.get = ttk.Button(manual_clip, text="Lấy clipboard từ Android", command=self.get_clipboard)
        self.get.pack(side="left", padx=6)
        self.compose_btn = ttk.Button(manual_clip, text="Soạn nhanh Tiếng Việt (F8)", command=self.open_compose)
        self.compose_btn.pack(side="left")

        portal = ttk.LabelFrame(panel, text="Vị trí đặt máy & Cổng mép màn hình", padding=10)
        if not self.wayland:
            portal.grid(sticky="ew", pady=(0, 8))
        portal.columnconfigure(1, weight=1)

        if sys.platform == "win32":
            mon_row = ttk.Frame(portal)
            mon_row.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
            ttk.Label(mon_row, text="Màn hình:").pack(side="left")
            self.monitor_combo = ttk.Combobox(mon_row, textvariable=self.monitor_choice, state="readonly", width=36)
            self.monitor_combo.pack(side="left", padx=6)
            self.monitor_combo.bind("<<ComboboxSelected>>", self.on_monitor_selected)
            self.refresh_mon_btn = ttk.Button(mon_row, text="Làm mới màn hình", command=self.refresh_monitors_clicked)
            self.refresh_mon_btn.pack(side="left")

        edge_row = ttk.Frame(portal)
        edge_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        self.left = ttk.Radiobutton(edge_row, text="Đặt bên trái", variable=self.side, value="left",
                                    command=self.on_layout_changed)
        self.left.pack(side="left")
        self.right = ttk.Radiobutton(edge_row, text="Đặt bên phải", variable=self.side, value="right",
                                     command=self.on_layout_changed)
        self.right.pack(side="left", padx=(10, 16))
        self.lock_check = ttk.Checkbutton(
            edge_row, text="Khóa chuột ở laptop", variable=self.mouse_locked_var, command=self.on_mouse_lock_changed
        )
        self.lock_check.pack(side="left")
        if sys.platform == "win32":
            self.test_check = ttk.Checkbutton(
                edge_row, text="Thử cổng mép tại chỗ", variable=self.test_mode_var, command=self.on_test_mode_changed
            )
            self.test_check.pack(side="left", padx=(12, 0))
        self.switch = ttk.Button(edge_row, text="Chuyển chuột thử", command=self.switch_input)
        self.switch.pack(side="right")

        self.portal_map = tk.Canvas(portal, height=74, width=156, background="#edf2f8", highlightthickness=0)
        self.portal_map.grid(row=2, column=0, rowspan=3, padx=(0, 10))
        self.portal_slider = ttk.Scale(portal, from_=10, to=40, variable=self.portal_top, command=self._on_slider_drag)
        self.portal_slider.grid(row=2, column=1, sticky="ew")
        self.portal_label = ttk.Label(portal)
        self.portal_label.grid(row=3, column=1, sticky="w")
        self.resistance = ttk.Scale(portal, from_=80, to=300, variable=self.portal_delay, command=self._on_slider_drag)
        self.resistance.grid(row=4, column=1, sticky="ew")
        self.draw_portal()

        help_text = (
            "Wayland dùng cửa sổ điều khiển scrcpy. Clipboard thủ công: Alt+C và Alt+V."
            if self.wayland
            else "Lắc nhanh chuột trái–phải hoặc F12 để quay về laptop · Nút hông chuột: Quay lại / Đa nhiệm."
        )
        ttk.Label(panel, text=help_text, wraplength=565).grid(sticky="w")
        ttk.Separator(panel).grid(sticky="ew", pady=6)
        ttk.Label(panel, textvariable=self.status, wraplength=565).grid(sticky="w")
        self._update()

    def _target_guid(self):
        if self.current and settings.valid_guid(self.current.guid):
            return self.current.guid
        return settings.active_guid(self.saved)

    def _persist_current_preferences(self):
        guid = self._target_guid()
        if not settings.valid_guid(guid):
            return
        model = self.current.model if self.current else settings.get_profile(self.saved, guid)["model"]
        self.saved = settings.update_profile(
            self.saved,
            guid,
            model=model,
            monitor=self.monitor_device,
            side=self.side.get(),
            portal_top=round(self.portal_top.get()),
            portal_delay=round(self.portal_delay.get()),
            shared_clipboard=bool(self.shared_clip_var.get()),
        )
        with suppress(OSError):
            settings.write(self.saved)

    def _apply_saved_profile(self, guid):
        if not settings.valid_guid(guid):
            return
        profile = settings.get_profile(self.saved, guid)
        self.side.set(profile["side"])
        self.portal_top.set(profile["portal_top"])
        self.portal_delay.set(profile["portal_delay"])
        self.shared_clip_var.set(profile["shared_clipboard"])
        self.monitor_device = profile["monitor"]
        self._refresh_monitor_choices(preserve_saved=True)
        self.draw_portal()

    def _refresh_monitor_choices(self, preserve_saved=True):
        if sys.platform != "win32":
            return
        from .win_input import list_monitors, resolve_portal_monitor

        monitors = list_monitors()
        items = [("", "Tự động (Màn hình ngoài cùng)")]
        for mon in monitors:
            items.append((mon.device, mon.label))
        wanted = self.monitor_device if preserve_saved else ""
        _, mon_status = resolve_portal_monitor(monitors, wanted, self.side.get())
        self.monitor_missing = mon_status == "missing"
        if wanted and all(dev != wanted for dev, _ in items):
            items.append((wanted, f"Màn hình đã lưu ({wanted} · đang ngắt kết nối)"))
        self.monitor_items = items
        self.monitor_combo.configure(values=[label for _, label in items])
        selected_label = items[0][1]
        for dev, label in items:
            if dev == wanted:
                selected_label = label
                break
        self.monitor_choice.set(selected_label)

    def refresh_monitors_clicked(self):
        self._refresh_monitor_choices(preserve_saved=True)
        self._push_capture_config()
        if self.monitor_missing:
            self.status.set("Màn hình đã lưu vẫn chưa kết nối. Cổng mép đang tạm dừng.")
        else:
            self.status.set("Đã cập nhật danh sách màn hình.")
        self._update()

    def on_monitor_selected(self, _event=None):
        chosen_label = self.monitor_choice.get()
        for dev, label in self.monitor_items:
            if label == chosen_label:
                self.monitor_device = dev
                break
        self._refresh_monitor_choices(preserve_saved=True)
        self._persist_current_preferences()
        self._push_capture_config()
        self._update()

    def _on_slider_drag(self, *_):
        self.draw_portal()
        self._push_capture_config()
        self._persist_current_preferences()

    def on_layout_changed(self):
        self.draw_portal()
        self._refresh_monitor_choices(preserve_saved=True)
        self._persist_current_preferences()
        self._push_capture_config()
        self._update()

    def _push_capture_config(self):
        if self.capture:
            self.capture.configure(
                self.side.get(),
                self.portal_top.get() / 100,
                self.portal_delay.get() / 1000,
                self.monitor_device,
            )
        if self.test_mode_var.get():
            self._show_hud("test", "Đang thử cổng mép · Rê chuột vào vạch sáng để kiểm tra")
        elif self.session and not self.active:
            if not self.monitor_missing:
                state = "locked" if self.mouse_locked_var.get() else "ready"
                self._show_hud(state)
            elif self.hud:
                self.hud.close()

    def on_mouse_lock_changed(self):
        locked = bool(self.mouse_locked_var.get())
        if locked and self.test_mode_var.get():
            self.test_mode_var.set(False)
            if self.capture:
                self.capture.set_test_mode(False)
        if self.capture:
            self.capture.set_locked(locked)
        if locked:
            self.status.set("Đã khóa chuột ở laptop. Clipboard chung vẫn hoạt động bình thường.")
            self._show_hud("locked", "Đã khóa cổng mép ở laptop · Clipboard chung vẫn bật")
        else:
            self.status.set("Đã mở lại cổng mép chuyển chuột sang điện thoại.")
            if self.session:
                self._show_hud("ready", "Đã mở khóa cổng mép")
        self._update()

    def on_test_mode_changed(self):
        if sys.platform != "win32":
            return
        enabled = bool(self.test_mode_var.get())
        self.probe_highlight = None
        if enabled:
            if self.mouse_locked_var.get():
                self.mouse_locked_var.set(False)
            self._refresh_monitor_choices(preserve_saved=True)
            if self.monitor_missing:
                self.test_mode_var.set(False)
                self.status.set("Màn hình đã chọn hiện không kết nối. Hãy chọn màn hình đang bật để thử cổng mép.")
                self._update()
                return
            if not self.capture:
                from .win_input import WindowsInput

                generation = self.generation
                self.capture = WindowsInput(
                    None,
                    self.side.get(),
                    lambda name, val: self.inbox.put((name, (generation, val))),
                    self.portal_top.get() / 100,
                    self.portal_delay.get() / 1000,
                    self.monitor_device,
                    locked=False,
                    test_mode=True,
                )
            else:
                self.capture.set_locked(False)
                self.capture.set_test_mode(True)
            self.status.set("Đang thử cổng mép tại chỗ: rê chuột chạm vào vạch sáng trên mép màn hình (chuột vẫn ở Windows).")
            self._show_hud("test", "Thử cổng mép · Rê chuột vào vạch sáng để kiểm tra")
        else:
            if self.capture:
                if self.session and not self.session.closed.is_set():
                    self.capture.set_test_mode(False)
                    self.capture.set_locked(bool(self.mouse_locked_var.get()))
                    self._show_hud("ready", "Đã tắt chế độ thử cổng mép")
                else:
                    self.capture.close()
                    self.capture = None
                    if self.hud:
                        self.hud.close()
            self.status.set("Đã tắt chế độ thử cổng mép.")
        self.draw_portal()
        self._update()

    def _effective_autosync(self):
        return bool(self.shared_clip_var.get()) and not bool(self.clip_paused_var.get())

    def _sync_local_clipboard_watcher(self):
        if sys.platform != "win32":
            return
        should_run = bool(self.session and not self.session.closed.is_set() and self.shared_clip_var.get())
        if not should_run:
            if self.clip_sync:
                self.clip_sync.close()
                self.clip_sync = None
            return
        if self.clip_sync is None:
            from .win_clipboard import WindowsClipboardSync

            self.clip_sync = WindowsClipboardSync(self._on_windows_clipboard_copied)
        self.clip_sync.set_paused(bool(self.clip_paused_var.get()))

    def _on_windows_clipboard_copied(self, text):
        if not self._effective_autosync():
            return
        self.inbox.put(("local_copy", (self.generation, text)))

    def on_clipboard_mode_changed(self):
        if not self.shared_clip_var.get():
            self.clip_paused_var.set(False)
        self._persist_current_preferences()
        self._reconfigure_clipboard_session(
            "Đã bật Clipboard chung hai chiều." if self.shared_clip_var.get()
            else "Đã tắt Clipboard chung tự động (chỉ gửi/lấy khi bấm nút)."
        )

    def on_clipboard_pause_changed(self):
        paused = bool(self.clip_paused_var.get())
        if self.session:
            self.session.set_clipboard_paused(paused)
        if self.clip_sync:
            self.clip_sync.set_paused(paused)
        self._reconfigure_clipboard_session(
            "Đã tạm dừng Clipboard chung để bạn sao chép OTP / mật khẩu an toàn."
            if paused else "Đã tiếp tục Clipboard chung từ lần sao chép tiếp theo."
        )

    def _reconfigure_clipboard_session(self, status_message):
        self._update()
        if not self.session or self.session.closed.is_set() or self.wayland or self.busy:
            self.status.set(status_message)
            return
        want_autosync = self._effective_autosync()
        if self.session.clipboard_autosync == want_autosync:
            self._sync_local_clipboard_watcher()
            self.status.set(status_message)
            return
        # Keep pointer safely on Windows while reconfiguring scrcpy's clipboard_autosync mode.
        if self.capture and self.active:
            self.capture.switch()
        old_session = self.session
        old_session.set_clipboard_paused(True)
        if self.clip_sync:
            self.clip_sync.set_paused(True)
        serial = old_session.serial
        self.generation += 1
        generation = self.generation

        def notify(name, value):
            self.inbox.put((name, (generation, value)))

        def work():
            _, server, _ = runtime()
            old_session.close()
            new_session = Session(self.adb, serial, server, notify, clipboard_autosync=want_autosync)
            new_session.start()
            return new_session

        def done(new_session):
            self.session = new_session
            if self.capture:
                self.capture.notify = notify
                self.capture.set_session(new_session)
            self._sync_local_clipboard_watcher()
            self.status.set(status_message)
            hud_state = "paused" if self.clip_paused_var.get() else ("locked" if self.mouse_locked_var.get() else "ready")
            self._show_hud(hud_state, status_message)

        self._submit(work, done)

    def toggle_pairing(self):
        if self.pairing.winfo_ismapped():
            self.pairing.grid_remove()
        else:
            self.pairing.grid()

    def draw_portal(self, *_):
        c = self.portal_map
        c.delete("all")
        left = self.side.get() == "left"
        x0, x1 = (42, 148) if left else (8, 114)
        c.create_rectangle(x0, 7, x1, 66, fill="#ffffff", outline="#91a4be")
        c.create_text((x0 + x1) / 2, 36, text="Windows", fill="#17253a")
        start = round(self.portal_top.get())
        y = 7 + 59 * start / 100
        end = y + 59 * 0.55
        edge = x0 if left else x1
        bar_color = "#eab308" if self.probe_highlight == "triggered" else (
            "#94a3b8" if self.mouse_locked_var.get() or self.monitor_missing else "#16a34a"
        )
        c.create_line(edge, y, edge, end, width=4, fill=bar_color)
        x = 8 if left else 122
        phone_fill = "#64748b" if self.monitor_missing else "#2563eb"
        c.create_rectangle(x, y, x + 26, end, fill=phone_fill, outline="")
        c.create_text(x + 13, (y + end) / 2, text="ĐT", fill="#ffffff", font=("TkDefaultFont", 8, "bold"))
        self.portal_label.configure(
            text=f"Đoạn mép {start}%–{start + 55}% · giữ mép {round(self.portal_delay.get())} ms (2 góc trên/dưới an toàn)"
        )

    @staticmethod
    def _entry(panel, label, row, **options):
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", pady=2)
        entry = ttk.Entry(panel, **options)
        entry.grid(row=row, column=1, sticky="ew", padx=8, pady=2)
        return entry

    def _update(self):
        connected = bool(self.session or self.preview_process)
        saved_guid = settings.active_guid(self.saved)
        has_saved = settings.valid_guid(saved_guid)
        saved_profile = settings.get_profile(self.saved, saved_guid) if has_saved else settings.DEFAULT_PROFILE
        saved_model = str(saved_profile.get("model", "Android"))[:32]
        current_model = self.current.model[:32] if self.current else ""

        stage_text, badge_color, hint_text = describe_connection_stage(
            connected=connected,
            active=self.active,
            current_model=current_model,
            saved_model=saved_model if has_saved else "",
            has_saved=has_saved,
            paired_only=self.paired_only,
            session_failed=self.session_failed,
            mouse_locked=bool(self.mouse_locked_var.get()),
            monitor_missing=self.monitor_missing,
            test_mode=bool(self.test_mode_var.get()),
        )
        self.stage_var.set(stage_text)
        self.stage_badge.configure(background=badge_color)
        self.hint_var.set(hint_text)

        if self.current:
            self.device_label.set(f"{self.current.model} · {self.current.serial}")
        elif has_saved:
            self.device_label.set(f"Thiết bị đã nhớ: {saved_model} (tự tìm lại cổng mới qua Wi-Fi)")
        else:
            self.device_label.set("Chưa có điện thoại nào được ghép nối")

        if not self.shared_clip_var.get():
            self.clip_state_var.set("Chế độ thủ công: chỉ truyền văn bản khi bấm nút hoặc Ctrl+Alt+C / V.")
        elif self.clip_paused_var.get():
            self.clip_state_var.set("Đang TẠM DỪNG Clipboard chung — an toàn để sao chép mã OTP hoặc mật khẩu.")
        elif connected:
            self.clip_state_var.set(
                "Đang BẬT Clipboard chung: cứ Ctrl+C trên laptop hoặc Sao chép trên điện thoại là bên kia nhận văn bản."
            )
        else:
            self.clip_state_var.set(
                "Đã bật sẵn cho điện thoại này: ngay khi kết nối, sao chép văn bản ở một bên sẽ cập nhật bên kia."
            )

        for widget in (self.qr_button, self.pair_button, self.connect_button, self.find_button):
            widget.configure(state="disabled" if self.busy or connected else "normal")
        for widget in (self.left, self.right, self.portal_slider, self.resistance, self.lock_check):
            widget.configure(state="disabled" if self.busy else "normal")
        if sys.platform == "win32":
            self.monitor_combo.configure(state="disabled" if self.busy else "readonly")
            self.refresh_mon_btn.configure(state="disabled" if self.busy else "normal")
            self.test_check.configure(state="disabled" if self.busy else "normal")

        self.shared_clip_check.configure(state="disabled" if self.busy else "normal")
        self.pause_clip_check.configure(
            state="normal" if self.shared_clip_var.get() and not self.busy else "disabled"
        )
        self.remembered_button.configure(
            text=f"Kết nối lại {saved_model}" if has_saved else "Kết nối lại điện thoại",
            state="normal" if has_saved and not connected and not self.busy else "disabled",
        )
        self.confirm.configure(state="normal" if self.current and not connected and not self.busy else "disabled")
        can_manual_switch = bool(
            self.capture and connected and not self.test_mode_var.get()
            and not self.mouse_locked_var.get() and not self.monitor_missing
        )
        self.switch.configure(state="normal" if can_manual_switch else "disabled")
        self.switch.configure(text="Trả chuột về laptop" if self.active else "Chuyển chuột thử")
        self.stop.configure(state="normal" if connected and not self.busy else "disabled")
        can_clip_io = bool(self.session and not self.busy and not self.clip_paused_var.get())
        self.send.configure(state="normal" if can_clip_io else "disabled")
        self.get.configure(state="normal" if can_clip_io and not self._effective_autosync() else "disabled")
        self.compose_btn.configure(state="normal" if self.session and not self.busy else "disabled")
        self.draw_portal()

    def _submit(self, work, done):
        if self.busy or self.quitting:
            return
        self.busy = True
        self._update()
        future = self.executor.submit(work)
        future.add_done_callback(lambda completed: self.inbox.put(("task", (done, completed))))

    def _write_laptop_clipboard(self, text):
        if sys.platform == "win32":
            if self.clip_sync and self._effective_autosync():
                self.clip_sync.apply_remote(text)
                return
            from .win_clipboard import write_unicode_clipboard

            write_unicode_clipboard(text, mark_private=True)
        else:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)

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
                self.status.set(
                    "Đang điều khiển Android · Lắc chuột hoặc F12 để về."
                    if detail else "Chuột và bàn phím đã về laptop."
                )
                next_hud = "android" if detail else ("locked" if self.mouse_locked_var.get() else "ready")
                self._show_hud(next_hud, self.status.get())
            elif event == "monitor_state":
                self.monitor_missing = detail == "missing"
                self._refresh_monitor_choices(preserve_saved=True)
                if self.monitor_missing:
                    self.status.set(
                        "Màn hình ngoài của cổng mép vừa ngắt kết nối. Đã tự tạm dừng cổng mép, Clipboard chung vẫn hoạt động."
                    )
                    self._show_hud("paused", "Đã tạm dừng cổng mép do rút màn hình")
                else:
                    self.status.set("Đã nhận lại màn hình của cổng mép. Chuyển chuột qua mép hoạt động trở lại.")
                    self._show_hud("locked" if self.mouse_locked_var.get() else "ready", "Đã khôi phục màn hình cổng mép")
            elif event == "portal_probe":
                self.probe_highlight = detail
                if detail == "triggered":
                    self.status.set("✓ Thử cổng mép: Đúng đoạn kích hoạt! (Chuột vẫn được giữ an toàn ở Windows).")
                    self._show_hud("test_hit", "✓ Đoạn mép này sẽ chuyển sang điện thoại (Chuột vẫn ở Windows)")
                    self.root.after(700, self._clear_probe_highlight)
                elif detail == "corner":
                    self.status.set("Thử cổng mép: Đang ở góc an toàn trên/dưới — sẽ KHÔNG chuyển chuột nhầm tại đây.")
            elif event == "local_copy":
                if self.session and self._effective_autosync() and detail:
                    with suppress(ValueError):
                        self.session.clipboard_set(detail, quiet=True)
                        self.status.set("Clipboard chung: đã đồng bộ văn bản vừa sao chép sang điện thoại.")
            elif event == "clipboard_auto":
                if detail and self._effective_autosync():
                    self._write_laptop_clipboard(detail)
                    self.status.set("Clipboard chung: đã nhận văn bản vừa sao chép từ điện thoại.")
            elif event == "clipboard_ack":
                pass
            elif event == "compose":
                self.open_compose()
            elif event == "send_clipboard":
                self.send_clipboard()
            elif event == "get_clipboard":
                self.get_clipboard()
            elif event == "clipboard":
                if detail:
                    self._write_laptop_clipboard(detail)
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

    def _clear_probe_highlight(self):
        self.probe_highlight = None
        if self.test_mode_var.get():
            self._show_hud("test")
        self.draw_portal()

    def _start_adb(self):
        if not self.adb:
            executable, _, _ = runtime()
            self.adb = Adb(executable)
        self.adb.start()
        return self.adb

    def _show_pairing_result(self, result):
        self._hide_qr()
        paired_guid = ""
        device = result
        if isinstance(result, tuple):
            paired_guid, device = result
        self.current = device
        self.session_failed = False
        if device:
            self.paired_only = False
            if settings.valid_guid(device.guid):
                self._apply_saved_profile(device.guid)
            self.status.set("Đã nhận ra điện thoại. Bấm 'Dùng thiết bị này' để bắt đầu điều khiển và dùng Clipboard chung.")
        elif self.cancel.is_set():
            self.paired_only = False
            self.status.set("Đã hủy phiên QR. Bạn có thể quét lại hoặc nhập mã sáu số.")
        elif paired_guid:
            self.paired_only = True
            if settings.valid_guid(paired_guid):
                self.saved = settings.update_profile(self.saved, paired_guid)
                with suppress(OSError):
                    settings.write(self.saved)
            self.pairing.grid()
            self.connect_address.focus_set()
            self.status.set(
                "Đã ghép nối thành công, nhưng chưa tự thấy cổng điều khiển. "
                "Hãy điền ô 'IP:cổng kết nối' từ trang chính Gỡ lỗi không dây."
            )
        else:
            self.status.set(
                "Chưa thấy thiết bị phản hồi. Nếu điện thoại đã báo kết nối, hãy bấm 'Nhận điện thoại đang kết nối'."
            )

    def _resolve(self, adb, guid, until):
        while guid and time.monotonic() < until and not self.cancel.is_set():
            serial = adb.resolve(guid)
            if serial:
                return self._device(adb, serial, fallback_guid=guid)
            self.cancel.wait(0.4)
        return None

    @staticmethod
    def _device(adb, serial, fallback_guid=""):
        name = adb.run("shell", "getprop", "ro.product.model", serial=serial)
        guid = fallback_guid if settings.valid_guid(fallback_guid) else ""
        with suppress(RuntimeError, OSError, subprocess.TimeoutExpired):
            candidate = adb.run("shell", "getprop", "persist.adb.wifi.guid", serial=serial, timeout=4)
            if settings.valid_guid(candidate):
                guid = candidate
        return Device(serial, name[:100] or "Android", guid)

    def connect_saved(self):
        guid = settings.active_guid(self.saved)
        if not settings.valid_guid(guid):
            return
        self._apply_saved_profile(guid)
        self.cancel.clear()
        model = settings.get_profile(self.saved, guid)["model"]
        self.status.set(f"Đang tìm lại {model} trên mạng Wi-Fi nội bộ (kể cả khi IP hoặc cổng đã đổi)…")

        def work():
            return self._resolve(self._start_adb(), guid, time.monotonic() + 7)

        def done(device):
            if not device or (device.guid and device.guid != guid):
                self.pairing.grid()
                self.status.set(
                    f"Chưa tìm thấy {model} trên Wi-Fi. Hãy mở Gỡ lỗi không dây trên điện thoại hoặc nhập 'IP:cổng kết nối'."
                )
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
        self.status.set("Quét mã bằng mục 'Ghép nối thiết bị bằng mã QR' trong Gỡ lỗi không dây.")

        def work():
            adb = self._start_adb()
            until = time.monotonic() + 100
            while time.monotonic() < until and not self.cancel.is_set():
                matches = [service for service in adb.services() if service.kind == PAIRING and service.name == name]
                if self.cancel.is_set():
                    break
                if len(matches) == 1:
                    guid = adb.pair(matches[0].address, password)
                    return guid or "paired", self._resolve(adb, guid, time.monotonic() + 7)
                self.cancel.wait(0.55)
            return "", None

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
                    return guid, verified
            if direct and direct.split(":")[0] == address.split(":")[0]:
                return guid or "paired", self._device(adb, adb.connect(direct), fallback_guid=guid or "")
            return guid or "paired", self._resolve(adb, guid, time.monotonic() + 6)

        self._submit(work, self._show_pairing_result)

    def connect_known(self):
        try:
            address = endpoint(self.connect_address.get())
        except ValueError:
            self.status.set(
                "Nhập địa chỉ IP:cổng ở trang chính Gỡ lỗi không dây rồi bấm lại. Nếu chưa ghép, hãy dùng QR hoặc mã 6 số."
            )
            self.connect_address.focus_set()
            return
        self.cancel.clear()
        self.status.set("Đang kết nối tới cổng điều khiển của điện thoại…")

        def work():
            adb = self._start_adb()
            return self._device(adb, adb.connect(address))

        self._submit(work, self._show_pairing_result)

    def find_connected(self):
        self.cancel.clear()
        self.status.set("Đang kiểm tra các điện thoại đã kết nối ADB không dây…")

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
                self.status.set("Chưa thấy điện thoại nào đang kết nối ADB. Hãy kiểm tra trang Gỡ lỗi không dây trên máy.")
            else:
                picker = tk.Toplevel(self.root)
                picker.title("Chọn điện thoại")
                picker.transient(self.root)
                picker.grab_set()
                ttk.Label(picker, text="Có nhiều điện thoại trên mạng. Chọn đúng máy của bạn:", padding=10).pack()

                def choose(device):
                    picker.destroy()
                    self._show_pairing_result(device)
                    self._update()

                for device in devices:
                    ttk.Button(
                        picker, text=f"{device.model} · {device.serial}", command=lambda d=device: choose(d)
                    ).pack(fill="x", padx=10, pady=3)
                ttk.Button(picker, text="Hủy", command=picker.destroy).pack(pady=8)

        self._submit(work, done)

    def use_device(self):
        if not self.current or self.busy:
            return
        if self.test_mode_var.get():
            self.test_mode_var.set(False)
        if self.capture:
            self.capture.close()
            self.capture = None
        self._refresh_monitor_choices(preserve_saved=True)
        serial = self.current.serial
        side = self.side.get()
        want_autosync = self._effective_autosync()
        self.generation += 1
        generation = self.generation

        def notify(name, value):
            self.inbox.put((name, (generation, value)))

        def work():
            executable, server, scrcpy = runtime()
            if self.wayland:
                env = self.adb.env | {
                    "ADB": str(executable),
                    "ADB_SERVER_SOCKET": f"tcp:127.0.0.1:{self.adb.port}",
                    "SCRCPY_SERVER_PATH": str(server),
                }
                clip_flag = "--clipboard-autosync" if want_autosync else "--no-clipboard-autosync"
                self.preview_process = subprocess.Popen(
                    [str(scrcpy), "--serial=" + serial, "--no-video", "--no-audio", "--mouse=uhid",
                     "--keyboard=uhid", clip_flag, "--window-title=VietDesk - Android"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
                )
                return None
            if sys.platform == "win32":
                from .win_input import WindowsInput as Capture
            else:
                from .x11_input import X11Input as Capture
            session = Session(self.adb, serial, server, notify, clipboard_autosync=want_autosync)
            try:
                session.start()
            except Exception:
                self.session_failed = True
                raise
            self.session = session
            return Capture

        def done(controller):
            self.session_failed = False
            self.paired_only = False
            if controller:
                if not self.session or self.session.closed.is_set():
                    self.status.set("Android vừa ngắt phiên ngay sau khi mở. Hãy kiểm tra lại kết nối rồi thử lại.")
                    return
                self.capture = controller(
                    self.session,
                    side,
                    notify,
                    self.portal_top.get() / 100,
                    self.portal_delay.get() / 1000,
                    self.monitor_device,
                    locked=bool(self.mouse_locked_var.get()),
                    test_mode=False,
                )
            self._sync_local_clipboard_watcher()
            if settings.valid_guid(self.current.guid):
                self._persist_current_preferences()
                self.pairing.grid_remove()
            if self.monitor_missing:
                self.status.set(
                    "Đã kết nối Clipboard chung, nhưng màn hình đã chọn cho cổng mép đang ngắt kết nối nên chuyển chuột tạm dừng."
                )
            elif controller:
                self.status.set("Đã kết nối! Đẩy chuột vào cổng mép để sang điện thoại, sao chép văn bản để dùng Clipboard chung.")
                self._show_hud("locked" if self.mouse_locked_var.get() else "ready")
            else:
                self.status.set("Dùng cửa sổ điều khiển scrcpy để thao tác Android.")

        self._submit(work, done)

    def switch_input(self):
        if self.capture and not self.test_mode_var.get() and not self.mouse_locked_var.get():
            self.capture.switch()

    def _show_hud(self, state, message=""):
        if sys.platform != "win32":
            return
        try:
            if self.hud is None:
                from .hud import WindowsHud

                self.hud = WindowsHud(self.root)
            self.hud.show(state, self.side.get(), self.portal_top.get() / 100, message, self.monitor_device)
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
        if not self.session or self.clip_paused_var.get():
            return
        try:
            self.session.clipboard_set(self.root.clipboard_get(), quiet=False)
            self.status.set("Đang gửi văn bản từ laptop sang Android…")
        except (tk.TclError, ValueError) as error:
            self.status.set("Clipboard laptop không có văn bản." if isinstance(error, tk.TclError) else str(error))

    def get_clipboard(self):
        session = self.session
        if not session or self.clip_paused_var.get():
            return
        if self._effective_autosync():
            self.status.set("Clipboard chung đang bật — văn bản sao chép trên điện thoại sẽ tự cập nhật sang laptop.")
            if self.active:
                self._show_hud("android", "Clipboard chung đang tự đồng bộ hai chiều")
            return
        try:
            session.clipboard_get()
        except RuntimeError as error:
            self.status.set(str(error))
            return
        self.status.set("Đang lấy clipboard từ Android…")

        def timeout():
            if self.session is session and session.expire_clipboard_request():
                self.status.set("Android chưa trả clipboard. Mở khóa điện thoại hoặc sao chép lại trên điện thoại.")

        self.root.after(4000, timeout)

    def _forget_running(self):
        if self.clip_sync:
            self.clip_sync.close()
            self.clip_sync = None
        if self.capture:
            if self.test_mode_var.get() and sys.platform == "win32":
                self.capture.set_session(None)
            else:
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
        if self.hud and not self.test_mode_var.get():
            self.hud.close()
        self._submit(lambda: self._close_running(*running), lambda _: self.status.set("Đã dừng phiên điều khiển."))

    def quit(self):
        if self.quitting:
            return
        self.quitting = True
        self.cancel.set()
        if self.clip_sync:
            self.clip_sync.close()
            self.clip_sync = None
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
