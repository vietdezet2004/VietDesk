"""Windows event-driven shared clipboard listener with echo suppression and privacy tags."""

import ctypes as c
from ctypes import wintypes as w
import threading
import time

from . import protocol as wire

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
WM_CLIPBOARDUPDATE = 0x031D
WM_QUIT = 0x0012
WM_APP_WRITE = 0x8010
HWND_MESSAGE = w.HWND(-3)

u = c.WinDLL("user32", use_last_error=True)
k = c.WinDLL("kernel32", use_last_error=True)
LRESULT = c.c_ssize_t
WNDPROC = c.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WNDCLASSW(c.Structure):
    _fields_ = [
        ("style", w.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", c.c_int),
        ("cbWndExtra", c.c_int),
        ("hInstance", w.HINSTANCE),
        ("hIcon", w.HANDLE),
        ("hCursor", w.HANDLE),
        ("hbrBackground", w.HANDLE),
        ("lpszMenuName", w.LPCWSTR),
        ("lpszClassName", w.LPCWSTR),
    ]


u.RegisterClassW.argtypes = (c.POINTER(WNDCLASSW),)
u.RegisterClassW.restype = w.ATOM
u.CreateWindowExW.argtypes = (
    w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
    c.c_int, c.c_int, c.c_int, c.c_int,
    w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID,
)
u.CreateWindowExW.restype = w.HWND
u.DestroyWindow.argtypes = (w.HWND,)
u.DestroyWindow.restype = w.BOOL
u.DefWindowProcW.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
u.DefWindowProcW.restype = LRESULT
u.SetWindowLongPtrW.argtypes = (w.HWND, c.c_int, c.c_ssize_t)
u.SetWindowLongPtrW.restype = c.c_ssize_t
u.AddClipboardFormatListener.argtypes = (w.HWND,)
u.AddClipboardFormatListener.restype = w.BOOL
u.RemoveClipboardFormatListener.argtypes = (w.HWND,)
u.RemoveClipboardFormatListener.restype = w.BOOL
u.GetClipboardSequenceNumber.argtypes = ()
u.GetClipboardSequenceNumber.restype = w.DWORD
u.OpenClipboard.argtypes = (w.HWND,)
u.OpenClipboard.restype = w.BOOL
u.CloseClipboard.argtypes = ()
u.CloseClipboard.restype = w.BOOL
u.EmptyClipboard.argtypes = ()
u.EmptyClipboard.restype = w.BOOL
u.IsClipboardFormatAvailable.argtypes = (w.UINT,)
u.IsClipboardFormatAvailable.restype = w.BOOL
u.GetClipboardData.argtypes = (w.UINT,)
u.GetClipboardData.restype = w.HANDLE
u.SetClipboardData.argtypes = (w.UINT, w.HANDLE)
u.SetClipboardData.restype = w.HANDLE
u.RegisterClipboardFormatW.argtypes = (w.LPCWSTR,)
u.RegisterClipboardFormatW.restype = w.UINT
u.PostThreadMessageW.argtypes = (w.DWORD, w.UINT, w.WPARAM, w.LPARAM)

k.GlobalAlloc.argtypes = (w.UINT, c.c_size_t)
k.GlobalAlloc.restype = w.HGLOBAL
k.GlobalFree.argtypes = (w.HGLOBAL,)
k.GlobalFree.restype = w.HGLOBAL
k.GlobalLock.argtypes = (w.HGLOBAL,)
k.GlobalLock.restype = c.c_void_p
k.GlobalUnlock.argtypes = (w.HGLOBAL,)
k.GlobalUnlock.restype = w.BOOL
k.GlobalSize.argtypes = (w.HGLOBAL,)
k.GlobalSize.restype = c.c_size_t
k.GetModuleHandleW.argtypes = (w.LPCWSTR,)
k.GetModuleHandleW.restype = w.HMODULE

_CLASS_LOCK = threading.Lock()
_CLASS_NAME = "VietDeskClipboardListener"
_CLASS_READY = False

FMT_EXCLUDE_MONITOR = u.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
FMT_CAN_HISTORY = u.RegisterClipboardFormatW("CanIncludeInClipboardHistory")
FMT_CAN_CLOUD = u.RegisterClipboardFormatW("CanUploadToCloudClipboard")


def normalize_for_windows(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")


def _alloc_bytes(raw):
    handle = k.GlobalAlloc(GMEM_MOVEABLE, len(raw))
    if not handle:
        return None
    ptr = k.GlobalLock(handle)
    if not ptr:
        k.GlobalFree(handle)
        return None
    try:
        c.memmove(ptr, raw, len(raw))
    finally:
        k.GlobalUnlock(handle)
    return handle


def _dword_flag_is_zero(fmt):
    if not fmt or not u.IsClipboardFormatAvailable(fmt):
        return False
    handle = u.GetClipboardData(fmt)
    if not handle or k.GlobalSize(handle) < 4:
        return False
    ptr = k.GlobalLock(handle)
    if not ptr:
        return False
    try:
        value = c.c_uint32.from_address(ptr).value
        return value == 0
    finally:
        k.GlobalUnlock(handle)


def clipboard_is_private():
    """Respect Windows privacy markers set by password managers or sensitive apps."""
    if FMT_EXCLUDE_MONITOR and u.IsClipboardFormatAvailable(FMT_EXCLUDE_MONITOR):
        return True
    if _dword_flag_is_zero(FMT_CAN_CLOUD) or _dword_flag_is_zero(FMT_CAN_HISTORY):
        return True
    return False


def read_unicode_clipboard(owner=None, retries=5, delay=0.025, abort_check=None):
    """Read UTF-16LE text outside input hooks, retrying briefly if another app holds the clipboard."""
    for attempt in range(retries):
        if abort_check and abort_check():
            return None
        if u.OpenClipboard(owner):
            try:
                if clipboard_is_private() or not u.IsClipboardFormatAvailable(CF_UNICODETEXT):
                    return None
                handle = u.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return None
                size = k.GlobalSize(handle)
                if not size or size > wire.LIMIT * 2:
                    return None
                ptr = k.GlobalLock(handle)
                if not ptr:
                    return None
                try:
                    raw = c.string_at(ptr, size)
                finally:
                    k.GlobalUnlock(handle)
                text = raw.decode("utf-16-le", errors="replace").split("\x00", 1)[0]
                if not text or len(text.encode("utf-8")) > wire.LIMIT - 14:
                    return None
                return text
            finally:
                u.CloseClipboard()
        if attempt + 1 < retries:
            time.sleep(delay)
    return None


def write_unicode_clipboard(text, owner=None, mark_private=True, retries=5, delay=0.025):
    """Write Unicode text and tag it against Windows Cloud/History harvesting."""
    if not text:
        return None
    encoded = normalize_for_windows(text).encode("utf-16-le") + b"\x00\x00"
    return write_clipboard_formats([(CF_UNICODETEXT, encoded)], owner, mark_private, retries, delay)


def write_clipboard_formats(formats, owner, mark_private=True, retries=5, delay=0.025):
    """Publish privacy markers before data. Leave sensitive data unpublished if marking fails."""
    formats = list(formats)
    if mark_private:
        privacy_formats = (FMT_EXCLUDE_MONITOR, FMT_CAN_HISTORY, FMT_CAN_CLOUD)
        if not all(privacy_formats):
            return None
        formats = [(fmt, b"\x00" * 4) for fmt in privacy_formats] + formats
    for attempt in range(retries):
        if u.OpenClipboard(owner):
            handles = {}
            try:
                for fmt, data in formats:
                    if not fmt or fmt in handles:
                        return None
                    handle = _alloc_bytes(data)
                    if not handle:
                        return None
                    handles[fmt] = handle
                if not u.EmptyClipboard():
                    return None
                for fmt, _ in formats:
                    if not u.SetClipboardData(fmt, handles[fmt]):
                        u.EmptyClipboard()
                        return None
                    del handles[fmt]
                return u.GetClipboardSequenceNumber()
            finally:
                for handle in handles.values():
                    k.GlobalFree(handle)
                u.CloseClipboard()
        if attempt + 1 < retries:
            time.sleep(delay)
    return None


def clear_clipboard_if_sequence(expected_seq, owner=None, retries=4, delay=0.025):
    """Clear clipboard only if its sequence number still matches our sensitive write."""
    if expected_seq is None or u.GetClipboardSequenceNumber() != expected_seq:
        return False
    for attempt in range(retries):
        if u.OpenClipboard(owner):
            try:
                if u.GetClipboardSequenceNumber() != expected_seq:
                    return False
                return bool(u.EmptyClipboard())
            finally:
                u.CloseClipboard()
        if attempt + 1 < retries:
            time.sleep(delay)
    return False


class WindowsClipboardSync:
    """Watch local clipboard updates and push only new user copies when unpaused."""

    def __init__(self, on_local_copy):
        self.on_local_copy = on_local_copy
        self.paused = False
        self.closed = threading.Event()
        self._lock = threading.Lock()
        self._thread_id = None
        self._last_seen_seq = 0
        self._own_seq = 0
        self._own_norm = None
        self._pending_write = None
        self._ready = threading.Event()
        self._worker = threading.Thread(target=self._run, daemon=True, name="vietdesk-win-clip")
        self._worker.start()
        self._ready.wait(timeout=1.5)

    def set_paused(self, paused):
        with self._lock:
            self.paused = bool(paused)
            self._pending_write = None
            # Anchor at the current sequence so unpausing never replays stale clipboard content.
            self._last_seen_seq = u.GetClipboardSequenceNumber()

    def apply_remote(self, text):
        if not text or self.closed.is_set():
            return
        with self._lock:
            if self.paused:
                return
            self._pending_write = text
            tid = self._thread_id
        if tid:
            u.PostThreadMessageW(tid, WM_APP_WRITE, 0, 0)

    def close(self):
        if self.closed.is_set():
            return
        self.closed.set()
        with self._lock:
            self._pending_write = None
            tid = self._thread_id
        if tid:
            u.PostThreadMessageW(tid, WM_QUIT, 0, 0)
        self._worker.join(timeout=1.5)

    def _handle_clipboard_update(self, hwnd):
        seq = u.GetClipboardSequenceNumber()
        with self._lock:
            if seq == self._last_seen_seq:
                return
            self._last_seen_seq = seq
            if self.paused or seq == self._own_seq:
                return
            own_norm = self._own_norm

        def superseded():
            return self.closed.is_set() or self.paused or u.GetClipboardSequenceNumber() != seq

        text = read_unicode_clipboard(hwnd, abort_check=superseded)
        if not text or superseded():
            return
        norm = text.replace("\r\n", "\n").replace("\r", "\n")
        if own_norm is not None and norm == own_norm:
            with self._lock:
                self._own_norm = None
            return
        self.on_local_copy(text)

    def _flush_remote_write(self, hwnd):
        with self._lock:
            text = self._pending_write
            self._pending_write = None
            if not text or self.paused or self.closed.is_set():
                return
            norm = text.replace("\r\n", "\n").replace("\r", "\n")
            self._own_norm = norm
        seq = write_unicode_clipboard(text, hwnd, mark_private=True)
        if seq is not None:
            with self._lock:
                self._own_seq = seq
                self._last_seen_seq = seq

    def _run(self):
        global _CLASS_READY
        handle = k.GetModuleHandleW(None)

        def wnd_proc(hwnd, msg, wparam, lparam):
            if msg == WM_CLIPBOARDUPDATE:
                self._handle_clipboard_update(hwnd)
                return 0
            return u.DefWindowProcW(hwnd, msg, wparam, lparam)

        proc = WNDPROC(wnd_proc)
        with _CLASS_LOCK:
            if not _CLASS_READY:
                wc = WNDCLASSW()
                wc.lpfnWndProc = u.DefWindowProcW
                wc.hInstance = handle
                wc.lpszClassName = _CLASS_NAME
                if u.RegisterClassW(c.byref(wc)) or c.get_last_error() == 1410:
                    _CLASS_READY = True

        self._proc = proc
        msg = w.MSG()
        u.PeekMessageW(c.byref(msg), None, 0, 0, 0)
        hwnd = u.CreateWindowExW(0, _CLASS_NAME, "VietDeskClip", 0, 0, 0, 0, 0, HWND_MESSAGE, None, handle, None)
        if hwnd:
            u.SetWindowLongPtrW(hwnd, -4, c.cast(proc, c.c_void_p).value)
        listening = bool(hwnd and u.AddClipboardFormatListener(hwnd))
        with self._lock:
            self._thread_id = k.GetCurrentThreadId()
            self._last_seen_seq = u.GetClipboardSequenceNumber()
        self._ready.set()
        try:
            if not listening:
                return
            while not self.closed.is_set() and u.GetMessageW(c.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_APP_WRITE:
                    self._flush_remote_write(hwnd)
                elif msg.message == WM_CLIPBOARDUPDATE:
                    self._handle_clipboard_update(hwnd)
                else:
                    u.TranslateMessage(c.byref(msg))
                    u.DispatchMessageW(c.byref(msg))
        finally:
            if listening and hwnd:
                u.RemoveClipboardFormatListener(hwnd)
            if hwnd:
                u.DestroyWindow(hwnd)
