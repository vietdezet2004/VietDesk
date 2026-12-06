"""Native Windows screen capture, image decoding/encoding and private image clipboard."""

import ctypes as c
from ctypes import wintypes as w
import struct
import time
import zlib

from .actions import PNG_SIGNATURE
from .win_clipboard import FMT_CAN_CLOUD, FMT_CAN_HISTORY, FMT_EXCLUDE_MONITOR, _alloc_bytes, k, u

CF_BITMAP = 2
CF_DIB = 8
MAX_PIXELS = 20_000_000

gdi = c.WinDLL("gdi32", use_last_error=True)
gdip = c.WinDLL("gdiplus")
stream_lib = c.WinDLL("shlwapi")
ptr = c.c_void_p
out = c.POINTER(ptr)


class GdiStartup(c.Structure):
    _fields_ = [("version", w.UINT), ("callback", ptr), ("no_background_thread", w.BOOL),
                ("no_external_codecs", w.BOOL)]


class BITMAP(c.Structure):
    _fields_ = [
        ("bmType", w.LONG), ("bmWidth", w.LONG), ("bmHeight", w.LONG),
        ("bmWidthBytes", w.LONG), ("bmPlanes", w.WORD), ("bmBitsPixel", w.WORD),
        ("bmBits", ptr),
    ]


u.GetDC.argtypes, u.GetDC.restype = (w.HWND,), w.HDC
u.ReleaseDC.argtypes = (w.HWND, w.HDC)
gdi.CreateCompatibleDC.argtypes, gdi.CreateCompatibleDC.restype = (w.HDC,), w.HDC
gdi.CreateCompatibleBitmap.argtypes, gdi.CreateCompatibleBitmap.restype = (w.HDC, c.c_int, c.c_int), w.HBITMAP
gdi.SelectObject.argtypes, gdi.SelectObject.restype = (w.HDC, w.HGDIOBJ), w.HGDIOBJ
gdi.BitBlt.argtypes = (w.HDC, c.c_int, c.c_int, c.c_int, c.c_int, w.HDC, c.c_int, c.c_int, w.DWORD)
gdi.DeleteDC.argtypes = (w.HDC,)
gdi.DeleteObject.argtypes = (w.HGDIOBJ,)
gdi.GetDIBits.argtypes = (w.HDC, w.HBITMAP, w.UINT, w.UINT, ptr, ptr, w.UINT)
gdi.GetObjectW.argtypes, gdi.GetObjectW.restype = (w.HGDIOBJ, c.c_int, ptr), c.c_int
gdip.GdiplusStartup.argtypes = (out, c.POINTER(GdiStartup), ptr)
gdip.GdiplusShutdown.argtypes = (ptr,)
gdip.GdipCreateBitmapFromStream.argtypes = (ptr, out)
gdip.GdipCreateHBITMAPFromBitmap.argtypes = (ptr, out, w.DWORD)
gdip.GdipGetImageWidth.argtypes = (ptr, c.POINTER(w.UINT))
gdip.GdipGetImageHeight.argtypes = (ptr, c.POINTER(w.UINT))
gdip.GdipDisposeImage.argtypes = (ptr,)
stream_lib.SHCreateMemStream.argtypes, stream_lib.SHCreateMemStream.restype = (ptr, w.UINT), ptr


def _check(ok):
    if not ok:
        raise OSError("Windows không tạo được dữ liệu ảnh.")


def _png_from_scanlines(width, height, scanlines):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(scanlines))) + chunk(b"IEND", b""))


def _encode_png_bgra(width, height, pixels, *, top_down=True, swap_rb=False):
    _check(width > 0 and height > 0 and width * height <= MAX_PIXELS)
    stride = width * 4
    _check(len(pixels) >= stride * height)
    rows = bytearray()
    indices = range(0, stride * height, stride) if top_down else range((height - 1) * stride, -1, -stride)
    for start in indices:
        row = pixels[start:start + stride]
        rgb = bytearray(width * 3)
        if swap_rb:
            rgb[0::3], rgb[1::3], rgb[2::3] = row[0::4], row[1::4], row[2::4]
        else:
            rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]
        rows.extend(b"\0")
        rows.extend(rgb)
    return _png_from_scanlines(width, height, rows)


