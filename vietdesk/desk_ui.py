"""Native Tk layout for the VietDesk desktop workspace."""

from math import cos, pi, sin
import sys
import tkinter as tk
from tkinter import ttk

from . import theme


MAP_TOP = 41
MAP_HEIGHT = 120

PAGES = {
    "desk": ("Bàn làm việc", "Dùng chuột và bàn phím laptop trên điện thoại Android."),
    "device": ("Thiết bị", "Xem điện thoại đã ghép và kết nối lại khi cần."),
    "tools": ("Công cụ", "Trao đổi tệp, xem màn hình và điều khiển laptop từ điện thoại."),
    "settings": ("Cài đặt", "Chỉnh cách chuyển chuột, thông báo và trình chiếu."),
}


def rounded_box(canvas, left, top, right, bottom, radius, **options):
    radius = min(radius, (right - left) / 2, (bottom - top) / 2)
    corners = (
        (right - radius, top + radius, -pi / 2),
        (right - radius, bottom - radius, 0),
        (left + radius, bottom - radius, pi / 2),
        (left + radius, top + radius, pi),
    )
    points = []
    for x, y, start in corners:
        for step in range(9):
            angle = start + step * pi / 16
            points.extend((x + radius * cos(angle), y + radius * sin(angle)))
    return canvas.create_polygon(points, **options)


def _card(parent, *, background=theme.BACKGROUND, fill=theme.SURFACE, padding=16):
    frame = ttk.Frame(parent, padding=padding)
    canvas = _backdrop(frame, background)

    def paint(event):
        canvas.delete("all")
        if event.width > 1 and event.height > 1:
            rounded_box(canvas, 1, 1, event.width - 1, event.height - 1, 15,
                        fill=fill, outline=theme.OUTLINE)

    canvas.bind("<Configure>", paint)
    return frame


def _backdrop(parent, color):
    canvas = tk.Canvas(parent, borderwidth=0, highlightthickness=0, background=color)
    canvas.place(x=0, y=0, relwidth=1, relheight=1, bordermode="outside")
    canvas.tk.call("lower", str(canvas))
    return canvas


class _RoundedButton(ttk.Button):
    def __init__(self, parent, *, style, background=theme.SURFACE, **options):
        self.surface = ttk.Frame(parent)
        self._background = _backdrop(self.surface, background)
        self._base_style = style
        self._style = ttk.Style(parent)
        self._painted = None
        super().__init__(self.surface, style=f"Rounded.{style}", **options)
        self.pack(fill="both", expand=True, padx=7, pady=4)
        self._background.bind("<Configure>", self._paint)
        self._background.bind("<Button-1>", self._focus_surface)
        self._background.bind("<ButtonRelease-1>", self._invoke_surface)
        for sequence in ("<Enter>", "<Leave>", "<FocusIn>", "<FocusOut>"):
            self.bind(sequence, lambda _: self.after_idle(self._paint), add="+")

    def _focus_surface(self, _event):
        if not self.instate(("disabled",)):
            self.focus_set()

    def _invoke_surface(self, event):
        if 0 <= event.x < self._background.winfo_width() and 0 <= event.y < self._background.winfo_height():
            self.invoke()

    def configure(self, cnf=None, **kw):
        result = super().configure(cnf, **kw)
        if kw or isinstance(cnf, dict):
            self._paint()
        return result

    def _paint(self, _event=None):
        canvas = self._background
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width <= 1 or height <= 1:
            return
        state = self.state()
        color = self._style.lookup(self._base_style, "background", state)
        outline = self._style.lookup(self._base_style, "bordercolor", state)
        key = (width, height, color, outline)
        if key == self._painted:
            return
        canvas.delete("all")
        rounded_box(canvas, 1, 1, width - 1, height - 1, 10, fill=color, outline=outline)
        self._painted = key


