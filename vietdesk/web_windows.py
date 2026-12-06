"""Windows actions made available to the authenticated web remote."""

import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
from uuid import UUID

from .win_input import list_monitors, u

EXTENDED_VKS = {0x21, 0x22, 0x25, 0x27, 0x5B}
KEYS = {
    "mute": (0xAD,), "play": (0xB3,), "previous": (0xB1,), "next": (0xB0,),
    "desktop_left": (0x5B, 0x11, 0x25), "desktop_right": (0x5B, 0x11, 0x27),
    "slide_back": (0x21,), "slide_next": (0x22,),
    "slide_start": (0x74,), "slide_black": (0x42,),
    "copy": (0x11, 0x43), "paste": (0x11, 0x56), "undo": (0x11, 0x5A),
    "alt_tab": (0x12, 0x09), "snip": (0x5B, 0x10, 0x53),
    "vscode_quick": (0x11, 0x50), "vscode_cmd": (0x11, 0x10, 0x50),
    "vscode_term": (0x11, 0xC0), "vscode_fmt": (0x10, 0x12, 0x46),
}
u.keybd_event.argtypes = (w.BYTE, w.BYTE, w.DWORD, c.c_size_t)
u.mouse_event.argtypes = (w.DWORD, w.DWORD, w.DWORD, w.DWORD, c.c_size_t)


def _toggle_mic():
    ole = c.WinDLL("ole32")
    pointer = c.c_void_p
    pointer_out = c.POINTER(pointer)
    ole.CoInitializeEx.argtypes = (pointer, w.DWORD)
    ole.CoCreateInstance.argtypes = (pointer, pointer, w.DWORD, pointer, pointer_out)
    ole.CoCreateInstance.restype = c.c_long

    def guid(value):
        return c.create_string_buffer(UUID(value).bytes_le)

    def com_call(obj, index, result_type, argtypes, *args):
        methods = c.cast(obj, c.POINTER(c.POINTER(pointer))).contents
        return c.WINFUNCTYPE(result_type, pointer, *argtypes)(methods[index])(obj, *args)

    def check(result):
        if result < 0:
            raise OSError("Windows không truy cập được mic mặc định.")

    enumerator, device, volume = pointer(), pointer(), pointer()
    initialized = ole.CoInitializeEx(None, 2)
    if initialized != c.c_long(0x80010106).value:
        check(initialized)
    try:
        check(ole.CoCreateInstance(guid("BCDE0395-E52F-467C-8E3D-C4579291692E"), None, 1,
                                   guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), c.byref(enumerator)))
        check(com_call(enumerator, 4, c.c_long, (c.c_int, c.c_int, pointer_out), 1, 0, c.byref(device)))
        check(com_call(device, 3, c.c_long, (pointer, w.DWORD, pointer, pointer_out),
                       guid("5CDF2C82-841E-4546-9722-0CF74078229A"), 23, None, c.byref(volume)))
        muted = w.BOOL()
        check(com_call(volume, 15, c.c_long, (c.POINTER(w.BOOL),), c.byref(muted)))
        check(com_call(volume, 14, c.c_long, (w.BOOL, pointer), not muted.value, None))
    finally:
        for obj in (volume, device, enumerator):
            if obj:
                com_call(obj, 2, w.ULONG, ())
        if initialized >= 0:
            ole.CoUninitialize()


def _save_uploaded_image(filename, raw):
    dest = Path.home() / "Pictures" / "VietDesk"
    dest.mkdir(parents=True, exist_ok=True)
    final_path = dest / filename
    part_path = dest / f".{filename}.{os.getpid()}.part"
    try:
        part_path.write_bytes(raw)
        os.replace(part_path, final_path)
        return final_path
    except Exception:
        part_path.unlink(missing_ok=True)
        raise


def execute(action, value, root, hud, monitor_device):
    if action in KEYS:
        for key in KEYS[action]:
            u.keybd_event(key, 0, int(key in EXTENDED_VKS), 0)
        for key in reversed(KEYS[action]):
            u.keybd_event(key, 0, 2 | int(key in EXTENDED_VKS), 0)
    elif action == "lock":
        if not u.LockWorkStation():
            raise OSError("Windows không khóa được phiên làm việc.")
    elif action == "mic":
        _toggle_mic()
    elif action == "move":
        point = w.POINT()
        if u.GetCursorPos(c.byref(point)):
            u.SetCursorPos(point.x + round(value[0] * 1.5), point.y + round(value[1] * 1.5))
    elif action == "click":
        u.mouse_event(0x0002, 0, 0, 0, 0)
        u.mouse_event(0x0004, 0, 0, 0, 0)
    elif action == "right_click":
        u.mouse_event(0x0008, 0, 0, 0, 0)
        u.mouse_event(0x0010, 0, 0, 0, 0)
    elif action == "scroll":
        dx, dy = value
        if dy:
            u.mouse_event(0x0800, 0, 0, w.DWORD(c.c_int(round(dy * 3)).value), 0)
        if dx:
            u.mouse_event(0x01000, 0, 0, w.DWORD(c.c_int(round(-dx * 3)).value), 0)
    elif action == "laser":
        monitors = list_monitors()
        if monitors:
            chosen = next((mon for mon in monitors if mon.device == monitor_device),
                          next((mon for mon in monitors if not mon.primary), monitors[0]))
            x = chosen.left + round(value[0] * (chosen.right - chosen.left - 13))
            y = chosen.top + round(value[1] * (chosen.bottom - chosen.top - 13))
            hud.show_laser(x, y)
    elif action == "text":
        from .win_clipboard import write_unicode_clipboard

        if not write_unicode_clipboard(value, owner=root.winfo_id(), mark_private=True):
            raise OSError("Clipboard Windows đang bận.")
    elif action == "image_upload":
        from .win_images import copy_image

        filename, raw = value
        saved = _save_uploaded_image(filename, raw)
        copy_image(raw, owner=root.winfo_id())
        return saved