def _extract_png_slice(raw):
    if not raw or not raw.startswith(PNG_SIGNATURE):
        return None
    pos = len(PNG_SIGNATURE)
    limit = len(raw)
    while pos + 12 <= limit:
        length, kind = struct.unpack_from(">I4s", raw, pos)
        end = pos + 12 + length
        if end > limit:
            return None
        if kind == b"IEND":
            return raw[:end]
        pos = end
    return None


def dib_to_png(dib):
    """Convert a 24-bit or 32-bit Windows CF_DIB buffer into PNG bytes."""
    if not dib or len(dib) < 40:
        raise ValueError("Dữ liệu CF_DIB không hợp lệ.")
    header_size, width, raw_height, _planes, bpp, compression, _size = struct.unpack_from("<IiiHHII", dib, 0)
    height = abs(raw_height)
    top_down = raw_height < 0
    if (header_size < 40 or width <= 0 or height <= 0 or width * height > MAX_PIXELS
            or bpp not in (24, 32) or compression not in (0, 3)):
        raise ValueError("Định dạng ảnh CF_DIB không được hỗ trợ.")
    offset = header_size + (12 if compression == 3 and header_size == 40 else 0)
    if bpp == 32:
        swap_rb = False
        if compression == 3 and len(dib) >= 52:
            r_mask, _g_mask, b_mask = struct.unpack_from("<III", dib, 40)
            swap_rb = (r_mask == 0x000000FF and b_mask == 0x00FF0000)
        needed = width * height * 4
        if len(dib) < offset + needed:
            raise ValueError("Dữ liệu điểm ảnh CF_DIB bị thiếu.")
        return _encode_png_bgra(width, height, dib[offset:offset + needed], top_down=top_down, swap_rb=swap_rb)

    row_stride = ((width * 3 + 3) // 4) * 4
    needed = row_stride * height
    if len(dib) < offset + needed:
        raise ValueError("Dữ liệu điểm ảnh CF_DIB 24-bit bị thiếu.")
    payload = dib[offset:offset + needed]
    rows = bytearray()
    indices = range(0, needed, row_stride) if top_down else range((height - 1) * row_stride, -1, -row_stride)
    raw_w = width * 3
    for start in indices:
        row = payload[start:start + raw_w]
        rgb = bytearray(raw_w)
        rgb[0::3], rgb[1::3], rgb[2::3] = row[2::3], row[1::3], row[0::3]
        rows.extend(b"\0")
        rows.extend(rgb)
    return _png_from_scanlines(width, height, rows)


def _bitmap_data(dc, bitmap, width, height, *, top_down=False):
    _check(0 < width * height <= MAX_PIXELS)
    header = c.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, width, -height if top_down else height,
                                                1, 32, 0, width * height * 4, 0, 0, 0, 0))
    pixels = c.create_string_buffer(width * height * 4)
    _check(gdi.GetDIBits(dc, bitmap, 0, height, pixels, header, 0) == height)
    return header.raw[:-1], pixels.raw


def _image_to_dib_and_png(raw_image):
    token, image, bitmap = ptr(), ptr(), ptr()
    _check(gdip.GdiplusStartup(c.byref(token), c.byref(GdiStartup(1, None, False, False)), None) == 0)
    stream = None
    try:
        stream = stream_lib.SHCreateMemStream(raw_image, len(raw_image))
        _check(stream)
        _check(gdip.GdipCreateBitmapFromStream(stream, c.byref(image)) == 0)
        width, height = w.UINT(), w.UINT()
        _check(gdip.GdipGetImageWidth(image, c.byref(width)) == 0)
        _check(gdip.GdipGetImageHeight(image, c.byref(height)) == 0)
        _check(0 < width.value * height.value <= MAX_PIXELS)
        _check(gdip.GdipCreateHBITMAPFromBitmap(image, c.byref(bitmap), 0xFF000000) == 0)
        dc = u.GetDC(None)
        _check(dc)
        try:
            header, pixels = _bitmap_data(dc, bitmap, width.value, height.value)
            dib = header + pixels
            png = raw_image if raw_image.startswith(PNG_SIGNATURE) else _encode_png_bgra(
                width.value, height.value, pixels, top_down=False
            )
            return dib, png
        finally:
            u.ReleaseDC(None, dc)
    finally:
        if bitmap:
            gdi.DeleteObject(bitmap)
        if image:
            gdip.GdipDisposeImage(image)
        if stream:
            vtable = c.cast(stream, c.POINTER(c.POINTER(ptr))).contents
            c.WINFUNCTYPE(w.ULONG, ptr)(vtable[2])(stream)
        gdip.GdiplusShutdown(token)