def _label(parent, text="", *, style="Card.TLabel", **options):
    return ttk.Label(parent, text=text, style=style, **options)


def _wrapped(parent, text="", *, style="Muted.Card.TLabel", **options):
    label = _label(parent, text, style=style, width=1, wraplength=255, **options)
    label.pack(fill="x")

    def fit(event):
        if event.width >= 100 and label.winfo_pixels(label.cget("wraplength")) != event.width:
            label.configure(wraplength=event.width)

    label.bind("<Configure>", fit)
    return label


def _heading(parent, title):
    return _label(parent, title, style="Heading.Card.TLabel")


def _buttons(parent, specs, columns, *, style="Tile.TButton"):
    for column in range(columns):
        parent.columnconfigure(column, weight=1, uniform="tools")
    buttons = []
    for index, (text, command) in enumerate(specs):
        button = _RoundedButton(parent, text=text, command=command, style=style)
        button.surface.grid(row=index // columns, column=index % columns, sticky="nsew", padx=3, pady=3)
        buttons.append(button)
    return buttons


def build(app):
    root = app.root
    root.columnconfigure(1, weight=1)
    root.rowconfigure(0, weight=1)
    rail = ttk.Frame(root, style="Card.TFrame", padding=16)
    rail.grid(row=0, column=0, rowspan=2, sticky="ns")
    logo = ttk.Label(rail, text="⇄", style="Logo.TLabel")
    logo.pack(anchor="w", pady=(7, 6))
    _label(rail, "VietDesk", style="Brand.Card.TLabel").pack(anchor="w")
    _label(rail, "Windows · Android" if sys.platform == "win32" else "Ubuntu · Android",
           style="Muted.Card.TLabel").pack(anchor="w", pady=(0, 18))

    viewport = app.viewport = tk.Canvas(
        root, borderwidth=0, highlightthickness=0,
        background=theme.BACKGROUND,
    )
    viewport.grid(row=0, column=1, sticky="nsew")
    scroll = ttk.Scrollbar(root, orient="vertical", command=viewport.yview)
    scroll.grid(row=0, column=2, sticky="ns")
    viewport.configure(yscrollcommand=scroll.set)
    panel = ttk.Frame(viewport, padding=16)
    panel.columnconfigure(0, weight=1)
    body = viewport.create_window(0, 0, anchor="nw", window=panel)
    panel.bind("<Configure>", lambda _: viewport.configure(scrollregion=viewport.bbox("all")))
    root.bind("<MouseWheel>", app._scroll, add="+")
    root.bind("<Button-4>", app._scroll, add="+")
    root.bind("<Button-5>", app._scroll, add="+")

    intro = ttk.Frame(panel)
    intro.grid(row=0, column=0, sticky="ew", pady=(0, 16))
    intro.columnconfigure(0, weight=1)
    title = ttk.Label(intro, style="Title.TLabel")
    title.grid(row=0, column=0, sticky="w")
    subtitle = ttk.Label(intro, style="Muted.TLabel", wraplength=330)
    subtitle.grid(row=1, column=0, sticky="w", pady=(3, 0))
    app.drawer = _RoundedButton(intro, text="+ Ghép máy mới", style="Accent.TButton",
                                command=app.toggle_pairing, background=theme.BACKGROUND)
    app.drawer.surface.grid(row=1, column=1, sticky="se", padx=(4, 0))

    _pairing(app, panel)
    content = ttk.Frame(panel)
    content.grid(row=2, column=0, sticky="ew")
    portal = _portal(app, content)
    device = _device(app, content)
    clipboard = _clipboard(app, content)
    tools, media, transfer = _tools(app, content)
    settings = _settings(app, content)
    cards = [portal, device, clipboard, tools, media, settings]
    if transfer is not None:
        cards.append(transfer)

    activity = ttk.Frame(root, padding=(16, 3, 16, 9))
    activity.grid(row=1, column=1, sticky="ew")
    _wrapped(activity, textvariable=app.status, style="Muted.TLabel")
    nav = {}
    view = "desk"
    wide = False

    def arrange():
        for card in cards:
            card.grid_forget()
        split = view == "desk" and wide and not app.wayland
        content.columnconfigure(0, weight=2, uniform="desk" if split else "")
        content.columnconfigure(1, weight=1 if split else 0, uniform="desk" if split else "")
        if view == "desk" and app.wayland:
            placements = [(device, 0, 0, 1), (tools, 1, 0, 1)]
        elif view == "desk" and split:
            left = ttk_widgets[0]
            right = ttk_widgets[1]
            left.grid(row=0, column=0, sticky="new", padx=(0, 6))
            right.grid(row=0, column=1, sticky="new", padx=(6, 0))
            for column, items in ((0, (portal, tools)), (1, (device, clipboard))):
                for row, card in enumerate(items):
                    _place(card, row, 0, 1, parent=ttk_widgets[column])
            return
        elif view == "desk":
            placements = [(portal, 0, 0, 1), (device, 1, 0, 1), (tools, 2, 0, 1), (clipboard, 3, 0, 1)]
        elif view == "device":
            placements = [(device, 0, 0, 1)]
        elif view == "tools":
            placements = [(tools, 0, 0, 1), (media, 1, 0, 1)]
            if transfer is not None:
                placements.append((transfer, 2, 0, 1))
        else:
            placements = [(settings, 0, 0, 1)]
        for column in ttk_widgets:
            column.grid_forget()
        for card, row, column, span in placements:
            _place(card, row, column, span)

    ttk_widgets = [ttk.Frame(content), ttk.Frame(content)]
    for column in ttk_widgets:
        column.columnconfigure(0, weight=1)

    def show(page):
        nonlocal view
        view = page
        title.configure(text=PAGES[page][0])
        subtitle.configure(text=PAGES[page][1])
        for name, button in nav.items():
            button.configure(style="Selected.Nav.TButton" if name == page else "Nav.TButton")
        arrange()
        viewport.yview_moveto(0)

    def resize(event):
        nonlocal wide
        viewport.itemconfigure(body, width=event.width)
        new_wide = event.width >= 800
        if new_wide != wide:
            wide = new_wide
            arrange()

    for name, (text, _) in PAGES.items():
        button = nav[name] = ttk.Button(rail, text=text, width=16, command=lambda page=name: show(page))
        button.pack(fill="x", pady=2)
    ttk.Button(rail, text="Phím tắt", style="Nav.TButton", command=lambda: _shortcuts(app)).pack(
        side="bottom", fill="x",
    )
    app.show_desk_page = show
    viewport.bind("<Configure>", resize)
    show("desk")


def _place(card, row, column, span, *, parent=None):
    card.grid(in_=parent or card.master, row=row, column=column, columnspan=span, sticky="ew", pady=(0, 10))
    if parent is not None:
        card.lift(parent)


def _pairing(app, panel):
    frame = app.pairing = _card(panel)
    frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
    _heading(frame, "Ghép máy mới").pack(anchor="w")
    _wrapped(frame, "Chọn một cách ghép nối với điện thoại Android.").pack_configure(pady=(4, 13))
    tabs = app.pair_tabs = ttk.Notebook(frame, style="Pair.TNotebook")
    tabs.pack(fill="x")
    tabs.enable_traversal()
    qr = _pair_tab(tabs)
    tabs.add(qr, text="Quét QR")
    _pair_qr(app, qr)

    code = _pair_tab(tabs)
    tabs.add(code, text="Nhập mã 6 số")
    _label(code, "Ghép bằng mã từ điện thoại", style="Strong.Card.TLabel").pack(anchor="w")
    _wrapped(code, "Trong Gỡ lỗi không dây, chọn Ghép nối thiết bị bằng mã ghép nối.")
    fields = ttk.Frame(code, style="Card.TFrame")
    fields.pack(fill="x", pady=(12, 0))
    fields.columnconfigure(0, weight=3)
    fields.columnconfigure(1, weight=2)
    app.pair_address = _pair_field(fields, "IP:cổng ghép", 0, padx=(0, 10))
    app.pair_code = _pair_field(fields, "Mã sáu số", 1, show="•")
    app.pair_button = _RoundedButton(code, text="Ghép bằng mã", command=app.pair_by_code, style="Accent.TButton")
    app.pair_button.surface.pack(anchor="w", pady=(12, 0))

    recovery = app.pair_recovery = _pair_tab(tabs)
    tabs.add(recovery, text="Đã ghép / USB")
    _label(recovery, "Kết nối lại hoặc dùng cáp USB", style="Strong.Card.TLabel").pack(anchor="w")
    _wrapped(recovery, "Nếu đã ghép, lấy IP và cổng ở trang chính Gỡ lỗi không dây. "
                       "Nếu dùng USB, chỉ cắm điện thoại bạn muốn chuyển sang Wi-Fi.")
    fields = ttk.Frame(recovery, style="Card.TFrame")
    fields.pack(fill="x", pady=(12, 0))
    fields.columnconfigure(0, weight=1)
    app.connect_address = _pair_field(fields, "IP:cổng kết nối", 0)
    controls = ttk.Frame(recovery, style="Card.TFrame")
    controls.pack(fill="x", pady=(10, 0))
    app.connect_button, app.find_button, app.usb_bridge_button = _buttons(controls, (
        ("Kết nối thiết bị đã ghép", app.connect_known),
        ("Nhận máy đang kết nối", app.find_connected),
        ("Chuyển USB sang Wi-Fi", app.bridge_usb_wifi),
    ), 2)
    frame.grid_remove()


def _pair_tab(tabs):
    return ttk.Frame(tabs, style="Card.TFrame", padding=(4, 15, 4, 3))


def _pair_field(parent, label, column, *, padx=0, **options):
    _label(parent, label, style="Strong.Card.TLabel").grid(row=0, column=column, sticky="w", padx=padx)
    entry = ttk.Entry(parent, style="Pair.TEntry", width=12, **options)
    entry.grid(row=1, column=column, sticky="ew", padx=padx, pady=(5, 0))
    return entry


def _pair_qr(app, page):
    instructions = ttk.Frame(page, style="Card.TFrame")
    for index, (title, detail) in enumerate((
        ("Kiểm tra Wi-Fi", "Kết nối laptop và điện thoại vào cùng mạng."),
        ("Mở Gỡ lỗi không dây", "Trên Android, vào Tùy chọn nhà phát triển."),
        ("Quét mã từ điện thoại", "Chọn Ghép nối thiết bị bằng mã QR. VietDesk sẽ xác minh và kết nối ngay tại đây."),
    ), 1):
        step = ttk.Frame(instructions, style="Card.TFrame")
        step.pack(fill="x", pady=(0, 10))
        number = tk.Canvas(step, width=25, height=25, borderwidth=0, highlightthickness=0,
                           background=theme.SURFACE, takefocus=False)
        number.create_oval(1, 1, 24, 24, fill=theme.SELECTED, outline="")
        number.create_text(12, 12, text=str(index), fill=theme.ACCENT, font=("TkDefaultFont", 9, "bold"))
        number.pack(side="left", anchor="n", padx=(0, 9))
        copy = ttk.Frame(step, style="Card.TFrame")
        copy.pack(side="left", fill="x", expand=True)
        _label(copy, title, style="Strong.Card.TLabel").pack(anchor="w")
        _wrapped(copy, detail).pack_configure(pady=(2, 0))

    controls = ttk.Frame(instructions, style="Card.TFrame")
    controls.pack(anchor="w")
    app.qr_button = _RoundedButton(controls, text="Hiện QR ghép nối", command=app.show_qr, style="Accent.TButton")
    app.qr_button.surface.pack(side="left")
    app.cancel_button = _RoundedButton(controls, text="Hủy QR", command=app.cancel_qr,
                                       style="Tile.TButton", state="disabled")
    app.cancel_button.surface.pack(side="left", padx=(6, 0))

    preview = _card(page, background=theme.SURFACE, fill=theme.SOFT, padding=14)
    preview.columnconfigure(0, weight=1)
    app.qr_title = tk.StringVar(value="Mã QR ghép nối")
    _label(preview, textvariable=app.qr_title, style="PairPreview.TLabel",
           font=("TkDefaultFont", 11, "bold")).grid(row=0, column=0, pady=(0, 7))
    app.qr_display = _label(preview, style="PairPreview.TLabel")
    app.qr_display.grid(row=1, column=0, pady=(0, 8))
    app.qr_display.grid_remove()
    app.qr_hint = tk.StringVar(value="Mã hiển thị sau khi bạn bấm Hiện QR.")
    app.qr_hint_label = _label(preview, textvariable=app.qr_hint, style="Muted.PairPreview.TLabel",
                              wraplength=210, anchor="center", justify="center")
    app.qr_hint_label.grid(row=2, column=0, sticky="ew")
    app.qr_retry_button = _RoundedButton(
        preview, text="Thử kết nối lại", command=lambda: app.use_device(from_qr=True),
        style="Accent.TButton", background=theme.SOFT,
    )
    app.qr_recovery_button = _RoundedButton(
        preview, text="Nhập địa chỉ kết nối", command=app._show_pair_recovery,
        style="Tile.TButton", background=theme.SOFT,
    )
    for button in (app.qr_retry_button, app.qr_recovery_button):
        button.surface.grid(row=3, column=0, pady=(10, 0))
        button.surface.grid_remove()

    page.columnconfigure(0, weight=1)
    instructions.grid(row=0, column=0, sticky="new")
    preview.grid(row=1, column=0, sticky="ew", pady=(14, 0))
    wide = False

    def arrange(event):
        nonlocal wide
        split = event.width >= 540
        if split == wide:
            return
        wide = split
        preview.grid(row=0 if split else 1, column=1 if split else 0, sticky="new",
                     padx=(18, 0) if split else 0, pady=0 if split else (14, 0))

    page.bind("<Configure>", arrange)


def _portal(app, parent):
    frame = _card(parent)
    _heading(frame, "Vị trí điện thoại").pack(anchor="w")
    row = ttk.Frame(frame, style="Card.TFrame")
    row.pack(fill="x", pady=(4, 8))
    _label(row, "Điện thoại nằm bên nào?", style="Muted.Card.TLabel").pack(side="left")
    app.right = ttk.Radiobutton(row, text="Bên phải", variable=app.side, value="right",
                               command=app.on_layout_changed, style="Card.TRadiobutton")
    app.left = ttk.Radiobutton(row, text="Bên trái", variable=app.side, value="left",
                              command=app.on_layout_changed, style="Card.TRadiobutton")
    app.right.pack(side="right")
    app.left.pack(side="right", padx=(0, 5))
    app.portal_map = tk.Canvas(frame, height=228, width=360, highlightthickness=0, background=theme.SURFACE)
    app.portal_map.pack(fill="x")
    app.portal_map.bind("<Configure>", app.draw_portal)
    app.portal_map.bind("<B1-Motion>", app._drag_portal)
    app.portal_map.bind("<ButtonRelease-1>", app._end_portal_drag)
    app.portal_map.bind("<ButtonPress-1>", app._start_portal_drag)
    app.portal_help = tk.StringVar()
    ttk.Frame(frame, height=8, style="Card.TFrame").pack()
    _wrapped(frame, textvariable=app.portal_help)
    app.switch = _RoundedButton(frame, text="Chuyển sang điện thoại", command=lambda: app.handoff_command(),
                                style="Accent.TButton")
    app.switch.surface.pack(anchor="w", pady=(7, 7))

    def toggle_layout_options():
        if options.winfo_manager():
            options.pack_forget()
            settings_button.configure(text="▸  Tùy chỉnh chuyển chuột")
        else:
            options.pack(fill="x", pady=(6, 0))
            settings_button.configure(text="▾  Tùy chỉnh chuyển chuột")

    settings_button = ttk.Button(frame, text="▸  Tùy chỉnh chuyển chuột", command=toggle_layout_options,
                                 style="Nav.TButton")
    settings_button.pack(fill="x")
    options = ttk.Frame(frame, style="Card.TFrame")
    app.portal_label = _label(options, style="Muted.Card.TLabel")
    app.portal_label.pack(anchor="w")
    app.portal_slider = ttk.Scale(options, from_=5, to=70, variable=app.portal_top, command=app._on_slider_drag)
    app.portal_slider.pack(fill="x")
    app.lock_check = ttk.Checkbutton(options, text="Giữ chuột ở laptop", variable=app.mouse_locked_var,
                                    command=app.on_mouse_lock_changed, style="Card.TCheckbutton")
    app.lock_check.pack(anchor="w")
    if sys.platform == "win32":
        app.test_check = ttk.Checkbutton(options, text="Thử cổng mép tại chỗ", variable=app.test_mode_var,
                                        command=app.on_test_mode_changed, style="Card.TCheckbutton")
        app.test_check.pack(anchor="w")
    return frame


def _device(app, parent):
    frame = _card(parent)
    header = ttk.Frame(frame, style="Card.TFrame")
    header.pack(fill="x", pady=(0, 9))
    _heading(header, "Điện thoại").pack(side="left")
    app.stage_badge = tk.Label(header, textvariable=app.stage_var, background=theme.SOFT,
                              foreground=theme.MUTED, padx=8, pady=4, font=("TkDefaultFont", 9, "bold"))
    app.stage_badge.pack(side="right")
    _wrapped(frame, textvariable=app.device_label, style="Strong.Card.TLabel")
    app.telemetry_label = _wrapped(frame, textvariable=app.telemetry_var)
    app.device_hint_label = _wrapped(frame, textvariable=app.hint_var)
    app.device_hint_label.pack_configure(pady=(4, 0))
    app.saved_device_row = ttk.Frame(frame, style="Card.TFrame")
    _label(app.saved_device_row, "Máy đã lưu", style="Strong.Card.TLabel").pack(anchor="w")
    app.saved_device_combo = ttk.Combobox(app.saved_device_row, state="readonly", width=12)
    app.saved_device_combo.pack(fill="x", pady=(4, 0))
    app.saved_device_combo.bind("<<ComboboxSelected>>", app.on_saved_device_selected)
    app.auto_reconnect_check = ttk.Checkbutton(
        frame, text="Tự kết nối lại", variable=app.auto_reconnect_var,
        command=app.on_reconnect_preferences_changed, style="Card.TCheckbutton",
    )
    app.auto_reconnect_check.pack(anchor="w", pady=(6, 0))
    app.prefer_usb_check = ttk.Checkbutton(
        frame, text="Ưu tiên USB", variable=app.prefer_usb_var,
        command=app.on_reconnect_preferences_changed, style="Card.TCheckbutton",
    )
    app.prefer_usb_check.pack(anchor="w")
    app.remembered_button = _RoundedButton(frame, text="Kết nối lại điện thoại", command=app.connect_saved,
                                            style="Tile.TButton")
    app.confirm = _RoundedButton(frame, text="Dùng thiết bị này", command=app.use_device, style="Accent.TButton")
    app.stop = _RoundedButton(frame, text="Ngắt kết nối", command=app.stop_session, style="Danger.TButton")
    app.otp_button = ttk.Button(frame, text="Chép mã OTP", command=app.copy_latest_otp)
    return frame


def _clipboard(app, parent):
    frame = _card(parent)
    _heading(frame, "Sao chép và dán").pack(anchor="w", pady=(0, 4))
    _wrapped(frame, textvariable=app.clip_state_var)
    app.shared_clip_check = ttk.Checkbutton(
        frame, text="Chia sẻ văn bản tự động", variable=app.shared_clip_var,
        command=app.on_clipboard_mode_changed, style="Card.TCheckbutton",
    )
    app.shared_clip_check.pack(anchor="w", pady=(5, 0))
    app.pause_clip_check = ttk.Checkbutton(
        frame, text="Tạm dừng chia sẻ", variable=app.clip_paused_var,
        command=app.on_clipboard_pause_changed, style="Card.TCheckbutton",
    )
    app.pause_clip_check.pack(anchor="w")
    _wrapped(frame, "Tạm dừng trước khi sao chép mã OTP hoặc mật khẩu.")
    actions = ttk.Frame(frame, style="Card.TFrame")
    actions.pack(fill="x", pady=(5, 0))
    app.send, app.get = _buttons(actions, (
        ("Gửi sang điện thoại", app.send_clipboard), ("Lấy về laptop", app.get_clipboard),
    ), 1)
    return frame


def _tools(app, parent):
    quick = _card(parent)
    _heading(quick, "Dùng nhanh").pack(anchor="w", pady=(0, 5))
    actions = ttk.Frame(quick, style="Card.TFrame")
    actions.pack(fill="x")
    specs = [("Xem và điều khiển", app.toggle_preview), ("Gõ tiếng Việt · F8", app.open_compose)]
    if sys.platform == "win32":
        specs.extend((
            ("Chuyển tệp", app.open_shelf), ("Điều khiển laptop", app.open_web_companion),
            ("Chụp màn hình", app.copy_screenshot), ("Tìm điện thoại", app.find_phone),
            ("Bảng hiệu năng", app.open_host_panel),
            ("Ứng dụng ghim", app.open_pinned_app),
        ))
    buttons = _buttons(actions, specs, 3 if sys.platform == "win32" else 2, style="Quick.Tile.TButton")
    app.preview_button, app.compose_btn = buttons[:2]
    app.android_tools = buttons[2:]
    if sys.platform == "win32":
        app.host_panel_button = buttons[6]
    if app.wayland:
        app.compose_btn.grid_remove()
        _wrapped(quick, "Trên Wayland, dùng chuột và bàn phím trong cửa sổ điện thoại.")

    media = _card(parent)
    _heading(media, "Màn hình, âm thanh và camera").pack(anchor="w", pady=(0, 5))
    actions = ttk.Frame(media, style="Card.TFrame")
    actions.pack(fill="x")
    app.audio_button, app.record_button, app.camera_button = _buttons(actions, (
        ("Nghe âm thanh điện thoại", app.toggle_audio_bridge),
        ("Quay màn hình điện thoại", app.toggle_recording),
        ("Camera / Webcam", app.open_camera_dialog),
    ), 2)
    transfer = None
    if sys.platform == "win32":
        transfer = _card(parent)
        _heading(transfer, "Tệp, ảnh và ứng dụng").pack(anchor="w", pady=(0, 5))
        actions = ttk.Frame(transfer, style="Card.TFrame")
        actions.pack(fill="x")
        app.android_tools.extend(_buttons(actions, (
            ("Gửi ảnh đã sao chép", app.send_clipboard_image),
            ("Lấy ảnh mới nhất", app.pull_latest_photo),
            ("Lấy tệp tải xuống", app.pull_latest_download),
            ("Chọn vùng VietQR", app.select_vietqr),
            ("Mở ứng dụng Android riêng", app.choose_android_app),
        ), 2))
    return quick, media, transfer


def _settings(app, parent):
    frame = _card(parent)
    _heading(frame, "Màn hình điện thoại").pack(anchor="w")
    options = [
        ("Tắt màn hình thật khi xem điện thoại trên laptop", app.screen_off_var, None),
        ("Phát âm thanh khi xem điện thoại", app.preview_audio_var, app._persist_current_preferences),
    ]
    for text, variable, command in options:
        ttk.Checkbutton(frame, text=text, variable=variable, command=command,
                        style="Card.TCheckbutton").pack(anchor="w")
    if sys.platform == "win32":
        row = ttk.Frame(frame, style="Card.TFrame")
        row.pack(fill="x", pady=(8, 0))
        _label(row, "Màn hình cho cổng mép").pack(anchor="w")
        app.monitor_combo = ttk.Combobox(row, textvariable=app.monitor_choice, state="readonly")
        app.monitor_combo.pack(side="left", fill="x", expand=True)
        app.monitor_combo.bind("<<ComboboxSelected>>", app.on_monitor_selected)
        app.refresh_mon_btn = ttk.Button(row, text="Làm mới", command=app.refresh_monitors_clicked)
        app.refresh_mon_btn.pack(side="right", padx=(6, 0))
    _label(frame, "Thời gian giữ chuột ở mép màn hình").pack(anchor="w", pady=(9, 0))
    app.resistance = ttk.Scale(frame, from_=80, to=300, variable=app.portal_delay, command=app._on_slider_drag)
    app.resistance.pack(fill="x")
    app.delay_label = _label(frame, style="Muted.Card.TLabel")
    app.delay_label.pack(anchor="w")
    _heading(frame, "Thông báo và trình chiếu").pack(anchor="w", pady=(13, 0))
    app.auto_dnd_check = ttk.Checkbutton(
        frame, text="Tự bật Không làm phiền khi dùng Phụ kiện Web", variable=app.auto_dnd_var,
        command=app.on_auto_dnd_changed, style="Card.TCheckbutton",
    )
    app.auto_dnd_check.pack(anchor="w")
    if sys.platform == "win32":
        app.notif_sync_check = ttk.Checkbutton(
            frame, text="Hiện thông báo Android trên Windows và gợi ý mã OTP", variable=app.notif_sync_var,
            command=app.on_notif_sync_changed, style="Card.TCheckbutton",
        )
        app.notif_sync_check.pack(anchor="w")
        ttk.Checkbutton(frame, text="Khóa Windows sau 30 giây mất kết nối điện thoại",
                        variable=app.proximity_var, command=app._proximity_changed,
                        style="Card.TCheckbutton").pack(anchor="w")
    return frame


def _shortcuts(app):
    dialog = tk.Toplevel(app.root)
    dialog.title("Phím tắt VietDesk")
    dialog.transient(app.root)
    panel = _card(dialog)
    panel.pack(fill="both", expand=True)
    shortcuts = ["Alt + C / V  ·  Lấy / gửi văn bản trong scrcpy"] if app.wayland else [
        "F12  ·  Đưa chuột về laptop", "F8  ·  Gõ và dán tiếng Việt",
        "Ctrl + Alt + C / V  ·  Lấy / gửi văn bản",
    ]
    if sys.platform == "win32":
        shortcuts.extend((
            "Ctrl + Alt + S  ·  Chụp màn hình điện thoại", "Ctrl + Alt + P / D  ·  Gửi / lấy ảnh",
            "Ctrl + Alt + Q  ·  Chọn vùng VietQR", "Ctrl + Alt + R  ·  Quay màn hình điện thoại",
        ))
    for text in shortcuts:
        _label(panel, text).pack(anchor="w", pady=2)
    ttk.Button(panel, text="Đóng", command=dialog.destroy).pack(anchor="e", pady=(8, 0))
    dialog.bind("<Escape>", lambda _: dialog.destroy())
