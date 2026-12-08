"""VietDesk user interface. ADB starts only after an explicit pairing or connect action."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import qrcode

from .adb import Adb, PAIRING, endpoint, qr_invitation, usb_profile_guid
from .actions import AndroidActions
from .dnd import DndGuard
from .gestures import PORTAL_SPAN
from .media_bridge import MediaBridge
from .notifications import NotificationPoller
from .runtime import runtime
from .session import Session
from .telemetry import DeviceTelemetry, LowBatteryTracker, fetch_telemetry
from . import desk_ui, preview, settings, theme


OTP_LIFETIME = 45
PREVIEW_GUIDE = "Bấm, kéo, cuộn hoặc gõ trực tiếp trong cửa sổ điện thoại. Chuột phải để quay lại."
PREVIEW_PERMISSION_GUIDE = (
    "Android đang chặn chuột và bàn phím. Trên Redmi/HyperOS, bật Gỡ lỗi USB (Cài đặt bảo mật) "
    "trong Tùy chọn nhà phát triển, rồi mở lại cửa sổ điều khiển."
)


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
            theme.SELECTED,
            "Chuột và bàn phím đang gửi sang điện thoại. Lắc nhanh chuột trái–phải hoặc bấm F12 để quay về laptop.",
        )
    if connected:
        if monitor_missing:
            return (
                f"Đã kết nối · Tạm dừng cổng mép ({name})",
                theme.DANGER_BG,
                "Màn hình đã chọn cho cổng mép vừa ngắt kết nối nên chuyển chuột tự tạm dừng. "
                "Clipboard chung vẫn hoạt động. Hãy cắm lại màn hình ngoài hoặc chọn màn hình khác.",
            )
        if test_mode:
            return (
                f"Đã kết nối · Đang thử cổng mép ({name})",
                theme.SELECTED,
                "Rê chuột chạm vào đoạn cổng mép để kiểm tra vị trí kích hoạt — chuột vẫn giữ nguyên ở Windows.",
            )
        if mouse_locked:
            return (
                f"Đã kết nối · Khóa chuột ở laptop ({name})",
                theme.SOFT,
                "Đã tạm khóa cổng mép để kéo cửa sổ, làm Excel hoặc chơi game. Clipboard chung vẫn hoạt động.",
            )
        return (
            f"Đã kết nối · Sẵn sàng ({name})",
            theme.SELECTED,
            "Đẩy chuột vào cổng mép đã chọn để sang điện thoại. Nếu sang điện thoại mà con trỏ không di chuyển "
            "trên Redmi/HyperOS, hãy bật thêm 'Gỡ lỗi USB (Cài đặt bảo mật)' trong Tùy chọn nhà phát triển.",
        )
    if session_failed and (current_model or has_saved):
        return (
            f"Đã ghép · Thiếu quyền điều khiển ({name})",
            theme.DANGER_BG,
            "Laptop đã thấy điện thoại nhưng chưa mở được kênh chuột/phím. Bước còn thiếu: mở khóa màn hình Redmi "
            "và bật Gỡ lỗi không dây cùng Gỡ lỗi USB (Cài đặt bảo mật) trong Tùy chọn nhà phát triển. "
            + ("Sau đó chọn Dùng thiết bị này." if current_model else "Sau đó chọn Kết nối lại."),
        )
    if current_model:
        return (
            f"Đã ghép · Chờ bật điều khiển ({current_model})",
            theme.SOFT,
            "Đã xác nhận kết nối ADB với điện thoại nhưng phiên điều khiển chưa chạy. "
            "Bước còn thiếu: bấm nút 'Dùng thiết bị này' bên dưới để bật chuột, phím và clipboard chung.",
        )
    if paired_only:
        return (
            "Đã ghép · Chưa có cổng điều khiển",
            theme.SOFT,
            "Redmi đã báo Đã ghép nối, nhưng Wi-Fi chặn tự tìm cổng điều khiển. "
            "Bước còn thiếu: nhập địa chỉ IP:cổng ở trang chính Gỡ lỗi không dây (khác cổng ghép 6 số) vào ô 'IP:cổng kết nối' rồi bấm 'Kết nối thiết bị đã ghép'.",
        )
    if has_saved:
        return (
            f"Đã ghép ({saved_model}) · Chưa kết nối",
            theme.SOFT,
            f"Đã lưu ghép nối với {saved_model}, nhưng hiện chưa nối phiên Wi-Fi. "
            f"Bước còn thiếu: bật Gỡ lỗi không dây trên điện thoại (cùng mạng Wi-Fi) rồi bấm 'Kết nối lại {saved_model}'.",
        )
    if test_mode:
        return (
            "Chưa ghép nối · Đang thử cổng mép",
            theme.SELECTED,
            "Đang thử đoạn mép kích hoạt ngay trên Windows. Chuột luôn giữ ở máy tính.",
        )
    return (
        "Chưa ghép nối",
        theme.SOFT,
        "Mở Tùy chọn nhà phát triển → Gỡ lỗi không dây trên điện thoại, sau đó bấm 'Hiện QR ghép nối' để bắt đầu.",
    )


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("VietDesk")
        if sys.platform == "win32":
            with suppress(tk.TclError):
                root.iconbitmap(default=str(Path(__file__).with_name("vietdesk.ico")))
        self.root.minsize(660, 480)
        width = min(1090, max(660, root.winfo_screenwidth() - 90))
        height = min(790, max(480, root.winfo_screenheight() - 110))
        self.root.geometry(f"{width}x{height}")
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vietdesk-setup")
        self.bg_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vietdesk-bg")
        self.inbox = SimpleQueue()
        self.busy = False
        self.cancel = threading.Event()
        self.qr = None
        self.qr_connected = False
        self.adb = None
        self.current = None
        self.session = None
        self.capture = None
        self.clip_sync = None
        self.preview_process = None
        self.preview_input_denied = None
        self.media = MediaBridge()
        self.dnd_guard = DndGuard()
        self.notif_poller = NotificationPoller()
        self.low_batt_tracker = LowBatteryTracker()
        self.telemetry = DeviceTelemetry()
        self.telemetry_inflight = False
        self.notif_inflight = False
        self.next_telemetry_at = 0.0
        self.next_notif_at = 0.0
        self.latest_otp = ""
        self.otp_deadline = 0.0
        self.otp_clipboard_sequence = None
        self.tray = None
        self.shelf = None
        self.web = None
        self.web_dialog = None
        self.camera_dialog = None
        self.outage = None
        self.reconnect = None
        self.host_panel = None
        self.host_dialog = None
        self.host_device = None
        self.host_after_pair = False
        self.region_selecting = False
        self.pending = None
        self.drag_offset = None
        self.generation = 0
        self.active = False
        self.quitting = False
        self.paired_only = False
        self.session_failed = False
        self.monitor_missing = False
        self.probe_highlight = None
        self.saved = settings.read()
        self.selected_saved_guid = settings.active_guid(self.saved)
        self.saved_device_guids = ()
        self.hud = None
        self.compose = None
        self.wayland = sys.platform == "linux" and (
            os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY")))

        initial_profile = settings.get_profile(self.saved)
        self.status = tk.StringVar(value="Sẵn sàng thiết lập kết nối với điện thoại.")
        self.stage_var = tk.StringVar()
        self.hint_var = tk.StringVar()
        self.map_state = "Chưa kết nối"
        self._portal_rendered = None
        self.device_label = tk.StringVar(value="Chưa chọn thiết bị")
        self.telemetry_var = tk.StringVar(value="")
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
        self.screen_off_var = tk.BooleanVar(value=False)
        self.preview_audio_var = tk.BooleanVar(value=initial_profile["preview_audio"])
        self.auto_dnd_var = tk.BooleanVar(value=initial_profile["auto_dnd"])
        self.notif_sync_var = tk.BooleanVar(value=initial_profile["notif_sync"])
        self.proximity_var = tk.BooleanVar(value=False)
        self.auto_reconnect_var = tk.BooleanVar(value=initial_profile["auto_reconnect"])
        self.prefer_usb_var = tk.BooleanVar(value=initial_profile["prefer_usb"])

        theme.apply(root)
        self._layout()
        self._refresh_monitor_choices(preserve_saved=True)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        if sys.platform == "win32":
            from .tray import WindowsTray

            try:
                self.tray = WindowsTray(self.show_window, self.tray_options, self.root.after_idle)
                self.root.bind("<Unmap>", self._on_minimize, add="+")
                self.tray.add_shortcut(0x53, self.copy_screenshot)
                self.tray.add_shortcut(0x51, self.select_vietqr)
                self.tray.add_shortcut(0x50, self.send_clipboard_image)
                self.tray.add_shortcut(0x44, self.pull_latest_photo)
                self.tray.add_shortcut(0x52, self.toggle_recording)
            except OSError:
                pass
        self.root.after(55, self._poll)

    def _layout(self):
        desk_ui.build(self)
        self._update()

    def _scroll(self, event):
        if event.widget.winfo_toplevel() is not self.root or isinstance(event.widget, ttk.Combobox):
            return
        if event.num in (4, 5):
            steps = -1 if event.num == 4 else 1
        else:
            steps = -int(event.delta / 120)
        if steps:
            self.viewport.yview_scroll(steps, "units")

    def show_window(self):
        if not self.quitting:
            self.root.deiconify()
            self.root.lift()

    def _on_minimize(self, event):
        if event.widget is self.root and self.tray and self.root.state() == "iconic":
            self.root.withdraw()

    def _proximity_changed(self):
        self.outage = None
        if self.proximity_var.get():
            self.status.set("Đã bật tự khóa khi mất phiên điện thoại liên tục 30 giây.")

    def _check_outage(self):
        if self.outage is None or not self.proximity_var.get() or self.quitting:
            return
        if self.session or self.preview_process:
            self.outage = None
            return
        outage = self.outage
        start, adb, serial = outage

        def probe():
            try:
                adb.run("shell", "true", serial=serial, timeout=2.5)
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                return False
            return True

        if self.busy:
            self.root.after(3500, self._check_outage)
            return

        def done(reachable):
            if self.outage is not outage:
                return
            if reachable:
                self.outage = None
            elif time.monotonic() - start >= 30:
                self.outage = None
                import ctypes

                if not ctypes.windll.user32.LockWorkStation():
                    self.status.set("Windows không khóa được phiên làm việc.")
            else:
                self.root.after(3500, self._check_outage)

        future = self.executor.submit(probe)
        future.add_done_callback(lambda result: self.inbox.put(("task_untracked", (done, result))))

    def tray_options(self):
        connected = bool(self.session or self.preview_process)
        media = getattr(self, "media", None)
        latest_otp = getattr(self, "latest_otp", "")
        items = [
            ("Mở VietDesk", self.show_window),
            (("Đóng cửa sổ điện thoại" if self.preview_process else "Xem và điều khiển"),
             self.toggle_preview if self.current and not self.busy else None),
        ]
        if media is not None:
            items.append((
                "Tắt âm thanh ĐT trên PC" if media.is_audio_running() else "Nghe âm thanh ĐT trên PC",
                self.toggle_audio_bridge if self.current and not self.busy else None,
            ))
            items.append((
                "Dừng quay màn hình ĐT" if media.is_recording() else "Quay màn hình ĐT (Ctrl+Alt+R)",
                self.toggle_recording if self.current and not self.busy else None,
            ))
            items.append((
                "Lấy ảnh mới nhất từ ĐT (Ctrl+Alt+D)",
                self.pull_latest_photo if self.current and not self.busy else None,
            ))
        if latest_otp:
            items.append(("Chép mã OTP vừa nhận", self.copy_latest_otp))
        if getattr(self, "host_panel", None):
            items.append(("Mở Bảng hiệu năng", self.open_host_panel))
            items.append(("Dừng chia sẻ Bảng hiệu năng", self.close_host_panel))
        items.extend([
            ("Mở khóa chuột ở laptop" if self.mouse_locked_var.get() else "Khóa chuột ở laptop",
             lambda: self._toggle_setting(self.mouse_locked_var, self.on_mouse_lock_changed)),
            ("Tiếp tục Clipboard chung" if self.clip_paused_var.get() else "Tạm dừng Clipboard chung",
             (lambda: self._toggle_setting(self.clip_paused_var, self.on_clipboard_pause_changed))
             if not self.busy else None),
            ("Ngắt kết nối", self.stop_session if connected and not self.busy else None),
            ("Thoát hẳn", self.quit),
        ])
        return items

    @staticmethod
    def _toggle_setting(variable, handler):
        variable.set(not variable.get())
        handler()

    def _start_portal_drag(self, event):
        if not self.busy and "phone" in self.portal_map.gettags("current"):
            self.drag_offset = event.y - (desk_ui.MAP_TOP + desk_ui.MAP_HEIGHT * self.portal_top.get() / 100)

    def _drag_portal(self, event):
        if self.drag_offset is None:
            return
        self.side.set("left" if event.x < self.portal_map.winfo_width() / 2 else "right")
        position = (event.y - self.drag_offset - desk_ui.MAP_TOP) * 100 / desk_ui.MAP_HEIGHT
        self.portal_top.set(max(5, min(70, round(position))))
        self.draw_portal()
        self._push_capture_config()

    def _end_portal_drag(self, _event):
        if self.drag_offset is not None:
            self.drag_offset = None
            self.on_layout_changed()

    def _target_guid(self):
        if self.current:
            return self.current.guid
        return self.selected_saved_guid or settings.active_guid(self.saved)

    def _persist_current_preferences(self, last_endpoint=None):
        guid = self._target_guid()
        if not settings.valid_guid(guid):
            return
        existing = settings.get_profile(self.saved, guid)
        model = self.current.model if self.current else existing["model"]
        endpoint_val = existing.get("last_endpoint", "") if last_endpoint is None else last_endpoint
        self.saved = settings.update_profile(
            self.saved,
            guid,
            model=model,
            monitor=self.monitor_device,
            side=self.side.get(),
            portal_top=round(self.portal_top.get()),
            portal_delay=round(self.portal_delay.get()),
            shared_clipboard=bool(self.shared_clip_var.get()),
            preview_audio=bool(self.preview_audio_var.get()),
            auto_dnd=bool(self.auto_dnd_var.get()),
            notif_sync=bool(self.notif_sync_var.get()),
            auto_reconnect=bool(self.auto_reconnect_var.get()),
            prefer_usb=bool(self.prefer_usb_var.get()),
            last_endpoint=endpoint_val,
        )
        self.selected_saved_guid = guid
        with suppress(OSError):
            settings.write(self.saved)

    def _apply_saved_profile(self, guid):
        profile = settings.get_profile(self.saved, guid) if settings.valid_guid(guid) else settings.DEFAULT_PROFILE
        self.side.set(profile["side"])
        self.portal_top.set(profile["portal_top"])
        self.portal_delay.set(profile["portal_delay"])
        self.shared_clip_var.set(profile["shared_clipboard"])
        self.preview_audio_var.set(profile.get("preview_audio", False))
        self.auto_dnd_var.set(profile.get("auto_dnd", False))
        self.notif_sync_var.set(profile.get("notif_sync", False))
        self.auto_reconnect_var.set(profile["auto_reconnect"])
        self.prefer_usb_var.set(profile["prefer_usb"])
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
        if self.preview_process:
            return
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
            "Đã tạm dừng chia sẻ clipboard."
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
        old_session = self.session
        if self.capture:
            if sys.platform == "win32":
                old_session.post("release")
                self.capture.set_session(None)
                self.active = False
            elif self.active:
                self.capture.switch()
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
            try:
                new_session.start()
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
                return error
            return new_session

        def done(new_session):
            if isinstance(new_session, Exception):
                session, window = self._forget_running()
                self.executor.submit(self._close_running, session, window)
                self.session_failed = True
                raise new_session
            if generation != self.generation or new_session.closed.is_set():
                self.executor.submit(new_session.close)
                return
            self.session = new_session
            new_session.set_clipboard_paused(bool(self.clip_paused_var.get()))
            if self.capture:
                self.capture.notify = notify
                self.capture.set_session(new_session)
            self._sync_local_clipboard_watcher()
            self.status.set(status_message)
            hud_state = "paused" if self.clip_paused_var.get() else ("locked" if self.mouse_locked_var.get() else "ready")
            self._show_hud(hud_state, status_message)

        self._submit(work, done, lambda result: result.close() if isinstance(result, Session) else None)

    def toggle_pairing(self):
        if self.pairing.winfo_manager():
            if self.qr is not None:
                self.cancel_qr()
            self.pairing.grid_remove()
        else:
            self._open_pairing()

    def _open_pairing(self):
        self.pairing.grid()
        self.pair_tabs.select(0)
        self.viewport.yview_moveto(0)
        self.qr_button.focus_set()

    def _show_pair_recovery(self):
        self.pairing.grid()
        self.pair_tabs.select(self.pair_recovery)
        self.viewport.yview_moveto(0)
        self.connect_address.focus_set()

    def draw_portal(self, *_):
        c = self.portal_map
        delay = f"{round(self.portal_delay.get())} ms"
        if self.delay_label.cget("text") != delay:
            self.delay_label.configure(text=delay)
        width = c.winfo_width()
        if width <= 1:
            return

        width = max(300, width)
        left = self.side.get() == "left"
        start = round(self.portal_top.get())
        bar_color = theme.ACCENT
        if self.probe_highlight == "triggered":
            bar_color = theme.TEXT
        elif self.mouse_locked_var.get() or self.monitor_missing or self.preview_process:
            bar_color = theme.MUTED

        render_key = (width, left, start, bar_color, self.map_state)
        previous = self._portal_rendered
        if render_key == previous:
            return
        center = width // 2
        half = min(137, (width - 152) // 2)
        x0, x1 = center - half, center + half
        top = desk_ui.MAP_TOP
        overlay = "portal_overlay"
        if previous is None or previous[0] != width:
            c.delete("all")
            self._draw_portal_background(width, x0, x1)
        else:
            c.delete(overlay)

        y = top + desk_ui.MAP_HEIGHT * start / 100
        end = y + desk_ui.MAP_HEIGHT * PORTAL_SPAN
        edge = x0 if left else x1
        middle = (y + end) / 2
        x = edge - 70 if left else edge + 18
        c.create_line(edge, middle, x + 26, middle, dash=(3, 3), fill=bar_color, width=2, tags=overlay)
        c.create_line(edge, y, edge, end, width=7, capstyle=tk.ROUND, fill=bar_color, tags=overlay)
        phone = (overlay, "phone")
        desk_ui.rounded_box(c, x, middle - 42, x + 52, middle + 42, 9, fill=theme.SELECTED,
                            outline=theme.OUTLINE, width=2, tags=phone)
        c.create_line(x + 19, middle - 35, x + 33, middle - 35, fill=theme.ACCENT, tags=phone)
        c.create_text(x + 26, middle, text="Android", fill=theme.TEXT,
                      font=("TkDefaultFont", 8, "bold"), tags=phone)
        text = f"Vạch xanh · {start}%–{start + round(PORTAL_SPAN * 100)}%"
        c.create_text(12, 17, text=text, fill=theme.MUTED, anchor="w", tags=overlay)
        status = c.create_text(width - 15, 17, text=self.map_state, fill=theme.ACCENT, anchor="e",
                               font=("TkDefaultFont", 9, "bold"), tags=overlay)
        left, top, right, bottom = c.bbox(status)
        pill = desk_ui.rounded_box(c, left - 7, top - 3, right + 7, bottom + 3, 8,
                                   fill=theme.SELECTED, outline="", tags=overlay)
        c.tag_lower(pill, status)
        self.portal_label.configure(text=text)
        self._portal_rendered = render_key

    def _draw_portal_background(self, width, x0, x1):
        c = self.portal_map
        desk_ui.rounded_box(c, 0, 0, width - 1, 227, 13, fill=theme.BACKGROUND, outline=theme.OUTLINE)
        for x in range(14, width - 10, 16):
            for y in range(14, 219, 16):
                c.create_line(x, y, x + 1, y + 1, fill=theme.OUTLINE)
        top, bottom = desk_ui.MAP_TOP, desk_ui.MAP_TOP + desk_ui.MAP_HEIGHT
        desk_ui.rounded_box(c, x0, top, x1, bottom, 10, fill=theme.SOFT, outline=theme.OUTLINE, width=2)
        desk_ui.rounded_box(c, x0 - 8, bottom, x1 + 8, bottom + 7, 3, fill=theme.OUTLINE, outline="")
        center = width // 2
        c.create_text(center, top + 49, text="Laptop", fill=theme.TEXT, font=("TkDefaultFont", 12, "bold"))
        c.create_text(center, top + 70, text="Màn hình máy tính", fill=theme.MUTED)
        c.create_text(center, 214, text="Kéo điện thoại để đổi vị trí", fill=theme.MUTED)

    def _update(self):
        connected = bool((self.session and not self.session.closed.is_set()) or self.preview_process)
        saved_guid = self.selected_saved_guid or settings.active_guid(self.saved)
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
        self.stage_var.set(stage_text.split(" · ", 1)[0].split(" (", 1)[0])
        badge_text = {theme.SELECTED: theme.ACCENT, theme.DANGER_BG: theme.DANGER}.get(badge_color, theme.MUTED)
        self.stage_badge.configure(background=badge_color, foreground=badge_text)
        self.map_state = "Chuột đang ở điện thoại" if self.active else (
            "Chuột đang ở laptop" if connected else "Chưa kết nối"
        )
        self.hint_var.set(hint_text)

        if self.current:
            self.device_label.set(self.current.model)
        elif has_saved:
            self.device_label.set(f"Thiết bị đã nhớ · {saved_model}")
        else:
            self.device_label.set("Chưa có điện thoại nào được ghép nối")
        self._update_saved_device_picker(saved_guid, connected)

        badge = self.telemetry.badge_text() if connected else ""
        self.telemetry_var.set(badge)
        low_battery = connected and (self.telemetry.battery_percent is not None
                                     and self.telemetry.battery_percent < 15)
        self.telemetry_label.configure(style="Danger.Card.TLabel" if low_battery else "Muted.Card.TLabel")
        if badge:
            self.telemetry_label.pack(fill="x", before=self.device_hint_label)
        else:
            self.telemetry_label.pack_forget()
        if self.tray:
            tip = f"VietDesk · {self.current.model}" + (f" ({badge})" if badge else "") if (connected and self.current) else "VietDesk"
            with suppress(OSError):
                self.tray.update_tooltip(tip)

        if self.clip_paused_var.get():
            self.clip_state_var.set("Đang tạm dừng chia sẻ.")
        elif not self.shared_clip_var.get():
            self.clip_state_var.set("Dùng các nút bên dưới để gửi hoặc lấy văn bản.")
        elif self.session and not self.session.closed.is_set():
            self.clip_state_var.set("Sao chép ở một máy, dán ở máy kia.")
        else:
            self.clip_state_var.set("Chia sẻ tự động khi điện thoại kết nối.")

        for widget in (self.qr_button, self.pair_button, self.connect_button, self.find_button, self.usb_bridge_button):
            widget.configure(state="disabled" if self.busy or connected else "normal")
        for widget in (self.left, self.right, self.portal_slider, self.resistance, self.lock_check):
            widget.configure(state="disabled" if self.busy else "normal")
        if sys.platform == "win32":
            self.monitor_combo.configure(state="disabled" if self.busy else "readonly")
            self.refresh_mon_btn.configure(state="disabled" if self.busy else "normal")
            self.test_check.configure(state="disabled" if self.busy or self.preview_process else "normal")
            self.notif_sync_check.configure(state="disabled" if self.busy else "normal")
        self.auto_dnd_check.configure(state="disabled" if self.busy else "normal")

        self.shared_clip_check.configure(state="disabled" if self.busy else "normal")
        self.pause_clip_check.configure(
            state="normal" if not self.busy else "disabled"
        )
        self.remembered_button.configure(
            text=f"Kết nối lại {saved_model}" if has_saved else "Kết nối lại điện thoại",
            state="normal" if has_saved and not connected and not self.busy else "disabled",
        )
        self.confirm.configure(state="normal" if self.current and not connected and not self.busy else "disabled")
        can_manual_switch = bool(
            self.capture and connected and not self.preview_process and not self.busy and not self.test_mode_var.get()
            and not self.mouse_locked_var.get() and not self.monitor_missing
        )
        switch_command = self.switch_input
        switch_text = "Đưa chuột về laptop" if self.active else "Chuyển sang điện thoại"
        if self.active:
            help_text = "Chuột đang ở điện thoại. Nhấn F12 hoặc lắc chuột để về laptop."
        elif self.preview_process:
            help_text = "Đóng cửa sổ điện thoại để tiếp tục chuyển chuột qua mép."
        elif self.monitor_missing:
            help_text = "Mở Cài đặt để chọn màn hình đang kết nối."
        elif self.test_mode_var.get():
            help_text = "Chạm vạch trên mép màn hình để thử. Chuột vẫn ở laptop."
        elif self.mouse_locked_var.get():
            help_text = "Chuột đang được giữ ở laptop. Mở khóa để chuyển sang điện thoại."
            if connected and not self.busy:
                can_manual_switch = True
                switch_text = "Mở khóa chuột"
                switch_command = self.lock_check.invoke
        elif connected:
            help_text = "Chuột đang ở laptop. Bấm nút hoặc giữ chuột trên mép đã chọn."
        else:
            help_text = "Kết nối điện thoại để dùng chuột và bàn phím."
            if not self.busy:
                can_manual_switch = True
                if self.current:
                    switch_text, switch_command = "Dùng thiết bị này", self.use_device
                elif has_saved:
                    switch_text, switch_command = "Kết nối lại", self.connect_saved
                else:
                    switch_text, switch_command = "Ghép điện thoại", self._open_pairing
        self.portal_help.set(help_text)
        self.handoff_command = switch_command
        self.switch.configure(
            state="normal" if can_manual_switch else "disabled",
            text=switch_text,
        )
        self.auto_reconnect_check.configure(state="normal" if has_saved and not self.busy else "disabled")
        self.prefer_usb_check.configure(state="normal" if has_saved and not self.busy else "disabled")
        stopping = connected or self.reconnect is not None
        self.stop.configure(state="normal" if self.reconnect or (connected and not self.busy) else "disabled")
        primary = self.stop if stopping else self.confirm if self.current else self.remembered_button if has_saved else None
        for button in (self.remembered_button, self.confirm, self.stop):
            if button is not primary:
                button.surface.pack_forget()
            elif not button.surface.winfo_manager():
                order = {"before": self.otp_button} if self.otp_button.winfo_manager() else {}
                button.surface.pack(anchor="w", pady=(8, 0), **order)
        can_media = bool(self.current and self.adb and not self.busy)
        for button in self.android_tools:
            button.configure(state="normal" if can_media else "disabled")
        if sys.platform == "win32":
            self.host_panel_button.configure(state="normal" if self.host_dialog or not self.busy else "disabled")
        self.preview_button.configure(
            text="Đóng cửa sổ điện thoại" if self.preview_process else "Xem và điều khiển",
            state="normal" if can_media else "disabled",
        )
        self.audio_button.configure(
            text="Tắt âm thanh điện thoại" if self.media.is_audio_running() else "Nghe âm thanh điện thoại",
            state="normal" if can_media else "disabled",
        )
        self.record_button.configure(
            text="Dừng quay màn hình" if self.media.is_recording() else "Quay màn hình điện thoại",
            state="normal" if can_media else "disabled",
        )
        self.camera_button.configure(
            text="Đóng camera điện thoại" if self.media.is_camera_running() else "Camera / Webcam",
            state="normal" if can_media else "disabled",
        )
        if self.latest_otp:
            self.otp_button.configure(text="Chép mã OTP")
            if not self.otp_button.winfo_manager():
                self.otp_button.pack(anchor="w", pady=(7, 0))
        elif self.otp_button.winfo_manager():
            self.otp_button.pack_forget()
        can_clip_io = bool(self.session and not self.busy and not self.clip_paused_var.get())
        self.send.configure(state="normal" if can_clip_io else "disabled")
        self.get.configure(state="normal" if can_clip_io and not self._effective_autosync() else "disabled")
        self.compose_btn.configure(state="normal" if can_clip_io else "disabled")
        self.draw_portal()

    def _submit(self, work, done, discard=None):
        if self.busy or self.quitting:
            return
        self.busy = True
        self._update()
        future = self.executor.submit(work)
        # Clean up a native process if the window closes before its result reaches Tk.
        self.pending = (future, discard)
        future.add_done_callback(lambda completed: self.inbox.put(("task", (done, completed))))

    def _write_laptop_clipboard(self, text):
        if sys.platform == "win32":
            if self.clip_sync and self._effective_autosync():
                self.clip_sync.apply_remote(text)
                return
            from .win_clipboard import write_unicode_clipboard

            write_unicode_clipboard(text, owner=self.root.winfo_id(), mark_private=True)
        else:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)

    def _poll(self):
        while True:
            try:
                event, value = self.inbox.get_nowait()
            except Empty:
                break
            if event in ("task", "task_untracked"):
                done, future = value
                if event == "task":
                    self.busy = False
                    self.pending = None
                try:
                    done(future.result())
                except (RuntimeError, OSError, ValueError, ImportError, subprocess.TimeoutExpired) as error:
                    self.status.set(str(error))
                    if self.qr:
                        self._hide_qr()
                self._update()
                continue
            if event == "web_command":
                self._handle_web_command(*value)
                continue
            if event == "bg_telemetry":
                self.telemetry_inflight = False
                gen, info = value
                if gen == self.generation and info is not None:
                    self.telemetry = info
                    if self.low_batt_tracker.should_warn(info):
                        msg = f"Pin điện thoại còn {info.battery_percent}% (chưa cắm sạc)."
                        self.status.set(msg)
                        if self.tray:
                            with suppress(OSError):
                                self.tray.notify_balloon("VietDesk · Cảnh báo pin yếu", msg)
                    self._update()
                continue
            if event == "bg_notifs":
                self.notif_inflight = False
                gen, poller, payload = value
                if (gen == self.generation and poller is self.notif_poller
                        and self.notif_sync_var.get() and payload is not None):
                    self._apply_polled_notifications(*payload)
                    self._update()
                continue
            generation, detail = value
            if generation != self.generation:
                continue
            if event == "qr_progress":
                if self.qr is not None and not self.cancel.is_set():
                    self.qr_display.grid_remove()
                    self._qr_feedback("Đang ghép nối", "Đã nhận lượt quét. Đang xác minh điện thoại.")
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
            elif event == "display_change":
                self._refresh_monitor_choices(preserve_saved=True)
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
            elif event == "screenshot":
                self.copy_screenshot()
            elif event == "select_vietqr":
                self.select_vietqr()
            elif event == "send_clipboard_image":
                self.send_clipboard_image()
            elif event == "pull_latest_photo":
                self.pull_latest_photo()
            elif event == "toggle_record":
                self.toggle_recording()
            elif event == "clipboard":
                if self.clip_paused_var.get():
                    continue
                if detail:
                    self._write_laptop_clipboard(detail)
                    self.status.set("Đã lấy văn bản từ Android. Bạn có thể dán trên laptop.")
                    if self.active:
                        self._show_hud("android", "Đã lấy clipboard từ Android · Lắc chuột để về")
                else:
                    self.status.set("Android không trả về văn bản. Clipboard laptop vẫn như cũ.")
            elif event == "lost":
                self.status.set(detail)
                self.generation += 1
                guid = self.current.guid if self.current else ""
                session, window = self._forget_running()
                self._queue_reconnect(guid)
                if window:
                    self.executor.submit(self._close_running, None, window)
                if session and sys.platform == "win32" and self.proximity_var.get():
                    self.outage = (time.monotonic(), session.adb, session.serial)
                    self.root.after(3500, self._check_outage)
                self._show_hud("lost", "Mất kết nối Android · Chuột đã về laptop")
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
        if self.latest_otp and time.monotonic() >= self.otp_deadline:
            self.latest_otp = ""
            self._update()
        if self.preview_process:
            denied = self.preview_input_denied is not None and self.preview_input_denied.is_set()
            code = self.preview_process.poll()
            if code is not None:
                guid = self.current.guid if self.current else ""
                self.preview_process = self.preview_input_denied = None
                self._pause_portal_for_preview(False)
                if not self.session:
                    self._release_saved_device()
                    self._mark_qr_disconnected()
                    if code:
                        self._queue_reconnect(guid)
                status = (f"scrcpy đã kết thúc (mã {code}). Kiểm tra kết nối với điện thoại."
                          if code else "Cửa sổ điện thoại đã đóng.")
                self.status.set(PREVIEW_PERMISSION_GUIDE if denied else status)
                self._update()
            elif denied:
                self.preview_input_denied = None
                self.status.set(PREVIEW_PERMISSION_GUIDE)
        if self.web and self.web.expired():
            self.close_web_companion()
            self.status.set("Phiên Phụ kiện Web đã hết hạn.")
        if self.host_panel and self.host_panel.expired():
            self.close_host_panel()
            self.status.set("Phiên Bảng hiệu năng đã hết hạn.")
        elif self.host_panel and self.host_panel.display and self.host_panel.display.expired():
            self.stop_display_share()
            self.status.set("Đã ngắt Display 3 sau khi chờ điện thoại kết nối lại.")
        self._tick_reconnect()
        self._tick_background_monitors()
        self.root.after(30 if self.web else 35 if self.active else 80, self._poll)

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

    def _show_pairing_result(self, result, *, from_qr=False):
        self._hide_qr()
        if from_qr and self.cancel.is_set():
            self._qr_feedback("Đã hủy ghép nối", "Chọn Hiện QR ghép nối để thử lại.")
            self.status.set("Đã hủy phiên QR.")
            return
        if isinstance(result, Exception):
            self._qr_feedback("Chưa ghép được bằng QR", "Nếu điện thoại đã bật Gỡ lỗi không dây, thử Nhập mã 6 số.",
                              tone="Danger")
            raise result
        paired_guid = ""
        device = result
        if isinstance(result, tuple):
            paired_guid, device = result
        if from_qr and (not settings.valid_guid(paired_guid) or not device or device.guid != paired_guid):
            device = None
        self.current = device
        self.session_failed = False
        if device:
            self.paired_only = False
            self._apply_saved_profile(device.guid)
            if self.host_after_pair:
                self.host_after_pair = False
                self.pairing.grid_remove()
                self._open_host_for(self.adb, device)
                return
            if from_qr:
                self.use_device(from_qr=True)
                return
            self.status.set("Kiểm tra tên điện thoại rồi bấm Dùng thiết bị này để bắt đầu điều khiển.")
            self.pairing.grid_remove()
            self.show_desk_page("device")
            self.root.after_idle(self.confirm.focus_set)
        elif self.cancel.is_set():
            self.paired_only = False
            self.status.set("Đã hủy phiên QR. Bạn có thể quét lại hoặc nhập mã sáu số.")
        elif paired_guid:
            self.paired_only = True
            if settings.valid_guid(paired_guid):
                self.saved = settings.update_profile(self.saved, paired_guid)
                self.selected_saved_guid = paired_guid
                with suppress(OSError):
                    settings.write(self.saved)
            message = "VietDesk chưa xác minh được cổng kết nối. Lấy IP và cổng ở trang chính Gỡ lỗi không dây."
            if from_qr:
                self._qr_feedback("Đã ghép · Chưa kết nối", message, action="recovery")
            else:
                self._show_pair_recovery()
            self.status.set(message)
        else:
            if from_qr:
                self._qr_feedback("Chưa nhận được lượt quét", "Tạo mã QR mới và quét từ điện thoại muốn dùng.")
            self.status.set(
                "Chưa thấy thiết bị phản hồi. Nếu điện thoại đã báo kết nối, hãy bấm 'Nhận điện thoại đang kết nối'."
            )

    def _resolve(self, adb, guid, until, *, strict=False):
        while guid and time.monotonic() < until and not self.cancel.is_set():
            serial = adb.resolve(guid)
            if serial:
                device = self._device(adb, serial, fallback_guid="" if strict else guid)
                if device.guid == guid:
                    return device
            self.cancel.wait(0.4)
        return None

    def _find_paired_device(self, adb, guid, wait, *, last_endpoint="", strict=False):
        if not settings.valid_guid(guid):
            return None
        with suppress(OSError, RuntimeError, subprocess.TimeoutExpired):
            found = self._resolve(adb, guid, time.monotonic() + wait, strict=strict)
            if found and not self.cancel.is_set():
                return found
        discovered = ""
        if not self.cancel.is_set():
            with suppress(OSError, RuntimeError, subprocess.TimeoutExpired):
                discovered = adb.discovered_endpoint(guid)
        for address in dict.fromkeys((discovered, last_endpoint)):
            if self.cancel.is_set():
                break
            if address:
                with suppress(ValueError, OSError, RuntimeError, subprocess.TimeoutExpired):
                    device = self._device(adb, adb.connect(address))
                    if device.guid == guid and not self.cancel.is_set():
                        return device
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

    def _update_saved_device_picker(self, selected_guid, connected):
        profiles = settings.saved_profiles(self.saved)
        row = self.saved_device_row
        if connected or len(profiles) < 2:
            if row.winfo_manager():
                row.pack_forget()
            return
        self.saved_device_guids = tuple(profiles)
        labels = tuple(f"{index}. {profile['model'][:32]}"
                       for index, profile in enumerate(profiles.values(), 1))
        combo = self.saved_device_combo
        if tuple(combo.cget("values")) != labels:
            combo.configure(values=labels)
        if selected_guid in profiles:
            index = self.saved_device_guids.index(selected_guid)
            if combo.current() != index:
                combo.current(index)
        combo.configure(state="disabled" if self.busy else "readonly")
        if not row.winfo_manager():
            row.pack(fill="x", before=self.device_hint_label, pady=(7, 4))

    def on_saved_device_selected(self, _event=None):
        if self.busy or self.session or self.preview_process:
            return
        index = self.saved_device_combo.current()
        if not 0 <= index < len(self.saved_device_guids):
            return
        self.reconnect = None
        self.selected_saved_guid = self.saved_device_guids[index]
        self.current = None
        self.paired_only = self.session_failed = False
        self._apply_saved_profile(self.selected_saved_guid)
        self._update()

    def on_reconnect_preferences_changed(self):
        if not self.auto_reconnect_var.get():
            self.reconnect = None
        self._persist_current_preferences()
        self._update()

    def _queue_reconnect(self, guid):
        if settings.valid_guid(guid) and settings.get_profile(self.saved, guid)["auto_reconnect"]:
            self.reconnect = (guid, 0, time.monotonic())

    def _tick_reconnect(self):
        if not self.reconnect or self.busy or self.session or self.preview_process or self.quitting:
            return
        guid, attempt, due = self.reconnect
        if guid != self._target_guid() or not settings.get_profile(self.saved, guid)["auto_reconnect"]:
            self.reconnect = None
        elif time.monotonic() >= due:
            if attempt >= 6:
                self.reconnect = None
                self.status.set("Hãy cắm lại USB hoặc mở Gỡ lỗi không dây, rồi chọn Kết nối lại.")
            else:
                self.reconnect = (guid, attempt + 1, time.monotonic() + min(30, 2 ** attempt))
                self.connect_saved(automatic=True)
                return
        else:
            return
        self._update()

    def _find_saved_usb(self, adb, guid):
        with suppress(OSError, RuntimeError, subprocess.TimeoutExpired):
            for serial in adb.connected_usb():
                if self.cancel.is_set():
                    break
                with suppress(OSError, RuntimeError, subprocess.TimeoutExpired):
                    device = self._device(adb, serial, fallback_guid=usb_profile_guid(serial))
                    if device.guid == guid or usb_profile_guid(serial) == guid:
                        return Device(device.serial, device.model, guid)
        return None

    def connect_saved(self, *, automatic=False):
        if self.busy or self.session or self.preview_process:
            return
        guid = self.selected_saved_guid or settings.active_guid(self.saved)
        if not settings.valid_guid(guid):
            return
        if not automatic:
            self.reconnect = None
        retry = self.reconnect if automatic else None
        self._apply_saved_profile(guid)
        self.cancel.clear()
        profile = settings.get_profile(self.saved, guid)
        model = profile["model"]
        last_endpoint = profile.get("last_endpoint", "")
        self.status.set(f"Đang tìm lại {model} qua USB hoặc Wi-Fi nội bộ…")

        def work():
            adb = self._start_adb()
            if profile["prefer_usb"]:
                device = self._find_saved_usb(adb, guid)
                if device:
                    return device
            device = self._find_paired_device(adb, guid, 3, last_endpoint=last_endpoint, strict=automatic)
            return device or self._find_saved_usb(adb, guid)

        def done(device):
            if automatic and self.reconnect is not retry:
                return
            if not device or device.guid != guid:
                if automatic:
                    self.status.set(f"Chưa tìm thấy {model}. Đang chờ thử lại.")
                else:
                    self._show_pair_recovery()
                    self.status.set(f"Chưa xác minh được {model}. Kiểm tra USB hoặc Gỡ lỗi không dây.")
                return
            self._show_pairing_result(device)
            self.use_device()

        self._submit(work, done)

    @staticmethod
    def qr_image(data):
        qr = qrcode.QRCode(box_size=1, border=4)
        qr.add_data(data)
        lines = qr.get_matrix()
        image = tk.PhotoImage(width=len(lines), height=len(lines))
        image.put(" ".join("{" + " ".join("#000000" if value else "#ffffff" for value in row) + "}" for row in lines))
        return image.zoom(4)

    def show_qr(self):
        if self.busy or self.session or self.preview_process:
            return
        name, password, data = qr_invitation()
        self.qr = self.qr_image(data)
        self.qr_display.configure(image=self.qr)
        self.qr_display.grid()
        self._qr_feedback("Mã QR ghép nối", "Đang chờ quét · Mã dùng một lần.")
        self.cancel_button.configure(state="normal")
        self.cancel.clear()
        self.status.set("Quét mã bằng mục 'Ghép nối thiết bị bằng mã QR' trong Gỡ lỗi không dây.")
        generation = self.generation

        def work():
            try:
                adb = self._start_adb()
                until = time.monotonic() + 100
                while time.monotonic() < until and not self.cancel.is_set():
                    addresses = {service.address for service in adb.services()
                                 if service.kind == PAIRING and service.name == name}
                    if self.cancel.is_set():
                        break
                    if len(addresses) == 1:
                        self.inbox.put(("qr_progress", (generation, None)))
                        guid = adb.pair(addresses.pop(), password)
                        device = self._find_paired_device(adb, guid, 3, strict=True)
                        return guid or "paired", device
                    self.cancel.wait(0.55)
            except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
                return error
            return "", None

        self._submit(work, lambda result: self._show_pairing_result(result, from_qr=True))

    def _qr_feedback(self, title, message, *, tone="Muted", action=None):
        self.qr_connected = tone == "Success"
        self.qr_title.set(title)
        self.qr_hint.set(message)
        self.qr_hint_label.configure(style=f"{tone}.PairPreview.TLabel")
        for name, button in (("retry", self.qr_retry_button), ("recovery", self.qr_recovery_button)):
            if action == name:
                button.surface.grid()
            else:
                button.surface.grid_remove()

    def _mark_qr_disconnected(self):
        if self.qr_connected:
            self._qr_feedback("Đã ngắt kết nối", "Chọn Kết nối lại để dùng điện thoại đã lưu.")

    def _hide_qr(self):
        self.qr_display.configure(image="")
        self.qr_display.grid_remove()
        self._qr_feedback("Mã QR ghép nối", "Mã hiển thị sau khi bạn bấm Hiện QR.")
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
                device = self._device(adb, adb.connect(direct))
                if guid and device.guid and guid != device.guid:
                    raise RuntimeError("Cổng kết nối thuộc điện thoại khác với thiết bị vừa ghép.")
                return guid or "paired", device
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
        self.status.set("Đang kiểm tra các điện thoại đã kết nối qua USB hoặc Wi-Fi…")

        def work():
            adb = self._start_adb()
            deadline = time.monotonic() + 6
            while not self.cancel.is_set() and time.monotonic() < deadline:
                wired = adb.connected_usb()
                wireless = adb.connected_wireless()
                if wired or wireless:
                    devices = [self._device(adb, serial, fallback_guid=usb_profile_guid(serial)) for serial in wired]
                    known = {device.guid for device in devices if device.guid}
                    for serial in wireless:
                        device = self._device(adb, serial)
                        if not device.guid or device.guid not in known:
                            devices.append(device)
                    return devices
                self.cancel.wait(0.45)
            return []

        def done(devices):
            if len(devices) == 1:
                self._show_pairing_result(devices[0])
            elif not devices:
                self.status.set("Chưa thấy điện thoại qua ADB. Kiểm tra cáp, quyền Gỡ lỗi USB hoặc Gỡ lỗi không dây.")
            else:
                self._choose_connected_device(devices, self._show_pairing_result)

        self._submit(work, done)

    def _choose_connected_device(self, devices, select):
        picker = tk.Toplevel(self.root)
        picker.title("Chọn điện thoại")
        picker.transient(self.root)
        picker.grab_set()
        ttk.Label(picker, text="Chọn điện thoại muốn kết nối", padding=10).pack()

        def choose(device):
            picker.destroy()
            select(device)
            self._update()

        for index, device in enumerate(devices, 1):
            ttk.Button(picker, text=f"{index}. {device.model}", command=lambda value=device: choose(value)).pack(
                fill="x", padx=10, pady=3
            )
        ttk.Button(picker, text="Hủy", command=picker.destroy).pack(pady=8)

    def use_device(self, *, from_qr=False):
        if not self.current or self.busy:
            return
        if from_qr:
            self._qr_feedback("Đang kết nối", f"Đã xác minh {self.current.model}. Đang mở phiên điều khiển.")
            self.status.set("Đang kết nối điện thoại vừa quét QR…")
        self.outage = None
        if self.test_mode_var.get():
            self.test_mode_var.set(False)
        if self.capture:
            self.capture.close()
            self.capture = None
        self._refresh_monitor_choices(preserve_saved=True)
        serial = self.current.serial
        if settings.valid_guid(self.current.guid):
            saved_endpoint = None
            with suppress(ValueError):
                saved_endpoint = endpoint(serial)
            self._persist_current_preferences(last_endpoint=saved_endpoint)
        side = self.side.get()
        want_autosync = self._effective_autosync()
        input_denied = threading.Event() if self.wayland else None
        screen_off = bool(self.screen_off_var.get())
        with_audio = bool(self.preview_audio_var.get())
        self.generation += 1
        generation = self.generation

        def notify(name, value):
            self.inbox.put((name, (generation, value)))

        def work():
            try:
                bundle = runtime()
                if self.wayland:
                    window = preview.launch(self.adb, bundle, serial, screen_off=screen_off,
                                            audio=with_audio, input_denied=input_denied)
                    return None, None, window
                _, server, _ = bundle
                if sys.platform == "win32":
                    from .win_input import WindowsInput as Capture
                else:
                    from .x11_input import X11Input as Capture
                session = Session(self.adb, serial, server, notify, clipboard_autosync=want_autosync)
                session.start()
            except (RuntimeError, OSError, ValueError, ImportError, subprocess.TimeoutExpired) as error:
                return error
            return session, Capture, None

        def done(result):
            if generation != self.generation:
                self.executor.submit(discard, result)
                return
            if isinstance(result, Exception):
                self.session_failed = True
                if from_qr:
                    self._qr_feedback("Đã ghép · Chưa kết nối",
                                      "Mở khóa điện thoại và kiểm tra Gỡ lỗi không dây, rồi thử kết nối lại.",
                                      tone="Danger", action="retry")
                raise result
            session, controller, window = result
            if session and session.closed.is_set():
                self.executor.submit(self._close_running, session, window)
                if from_qr:
                    self._qr_feedback("Điện thoại vừa ngắt kết nối", "Kiểm tra Wi-Fi và thử kết nối lại.",
                                      tone="Danger", action="retry")
                self.status.set("Android vừa ngắt phiên ngay sau khi mở. Hãy kiểm tra lại kết nối rồi thử lại.")
                return
            self.session, self.preview_process = session, window
            self.reconnect = None
            if self.host_panel:
                if self.current and self.host_device == (self.current.guid or self.current.serial):
                    self._rebind_host_panel(serial)
                else:
                    self.close_host_panel()
            self.preview_input_denied = input_denied
            if session:
                session.set_clipboard_paused(bool(self.clip_paused_var.get()))
            self.session_failed = False
            self.paired_only = False
            if controller:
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
            self.notif_poller = NotificationPoller()
            self.low_batt_tracker.reset()
            self.next_telemetry_at = 0.0
            self.next_notif_at = time.monotonic() + 1.5
            if from_qr:
                self._qr_feedback("Đã kết nối", f"{self.current.model} đã sẵn sàng điều khiển.", tone="Success")
            else:
                self.pairing.grid_remove()
            if self.monitor_missing:
                self.status.set(
                    "Đã kết nối điện thoại. Cổng mép tạm dừng vì màn hình đã chọn đang ngắt kết nối."
                )
            elif controller:
                self.status.set("Đã kết nối. Đẩy chuột vào cổng mép để sang điện thoại.")
                self._show_hud("locked" if self.mouse_locked_var.get() else "ready")
            else:
                self.status.set(PREVIEW_GUIDE)

        def discard(result):
            if not isinstance(result, Exception):
                session, _, window = result
                self._close_running(session, window)

        self._submit(work, done, discard)

    def switch_input(self):
        if self.capture and not self.preview_process and not self.test_mode_var.get() and not self.mouse_locked_var.get():
            self.capture.switch()

    def _pause_portal_for_preview(self, suspended):
        if self.capture:
            self.capture.suspend_for_preview(suspended)
        if suspended and self.hud:
            self.hud.close()

    def toggle_preview(self, package=None):
        if self.busy or not self.current or not self.adb:
            return
        if self.preview_process:
            if package:
                self.status.set("Hãy đóng cửa sổ điện thoại hiện tại trước.")
                return
            if self.preview_process.poll() is None:
                self.preview_process.terminate()
            return
        self._pause_portal_for_preview(True)
        adb, serial = self.adb, self.current.serial
        generation = self.generation
        input_denied = threading.Event()
        screen_off = bool(self.screen_off_var.get()) and not package
        with_audio = bool(self.preview_audio_var.get())

        def work():
            try:
                return preview.launch(
                    adb, runtime(), serial, screen_off=screen_off, package=package, audio=with_audio,
                    input_denied=input_denied,
                )
            except (OSError, RuntimeError, ValueError) as error:
                return error

        def done(result):
            if isinstance(result, Exception):
                self._pause_portal_for_preview(False)
                self.status.set(str(result))
                return
            if generation != self.generation:
                self.executor.submit(self._close_running, None, result)
                return
            self.preview_process = result
            self.preview_input_denied = input_denied
            self.status.set(PREVIEW_GUIDE)

        def discard(result):
            if not isinstance(result, Exception):
                self._close_running(None, result)

        self._submit(work, done, discard)

    def _phone_action(self, operation, done):
        if self.busy or not self.current or not self.adb:
            self.status.set("Kết nối với điện thoại trước khi dùng công cụ.")
            return
        phone = AndroidActions(self.adb, self.current.serial)
        self._submit(lambda: operation(phone), done)

    def browse_phone_files(self, operation, done):
        phone = AndroidActions(self.adb, self.current.serial)
        future = self.bg_executor.submit(operation, phone)
        future.add_done_callback(lambda result: self.inbox.put(("task_untracked", (done, result))))

    def open_shelf(self):
        if self.shelf:
            self.shelf.window.lift()
        else:
            from .drop_shelf import DropShelf

            self.shelf = DropShelf(self)

    def open_link(self, url):
        self._phone_action(lambda phone: phone.open_link(url),
                           lambda _: self.status.set("Đã gửi liên kết để mở trên Android."))

    def send_file(self, path):
        from pathlib import Path

        if Path(path).suffix.lower() == ".apk":
            reply = messagebox.askyesnocancel(
                "Tệp APK", "Cài APK lên điện thoại?\nChọn Không để chỉ gửi tệp, hoặc Hủy để dừng.",
                parent=self.shelf.window if self.shelf else self.root,
            )
            if reply is None:
                return
            if reply:
                self._phone_action(lambda phone: phone.install_apk(path),
                                   lambda _: self.status.set("Android đã xác nhận cài đặt APK."))
                return
        self._phone_action(lambda phone: phone.push(path),
                           lambda _: self.status.set("Đã gửi tệp vào Download/VietDesk trên Android."))

    def copy_screenshot(self):
        if sys.platform != "win32":
            return
        from .win_images import copy_image

        owner = self.root.winfo_id()
        self._phone_action(lambda phone: copy_image(phone.screenshot(), owner),
                           lambda _: self.status.set("Đã chép ảnh Android vào clipboard Windows."))

    def choose_android_app(self):
        guid = self._target_guid()

        def show(packages):
            if self._target_guid() != guid:
                return
            picker = tk.Toplevel(self.root)
            picker.title("Mở ứng dụng Android")
            picker.transient(self.root)
            query = tk.StringVar()
            entry = ttk.Entry(picker, textvariable=query)
            entry.pack(fill="x", padx=8, pady=6)
            apps = tk.Listbox(picker, width=48, height=12)
            apps.pack(fill="both", expand=True, padx=8)

            def refresh(*_):
                apps.delete(0, "end")
                pinned = settings.get_profile(self.saved, guid)["pinned_apps"]
                matches.clear()
                for package in packages:
                    if query.get().casefold() in package.casefold():
                        matches.append(package)
                        apps.insert("end", ("★ " if package in pinned else "") + package)

            def launch(_event=None):
                selected = apps.curselection()
                if selected and self._target_guid() == guid:
                    package = matches[selected[0]]
                    picker.destroy()
                    self.toggle_preview(package)

            def pin():
                selected = apps.curselection()
                if not selected or not settings.valid_guid(guid) or self._target_guid() != guid:
                    return
                package = matches[selected[0]]
                pins = settings.get_profile(self.saved, guid)["pinned_apps"]
                if package in pins:
                    pins = tuple(value for value in pins if value != package)
                elif len(pins) >= 8:
                    self.status.set("Bỏ ghim một ứng dụng để ghim ứng dụng mới.")
                    return
                else:
                    pins += (package,)
                self.saved = settings.update_profile(self.saved, guid, pinned_apps=pins)
                with suppress(OSError):
                    settings.write(self.saved)
                refresh()
                apps.selection_set(selected[0])

            apps.bind("<Double-Button-1>", launch)
            entry.bind("<Return>", launch)
            ttk.Button(picker, text="Mở ứng dụng", command=launch).pack(pady=8)
            if settings.valid_guid(guid):
                ttk.Button(picker, text="Ghim / bỏ ghim", command=pin).pack(pady=(0, 8))
            matches = []
            query.trace_add("write", refresh)
            refresh()
            entry.focus_set()

        self._phone_action(lambda phone: phone.packages(), show)

    def open_pinned_app(self):
        guid = self._target_guid()
        packages = settings.get_profile(self.saved, guid)["pinned_apps"]
        if not packages:
            self.choose_android_app()
            return
        menu = tk.Menu(self.root, tearoff=False)

        def launch(package):
            if self._target_guid() == guid:
                self._phone_action(lambda phone: package in phone.packages(), lambda installed: (
                    self.toggle_preview(package) if installed else self.status.set("Ứng dụng đã được gỡ khỏi điện thoại.")))

        for package in packages:
            menu.add_command(label=package, command=lambda value=package: launch(value))
        menu.add_separator()
        menu.add_command(label="Quản lý ứng dụng ghim", command=self.choose_android_app)
        try:
            menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
        finally:
            menu.grab_release()

    def find_phone(self):
        self._phone_action(lambda phone: phone.ring(), lambda _: self.status.set(
            "Đã đánh thức điện thoại và gửi thông báo tìm máy. Âm báo theo cài đặt Android."
        ))

    def open_host_panel(self):
        if self.host_dialog:
            self.host_dialog.deiconify()
            self.host_dialog.lift()
            return
        if self.busy:
            return
        if self.current and self.adb:
            self._open_host_for(self.adb, self.current)
            return

        self.status.set("Đang tìm điện thoại đã cấp quyền ADB qua Wi-Fi…")
        guid = self._target_guid()
        last_endpoint = settings.get_profile(self.saved, guid)["last_endpoint"]
        self.cancel.clear()

        def work():
            adb = self._start_adb()
            if settings.valid_guid(guid):
                device = self._find_paired_device(adb, guid, 2, last_endpoint=last_endpoint, strict=True)
                if device:
                    return adb, [device]
            return adb, [self._device(adb, serial) for serial in adb.reconnect_wireless()]

        def done(result):
            adb, devices = result
            if not devices:
                self.host_after_pair = True
                self._open_pairing()
                self.status.set("Chưa có điện thoại được cấp quyền qua Wi-Fi. Ghép bằng QR hoặc mã 6 số.")
            elif len(devices) == 1 and (not guid or devices[0].guid == guid):
                self._open_host_for(adb, devices[0])
            else:
                self._choose_connected_device(devices, lambda device: self._open_host_for(adb, device))

        self._submit(work, done)

    def _open_host_for(self, adb, device):
        from .host_companion import HostCompanion

        generation = self.generation
        guid = device.guid or device.serial

        def work():
            from .agent_quota import AgentQuota
            from .host_metrics import HostMetrics

            quotas = AgentQuota()
            try:
                return HostCompanion(adb, device.serial, HostMetrics(), quotas)
            except Exception:
                quotas.close()
                raise

        def done(panel):
            if self.generation != generation or self.quitting:
                panel.deactivate()
                self.executor.submit(panel.close)
                return
            self.host_panel = panel
            self.host_device = guid
            self.host_after_pair = False
            dialog = self.host_dialog = tk.Toplevel(self.root)
            dialog.title("Bảng hiệu năng VietDesk")
            dialog.protocol("WM_DELETE_WINDOW", self.dismiss_host_dialog)
            body = ttk.Frame(dialog, padding=14)
            body.pack(fill="both", expand=True)
            note = ttk.Label(body, text="Mở app VietDesk trên điện thoại và quét mã này.", wraplength=320)
            note.pack()
            image = self.qr_image(panel.invitation())
            qr = ttk.Label(body, image=image)
            qr.image = image
            qr.pack(pady=8)
            ttk.Label(body, text="Quota hiển thị trên điện thoại").pack(anchor="w", pady=(6, 0))
            for source in ("Claude Code", "Codex", "Antigravity"):
                selected = tk.BooleanVar(master=dialog, value=False)
                check = ttk.Checkbutton(body, text=source, variable=selected, command=(
                    lambda name=source, flag=selected: panel.quotas.enable(name, flag.get())
                ))
                check.selection = selected
                check.pack(anchor="w")
            ttk.Button(body, text="Làm mới quota", command=panel.quotas.refresh).pack(pady=4)
            displays = ttk.Frame(body)
            displays.pack(pady=4)
            ttk.Button(displays, text="Bật Display 3", command=self.start_display_share).pack(side="left")
            ttk.Button(displays, text="Ngắt Display 3", command=self.stop_display_share).pack(side="left", padx=4)
            footer = ttk.Frame(body)
            footer.pack(pady=(4, 0))
            done_button = ttk.Button(footer, text="Xong · Ẩn cửa sổ", command=self.dismiss_host_dialog)
            ttk.Button(footer, text="Dừng chia sẻ", command=self.close_host_panel).pack(side="right")

            def refresh():
                if self.host_panel is not panel:
                    return
                if panel.paired():
                    qr.destroy()
                    note.configure(text="Đã kết nối. Chọn agent muốn chia sẻ rồi bấm Xong.")
                    done_button.pack(side="left", padx=(0, 8))
                else:
                    dialog.after(250, refresh)

            dialog.after(250, refresh)

        self._submit(work, done, lambda panel: panel.close())

    def dismiss_host_dialog(self):
        if self.host_panel and self.host_panel.paired() and self.host_dialog:
            self.host_dialog.withdraw()
        else:
            self.close_host_panel()

    def start_display_share(self):
        panel = self.host_panel
        if self.busy or not panel or panel.display:
            return
        from .display_share import DisplayShare

        def work():
            display = DisplayShare()
            display.start()
            return display

        def done(display):
            if self.host_panel is panel and panel.set_display(display):
                self.status.set("Đã bật Display 3. Mở Màn hình mở rộng trên Android.")
            else:
                self.executor.submit(display.close)

        self._submit(work, done, lambda display: display.close())

    def stop_display_share(self):
        if self.host_panel:
            display = self.host_panel.clear_display()
            if display:
                self.executor.submit(display.close)

    def _rebind_host_panel(self, serial):
        panel = self.host_panel

        def work():
            try:
                panel.rebind(serial)
                return True
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                return False

        def done(ready):
            if self.host_panel is panel and not ready:
                self.status.set("Chưa khôi phục được đường hầm Bảng hiệu năng. Mở lại bảng để ghép lại.")

        future = self.executor.submit(work)
        future.add_done_callback(lambda result: self.inbox.put(("task_untracked", (done, result))))

    def close_host_panel(self):
        panel, self.host_panel = self.host_panel, None
        self.host_device = None
        if panel:
            panel.deactivate()
            self.executor.submit(panel.close)
        if self.host_dialog:
            self.host_dialog.destroy()
            self.host_dialog = None

    def open_web_companion(self):
        if self.web_dialog:
            self.web_dialog.lift()
            return
        if self.busy or not self.session or self.session.closed.is_set():
            self.status.set("Mở phiên điều khiển Android trước khi bật Phụ kiện Web.")
            return
        from .web_companion import WebCompanion

        current = self.session
        want_dnd = bool(self.auto_dnd_var.get())

        def work():
            web_inst = WebCompanion(current.adb, current.serial,
                                    lambda web, command: self.inbox.put(("web_command", (web, command))))
            if want_dnd:
                with suppress(Exception):
                    self.dnd_guard.enter(current.adb, current.serial)
            return web_inst

        def done(web):
            if self.session is not current or current.closed.is_set():
                web.deactivate()
                self.executor.submit(web.close)
                return
            self.web = web
            dialog = self.web_dialog = tk.Toplevel(self.root)
            dialog.title("Phụ kiện Web VietDesk")
            dialog.protocol("WM_DELETE_WINDOW", self.close_web_companion)
            box = ttk.Frame(dialog, padding=12)
            box.pack(fill="both", expand=True)
            note = ttk.Label(box, text="Quét trên điện thoại đang ghép hoặc mở thẳng bằng ADB.", wraplength=320)
            note.pack()
            image = self.qr_image(web.invitation())
            qr = ttk.Label(box, image=image)
            qr.image = image
            qr.pack(pady=6)

            def open_on_phone():
                link = web.invitation()
                if link:
                    self._phone_action(lambda phone: phone.open_link(link),
                                       lambda _: self.status.set("Đã mở Phụ kiện Web trên Android."))

            send_link = ttk.Button(box, text="Mở trên điện thoại", command=open_on_phone)
            send_link.pack(pady=4)
            ttk.Button(box, text="Đóng và ngắt phiên", command=self.close_web_companion).pack()

            def refresh():
                if self.web is not web:
                    return
                if web.invitation() is None:
                    qr.destroy()
                    send_link.destroy()
                    note.configure(text="Điện thoại đã xác thực. Đóng cửa sổ này để ngắt điều khiển.")
                else:
                    dialog.after(250, refresh)

            dialog.after(250, refresh)

        self._submit(work, done, lambda web: web.close())

    def close_web_companion(self):
        web, self.web = self.web, None
        if web:
            web.deactivate()
            self.executor.submit(web.close)
        if self.dnd_guard.active:
            self.executor.submit(self.dnd_guard.exit)
        if self.web_dialog:
            self.web_dialog.destroy()
            self.web_dialog = None
        if self.hud:
            self.hud.hide_laser()

    def _handle_web_command(self, web, command):
        if web is not self.web or web.expired() or not self.session or self.session.closed.is_set() or self.active:
            return
        from .hud import WindowsHud
        from .web_windows import execute

        action, value = command
        if action == "text" and self.clip_paused_var.get():
            return
        try:
            if action == "laser" and self.hud is None:
                self.hud = WindowsHud(self.root)
            result = execute(action, value, self.root, self.hud, self.monitor_device)
            if action == "image_upload" and result:
                msg = f"Đã lưu {result.name} vào Pictures/VietDesk & chép vào Clipboard Windows."
                self.status.set(msg)
                self._show_hud("ready", msg)
        except (OSError, ValueError, tk.TclError) as error:
            self.status.set(str(error))

    def _tick_background_monitors(self):
        connected = bool((self.session and not self.session.closed.is_set()) or self.preview_process)
        if not connected or not self.current or not self.adb or self.busy or self.quitting:
            return
        now = time.monotonic()
        adb, serial, gen = self.adb, self.current.serial, self.generation
        if not self.telemetry_inflight and now >= self.next_telemetry_at:
            self.telemetry_inflight = True
            self.next_telemetry_at = now + 60.0

            def run_telemetry():
                try:
                    info = fetch_telemetry(adb, serial)
                except Exception:
                    info = None
                self.inbox.put(("bg_telemetry", (gen, info)))

            self.bg_executor.submit(run_telemetry)

        if sys.platform == "win32" and self.notif_sync_var.get() and not self.notif_inflight and now >= self.next_notif_at:
            self.notif_inflight = True
            self.next_notif_at = now + 4.5
            poller = self.notif_poller

            def run_notifs():
                try:
                    raw = adb.run("shell", "dumpsys notification --noredact", serial=serial, timeout=5)
                    fresh, otp, redacted = poller.process_dump(raw)
                    payload = bool(fresh), otp, redacted
                except Exception:
                    payload = None
                self.inbox.put(("bg_notifs", (gen, poller, payload)))

            self.bg_executor.submit(run_notifs)

    def _apply_polled_notifications(self, fresh, latest_otp, warn_redacted):
        if warn_redacted:
            self.status.set("Android đang ẩn nội dung thông báo nhạy cảm (REDACTED) trên kênh ADB của máy này.")
        if latest_otp:
            self.latest_otp = latest_otp
            self.otp_deadline = time.monotonic() + OTP_LIFETIME
            msg = "Đã nhận mã OTP mới. Chọn Chép mã OTP trong vòng 45 giây."
            self.status.set(msg)
            if self.tray:
                with suppress(OSError):
                    self.tray.notify_balloon("VietDesk · Mã OTP mới", msg)
            return
        if fresh and self.tray:
            with suppress(OSError):
                self.tray.notify_balloon("VietDesk", "Có thông báo mới trên điện thoại.")

    def on_auto_dnd_changed(self):
        self._persist_current_preferences()
        if not self.auto_dnd_var.get() and self.dnd_guard.active:
            self.executor.submit(self.dnd_guard.exit)
            self.status.set("Đã tắt chế độ tự bật Không làm phiền và khôi phục trạng thái điện thoại.")
        elif self.auto_dnd_var.get() and self.web and self.session and not self.session.closed.is_set():
            adb, serial = self.session.adb, self.session.serial
            self.executor.submit(lambda: self.dnd_guard.enter(adb, serial))
            self.status.set("Đã bật tự động Không làm phiền khi thuyết trình.")

    def on_notif_sync_changed(self):
        self._persist_current_preferences()
        self.notif_poller = NotificationPoller()
        if self.notif_sync_var.get():
            self.next_notif_at = time.monotonic() + 0.5
            self.status.set("Đã bật nhận thông báo chung và gợi ý mã OTP. Nội dung được xử lý cục bộ.")
        else:
            self.latest_otp = ""
            self._clear_otp_clipboard()
            self.status.set("Đã tắt theo dõi thông báo từ điện thoại.")
        self._update()

    def copy_latest_otp(self):
        otp = self.latest_otp
        if sys.platform != "win32" or not otp or time.monotonic() >= self.otp_deadline:
            return
        from .win_clipboard import write_unicode_clipboard

        seq = write_unicode_clipboard(otp, owner=self.root.winfo_id(), mark_private=True)
        if seq is None:
            self.status.set("Không ghi được mã OTP vào clipboard với chế độ riêng tư.")
            return
        self.latest_otp = ""
        self.otp_clipboard_sequence = seq
        self.root.after(OTP_LIFETIME * 1000, lambda: self._clear_otp_clipboard(seq))
        self.status.set("Đã chép mã OTP. VietDesk sẽ xóa sau 45 giây nếu clipboard chưa đổi.")
        self._update()

    def _clear_otp_clipboard(self, expected=None):
        seq = self.otp_clipboard_sequence
        if seq is None or (expected is not None and expected != seq):
            return
        from .win_clipboard import clear_clipboard_if_sequence

        clear_clipboard_if_sequence(seq, owner=self.root.winfo_id())
        self.otp_clipboard_sequence = None

    def send_clipboard_image(self):
        if sys.platform != "win32":
            return
        if self.clip_paused_var.get():
            return
        if self.busy or not self.current or not self.adb:
            self.status.set("Kết nối với điện thoại trước khi đẩy ảnh từ Clipboard.")
            return
        from .win_images import read_clipboard_png

        try:
            png = read_clipboard_png(owner=self.root.winfo_id())
        except OSError as error:
            self.status.set(str(error))
            return
        if not png:
            self.status.set("Clipboard Windows không có ảnh có thể chia sẻ.")
            return

        def done(_target):
            msg = "Đã đẩy ảnh Clipboard PC vào Pictures/VietDesk trên điện thoại."
            self.status.set(msg)
            self._show_hud("ready", msg)

        self._phone_action(lambda phone: phone.send_clipboard_image(png), done)

    def pull_latest_photo(self):
        dest = Path.home() / "Downloads" / "VietDesk"
        owner = self.root.winfo_id() if sys.platform == "win32" else None

        def op(phone):
            saved_path, raw = phone.pull_latest_photo(dest)
            if sys.platform == "win32":
                from .win_images import copy_image

                copy_image(raw, owner)
            return saved_path

        def done(saved_path):
            msg = f"Đã lấy ảnh {saved_path.name} về Downloads/VietDesk & chép vào Clipboard PC (Ctrl+V)."
            self.status.set(msg)
            self._show_hud("ready", msg)

        self._phone_action(op, done)

    def pull_latest_download(self):
        dest = Path.home() / "Downloads" / "VietDesk"

        def done(saved_path):
            self.status.set(f"Đã lấy tệp {saved_path.name} về Downloads/VietDesk.")
            if sys.platform == "win32":
                with suppress(OSError):
                    subprocess.Popen(["explorer.exe", f"/select,{saved_path}"])

        self._phone_action(lambda phone: phone.pull_latest_download(dest), done)

    def toggle_audio_bridge(self):
        if self.busy or not self.current or not self.adb:
            return
        if self.media.is_audio_running():
            self._submit(self.media.stop_audio, lambda _: self.status.set("Đã tắt truyền âm thanh điện thoại sang PC."))
            return
        adb, serial = self.adb, self.current.serial
        self._submit(
            lambda: self.media.start_audio(adb, runtime(), serial),
            lambda _: self.status.set("Đang phát âm thanh điện thoại qua loa/tai nghe máy tính (Opus)."),
        )

    def toggle_recording(self):
        if self.busy or not self.current or not self.adb:
            return
        if self.media.is_recording():
            def finish(saved_path):
                if saved_path:
                    msg = f"Đã lưu video quay màn hình tại {saved_path}."
                    self.status.set(msg)
                    if sys.platform == "win32" and saved_path.is_file():
                        with suppress(OSError):
                            subprocess.Popen(["explorer.exe", f"/select,{saved_path}"])
                else:
                    self.status.set("Đã dừng quay màn hình điện thoại.")

            self._submit(self.media.stop_recording, finish)
            return
        adb, serial = self.adb, self.current.serial
        with_audio = bool(self.preview_audio_var.get())
        self._submit(
            lambda: self.media.start_recording(adb, runtime(), serial, with_audio=with_audio),
            lambda target: self.status.set(f"⏺ Đang quay màn hình điện thoại vào {target.name} · Bấm lại hoặc Ctrl+Alt+R để lưu."),
        )

    def open_camera_dialog(self):
        if self.busy or not self.current or not self.adb:
            return
        if self.media.is_camera_running():
            self._submit(self.media.stop_camera, lambda _: self.status.set("Đã đóng luồng Camera điện thoại."))
            return
        if self.camera_dialog and self.camera_dialog.winfo_exists():
            self.camera_dialog.lift()
            return
        dlg = self.camera_dialog = tk.Toplevel(self.root)
        dlg.title("Camera / Webcam không dây · VietDesk")
        dlg.transient(self.root)
        box = ttk.Frame(dlg, padding=12)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text="Dùng camera điện thoại (Android 12+) làm Webcam họp hoặc máy soi tài liệu:", wraplength=360).pack(anchor="w")
        facing_var = tk.StringVar(value="back")
        row_f = ttk.Frame(box)
        row_f.pack(fill="x", pady=6)
        ttk.Radiobutton(row_f, text="Camera sau (nét cao)", variable=facing_var, value="back").pack(side="left")
        ttk.Radiobutton(row_f, text="Camera trước", variable=facing_var, value="front").pack(side="left", padx=10)
        torch_var = tk.BooleanVar(value=False)
        mic_var = tk.BooleanVar(value=False)
        borderless_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="Bật đèn Flash (soi tài liệu trên bàn)", variable=torch_var).pack(anchor="w")
        ttk.Checkbutton(box, text="Thu kèm Micro điện thoại", variable=mic_var).pack(anchor="w")
        ttk.Checkbutton(box, text="Cửa sổ không viền (để bắt vào OBS Virtual Camera)", variable=borderless_var).pack(anchor="w")

        def start():
            opts = {
                "facing": facing_var.get(),
                "torch": bool(torch_var.get()),
                "with_mic": bool(mic_var.get()),
                "borderless": bool(borderless_var.get()),
            }
            dlg.destroy()
            self.camera_dialog = None
            adb, serial = self.adb, self.current.serial
            self._submit(
                lambda: self.media.start_camera(adb, runtime(), serial, **opts),
                lambda _: self.status.set("Đã mở Camera điện thoại trên máy tính."),
            )

        ttk.Button(box, text="Mở Camera", command=start).pack(anchor="e", pady=(10, 0))

    def bridge_usb_wifi(self):
        self.cancel.clear()
        self.status.set("Đang kiểm tra điện thoại cắm cáp USB để bật kết nối Wi-Fi…")

        def work():
            adb = self._start_adb()
            usb_list = adb.connected_usb()
            if not usb_list:
                raise RuntimeError(
                    "Chưa thấy điện thoại nào đang cắm cáp USB (hoặc chưa bấm Cho phép Gỡ lỗi USB trên màn hình ĐT)."
                )
            if len(usb_list) != 1:
                raise RuntimeError("Đang cắm nhiều điện thoại. Chỉ giữ cáp của máy bạn muốn chuyển sang Wi-Fi.")
            usb_serial = usb_list[0]
            wifi_endpoint = adb.bridge_usb_to_wifi(usb_serial)
            return self._device(adb, wifi_endpoint, fallback_guid=usb_profile_guid(usb_serial))

        def done(device):
            self._show_pairing_result(device)
            self.status.set(f"Đã chuyển sang không dây ({device.serial})! Bạn có thể rút cáp USB.")
            self.use_device()

        self._submit(work, done)

    def select_vietqr(self):
        if self.region_selecting:
            return
        if sys.platform != "win32" or self.busy or not self.current or not self.adb or self.compose:
            if self.capture and sys.platform == "win32" and not self.compose:
                self.capture.block_portal.clear()
            return
        from .drop_shelf import select_region
        from .win_images import capture_region

        capture = self.capture
        self.region_selecting = True
        if capture:
            capture.block_portal.set()
        shelf = self.shelf
        if shelf:
            shelf.window.withdraw()

        def finished(bounds):
            self.region_selecting = False
            if capture:
                capture.block_portal.clear()
            if not bounds:
                if shelf is self.shelf and shelf:
                    shelf.window.deiconify()
                return
            filename = f"VietQR-{time.time_ns()}.png"
            self._phone_action(lambda phone: phone.send_vietqr(capture_region(*bounds), filename),
                               lambda _: self.status.set("Đã lưu ảnh VietQR vào Pictures/VietDesk trên Android."))

        select_region(self.root, finished)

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
        if self.compose:
            return
        if not self.session or self.session.closed.is_set() or self.clip_paused_var.get():
            if self.capture:
                self.capture.block_portal.clear()
            if self.clip_paused_var.get():
                self.status.set("Clipboard đang tạm dừng.")
            return
        session = self.session
        dialog = self.compose = tk.Toplevel(self.root)
        dialog.title("Soạn nhanh tiếng Việt")
        dialog.attributes("-topmost", True)
        panel = ttk.Frame(dialog, padding=12)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="Soạn văn bản trên laptop rồi dán vào ô đang mở trên Android.",
                  wraplength=390).pack(anchor="w")
        text = tk.Text(panel, height=4, width=45, wrap="word")
        text.pack(fill="both", expand=True, pady=8)
        enter_sends = tk.BooleanVar(value=False)
        action_label = tk.StringVar(value="Dán văn bản")

        def update_action_label():
            action_label.set("Dán và nhấn Enter" if enter_sends.get() else "Dán văn bản")

        ttk.Checkbutton(panel, text="Dán xong, nhấn Enter trên điện thoại để gửi",
                        variable=enter_sends, command=update_action_label).pack(anchor="w")
        note = tk.StringVar(value="Chỉ bật nếu ứng dụng chat đặt Enter là Gửi. Shift+Enter xuống dòng · Esc đóng.")
        ttk.Label(panel, textvariable=note, wraplength=390).pack(anchor="w")

        def close():
            self.compose = None
            if self.capture:
                self.capture.block_portal.clear()
            dialog.destroy()

        def send():
            if self.session is not session or session.closed.is_set():
                note.set("Android đã ngắt kết nối. Bạn vẫn có thể sao chép nội dung đang soạn.")
                return
            if self.clip_paused_var.get():
                note.set("Clipboard đang tạm dừng.")
                return
            try:
                content = text.get("1.0", "end-1c")
                if not content.strip():
                    note.set("Nhập nội dung trước khi dán hoặc gửi.")
                    return
                session.paste_text(content, enter_after_paste=enter_sends.get())
            except RuntimeError as error:
                note.set(str(error))
                return
            except (ValueError, UnicodeError):
                note.set("Hãy nhập văn bản nằm trong giới hạn clipboard của phiên.")
                return
            close()
            self.status.set("Đã chuyển văn bản và thao tác dán sang Android.")

        def enter(event):
            if event.state & 1:
                text.insert("insert", "\n")
                return "break"
            send()
            return "break"

        ttk.Button(panel, textvariable=action_label, command=send).pack(anchor="e", pady=(7, 0))
        text.bind("<Return>", enter)
        text.bind("<KP_Enter>", enter)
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
            if sys.platform == "win32":
                from .win_clipboard import read_unicode_clipboard

                text = read_unicode_clipboard(owner=self.root.winfo_id())
            else:
                text = self.root.clipboard_get()
            if not text:
                self.status.set("Clipboard không có văn bản có thể chia sẻ.")
                return
            self.session.clipboard_set(text, quiet=False)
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
        if self.shelf:
            self.shelf.close_file_picker()
            self.shelf.pause_batch()
        self.close_web_companion()
        self.executor.submit(self.media.close_all)
        if self.dnd_guard.active:
            self.executor.submit(self.dnd_guard.exit)
        self.telemetry = DeviceTelemetry()
        self.latest_otp = ""
        self._clear_otp_clipboard()
        self.notif_poller = NotificationPoller()
        if self.clip_sync:
            self.clip_sync.close()
            self.clip_sync = None
        if self.capture:
            if self.test_mode_var.get() and sys.platform == "win32":
                self.capture.suspend_for_preview(False)
                self.capture.set_session(None)
            else:
                self.capture.close()
                self.capture = None
        self.active = False
        session, window = self.session, self.preview_process
        self.session = self.preview_process = self.preview_input_denied = None
        self._release_saved_device()
        self._mark_qr_disconnected()
        return session, window

    def _release_saved_device(self):
        if self.current and self.current.guid in settings.saved_profiles(self.saved):
            self.selected_saved_guid = self.current.guid
            self.current = None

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
        if self.busy:
            if not self.reconnect:
                return
            self.reconnect = None
            self.close_host_panel()
            self.cancel.set()
            self.generation += 1
            self._release_saved_device()
            self.status.set("Đã dừng kết nối lại.")
            self._update()
            return
        self.reconnect = None
        self.close_host_panel()
        self.outage = None
        self.generation += 1
        running = self._forget_running()
        if self.hud and not self.test_mode_var.get():
            self.hud.close()
        self._submit(lambda: self._close_running(*running), lambda _: self.status.set("Đã dừng phiên điều khiển."))

    def quit(self):
        if self.quitting:
            return
        self.quitting = True
        self.latest_otp = ""
        self._clear_otp_clipboard()
        self.close_web_companion()
        self.close_host_panel()
        if self.shelf:
            self.shelf.close()
        if self.tray:
            self.tray.close()
        self.cancel.set()
        if self.clip_sync:
            self.clip_sync.close()
            self.clip_sync = None
        if self.capture:
            self.capture.close()

        def cleanup():
            pending = getattr(self, "pending", None)
            if pending and pending[1]:
                with suppress(Exception):
                    pending[1](pending[0].result())
            self.media.close_all()
            self.dnd_guard.exit()
            self._close_running(self.session, self.preview_process)
            if self.adb:
                self.adb.close()

        self.executor.submit(cleanup)
        self.executor.shutdown(wait=False)
        self.bg_executor.shutdown(wait=False)
        self.root.destroy()


def main():
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    root = tk.Tk()
    App(root)
    root.mainloop()
