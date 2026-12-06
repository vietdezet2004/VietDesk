"""Dark VietDesk interface colors and Tk widget styles."""

import ctypes
import sys
from tkinter import ttk


BACKGROUND = "#101211"
SURFACE = "#181B19"
TEXT = "#F5F7F5"
MUTED = "#B4BDB7"
OUTLINE = "#343D37"
SOFT = "#222823"
SELECTED = "#203A2B"
ACCENT = "#6DE69B"
ACCENT_HOVER = "#96F1B7"
ACCENT_INK = "#102318"
DANGER = "#FF858C"
DANGER_BG = "#3D2226"


def apply(root):
    root.configure(background=BACKGROUND)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BACKGROUND, foreground=TEXT, bordercolor=OUTLINE,
                    fieldbackground=SURFACE, troughcolor=OUTLINE, insertcolor=TEXT,
                    lightcolor=SURFACE, darkcolor=SURFACE, focuscolor=ACCENT)
    for name in ("TButton", "TCheckbutton", "TRadiobutton", "TCombobox"):
        style.configure(name, background=SURFACE)
        style.map(name, background=[("active", OUTLINE), ("readonly", SURFACE)],
                  foreground=[("disabled", MUTED), ("readonly", TEXT)])
    style.configure("Card.TFrame", background=SURFACE)
    style.configure("Card.TLabel", background=SURFACE, foreground=TEXT)
    style.configure("Muted.Card.TLabel", foreground=MUTED)
    style.configure("Danger.Card.TLabel", foreground=DANGER)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Logo.TLabel", background=SELECTED, foreground=ACCENT, padding=(9, 2),
                    font=("TkDefaultFont", 16, "bold"))
    style.configure("Title.TLabel", font=("TkDefaultFont", 23, "bold"))
    style.configure("Brand.Card.TLabel", font=("TkDefaultFont", 18, "bold"))
    style.configure("Heading.Card.TLabel", font=("TkDefaultFont", 12, "bold"))
    style.configure("Strong.Card.TLabel", font=("TkDefaultFont", 10, "bold"))
    style.configure("Pair.TNotebook", background=SURFACE, borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure("Pair.TNotebook.Tab", background=SOFT, foreground=MUTED, padding=(12, 8),
                    bordercolor=OUTLINE, lightcolor=SOFT, darkcolor=SOFT,
                    font=("TkDefaultFont", 10, "bold"))
    style.map("Pair.TNotebook.Tab",
              background=[("selected", SELECTED), ("active", OUTLINE)],
              foreground=[("selected", ACCENT), ("active", TEXT)],
              padding=[("selected", (12, 8)), ("!selected", (12, 8))],
              lightcolor=[("selected", SELECTED), ("!selected", SOFT)],
              bordercolor=[("selected", ACCENT)], expand=[("selected", (0, 0, 0, 0))])
    style.configure("PairPreview.TLabel", background=SOFT, foreground=TEXT)
    style.configure("Muted.PairPreview.TLabel", foreground=MUTED)
    style.configure("Success.PairPreview.TLabel", foreground=ACCENT)
    style.configure("Danger.PairPreview.TLabel", foreground=DANGER)
    style.configure("Pair.TEntry", fieldbackground=BACKGROUND, padding=(9, 7))
    style.map("Pair.TEntry", bordercolor=[("focus", ACCENT)])
    style.configure("Accent.TButton", background=ACCENT, foreground=ACCENT_INK, padding=(12, 8),
                    font=("TkDefaultFont", 10, "bold"), focuscolor=ACCENT_INK,
                    bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT)
    style.map("Accent.TButton", background=[("disabled", OUTLINE), ("active", ACCENT_HOVER)],
              bordercolor=[("disabled", OUTLINE), ("active", ACCENT_HOVER)],
              foreground=[("disabled", MUTED), ("!disabled", ACCENT_INK)])
    style.configure("Danger.TButton", background=DANGER_BG, foreground=DANGER,
                    bordercolor=DANGER_BG, lightcolor=DANGER_BG, darkcolor=DANGER_BG, padding=(10, 6))
    style.map("Danger.TButton", background=[("active", DANGER)], foreground=[("active", BACKGROUND)])
    style.configure("Tile.TButton", background=SOFT, padding=(11, 10), anchor="w",
                    bordercolor=OUTLINE, lightcolor=SOFT, darkcolor=SOFT)
    style.map("Tile.TButton", background=[("active", SELECTED)], bordercolor=[("active", ACCENT)])
    style.configure("Quick.Tile.TButton", font=("TkDefaultFont", 10, "bold"), padding=(11, 12))
    for name, parent, padding in (
        ("Rounded.Accent.TButton", "Accent.TButton", (5, 5)),
        ("Rounded.Danger.TButton", "Danger.TButton", (5, 5)),
        ("Rounded.Tile.TButton", "Tile.TButton", (4, 5)),
        ("Rounded.Quick.Tile.TButton", "Quick.Tile.TButton", (4, 7)),
    ):
        style.configure(name, borderwidth=0, relief="flat", padding=padding)
        active_fill = style.lookup(parent, "background", ("active",))
        normal_fill = style.lookup(parent, "background")
        disabled_fill = style.lookup(parent, "background", ("disabled",))
        for option in ("lightcolor", "darkcolor", "bordercolor"):
            style.map(name, **{option: [("disabled", disabled_fill), ("active", active_fill), ("!active", normal_fill)]})
    style.configure("Nav.TButton", background=SURFACE, foreground=MUTED, padding=(9, 7),
                    anchor="w", relief="flat", borderwidth=0)
    style.configure("Selected.Nav.TButton", background=SELECTED, foreground=ACCENT)
    style.map("Selected.Nav.TButton", background=[("active", SELECTED), ("!disabled", SELECTED)])
    for name in ("Card.TCheckbutton", "Card.TRadiobutton"):
        style.configure(name, padding=(0, 4))
        style.map(name, background=[("active", SOFT), ("!disabled", SURFACE)],
                  indicatorbackground=[("selected", ACCENT), ("!selected", BACKGROUND)])
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*Text.background", SURFACE)
    root.option_add("*Text.foreground", TEXT)
    root.option_add("*Text.insertBackground", TEXT)
    if sys.platform == "win32":
        root.update_idletasks()
        user = ctypes.windll.user32
        user.GetParent.argtypes = (ctypes.c_void_p,)
        user.GetParent.restype = ctypes.c_void_p
        hwnd = user.GetParent(root.winfo_id()) or root.winfo_id()
        dark = ctypes.c_int(1)
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
        for attribute in (20, 19):
            if set_attribute(ctypes.c_void_p(hwnd), attribute, ctypes.byref(dark), ctypes.sizeof(dark)) == 0:
                break