def _png_to_dib(png):
    return _image_to_dib_and_png(png)[0]


def copy_image(raw_image, owner):
    dib, png = _image_to_dib_and_png(raw_image)
    formats = [(CF_DIB, dib), (u.RegisterClipboardFormatW("PNG"), png),
               (FMT_EXCLUDE_MONITOR, b"\1\0\0\0"), (FMT_CAN_HISTORY, b"\0" * 4),
               (FMT_CAN_CLOUD, b"\0" * 4)]
    handles = {}
    try:
        for fmt, data in formats:
            _check(fmt)
            handle = _alloc_bytes(data)
            _check(handle)
            handles[fmt] = handle
        for _ in range(6):
            if u.OpenClipboard(owner):
                break
            time.sleep(0.025)
        else:
            raise OSError("Clipboard Windows đang bận.")
        try:
            _check(u.EmptyClipboard())
            for fmt in (FMT_EXCLUDE_MONITOR, FMT_CAN_HISTORY, FMT_CAN_CLOUD, CF_DIB, formats[1][0]):
                _check(u.SetClipboardData(fmt, handles[fmt]))
                del handles[fmt]
        finally:
            u.CloseClipboard()
    finally:
        for handle in handles.values():
            k.GlobalFree(handle)


def _read_global_bytes(handle, max_bytes=85_000_000):
    if not handle:
        return None
    size = k.GlobalSize(handle)
    if not size or size > max_bytes:
        return None
    locked = k.GlobalLock(handle)
    if not locked:
        return None
    try:
        return c.string_at(locked, size)
    finally:
        k.GlobalUnlock(handle)


def read_clipboard_png(owner=None, retries=6, delay=0.025):
    """Read an image from Windows Clipboard (PNG, CF_DIB, or CF_BITMAP) as PNG bytes."""
    png_fmt = u.RegisterClipboardFormatW("PNG")
    for attempt in range(retries):
        if u.OpenClipboard(owner):
            try:
                if png_fmt and u.IsClipboardFormatAvailable(png_fmt):
                    raw_png = _extract_png_slice(_read_global_bytes(u.GetClipboardData(png_fmt)))
                    if raw_png:
                        return raw_png
                if u.IsClipboardFormatAvailable(CF_DIB):
                    raw_dib = _read_global_bytes(u.GetClipboardData(CF_DIB))
                    if raw_dib:
                        try:
                            return dib_to_png(raw_dib)
                        except ValueError:
                            pass
                if u.IsClipboardFormatAvailable(CF_BITMAP):
                    hbmp = u.GetClipboardData(CF_BITMAP)
                    info = BITMAP()
                    if hbmp and gdi.GetObjectW(hbmp, c.sizeof(BITMAP), c.byref(info)):
                        dc = u.GetDC(None)
                        if dc:
                            try:
                                _, pixels = _bitmap_data(dc, hbmp, info.bmWidth, abs(info.bmHeight), top_down=True)
                                return _encode_png_bgra(info.bmWidth, abs(info.bmHeight), pixels, top_down=True)
                            finally:
                                u.ReleaseDC(None, dc)
                return None
            finally:
                u.CloseClipboard()
        if attempt + 1 < retries:
            time.sleep(delay)
    raise OSError("Clipboard Windows đang bận.")


def capture_region(x, y, width, height):
    dc = u.GetDC(None)
    _check(dc)
    memory = bitmap = None
    try:
        memory = gdi.CreateCompatibleDC(dc)
        bitmap = gdi.CreateCompatibleBitmap(dc, width, height)
        _check(memory and bitmap)
        old = gdi.SelectObject(memory, bitmap)
        _check(old)
        try:
            _check(gdi.BitBlt(memory, 0, 0, width, height, dc, x, y, 0x40CC0020))
        finally:
            gdi.SelectObject(memory, old)
        _, pixels = _bitmap_data(dc, bitmap, width, height, top_down=True)
    finally:
        if bitmap:
            gdi.DeleteObject(bitmap)
        if memory:
            gdi.DeleteDC(memory)
        u.ReleaseDC(None, dc)
    return _encode_png_bgra(width, height, pixels, top_down=True)
