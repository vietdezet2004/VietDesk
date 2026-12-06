"""Small subset of the pinned scrcpy v5.0.1 control protocol."""

import struct


LIMIT = 256 * 1024
KEYBOARD, MOUSE, NAVIGATION = 1, 2, 3

# USB HID boot keyboard and a relative, three-button mouse with vertical wheel.
KEYBOARD_DESCRIPTOR = bytes.fromhex(
    "05 01 09 06 A1 01 05 07 19 E0 29 E7 15 00 25 01 75 01 95 08 81 02 "
    "95 01 75 08 81 03 95 05 75 01 05 08 19 01 29 05 91 02 "
    "95 01 75 03 91 03 95 06 75 08 15 00 25 65 05 07 19 00 29 65 81 00 C0"
)
MOUSE_DESCRIPTOR = bytes.fromhex(
    "05 01 09 02 A1 01 09 01 A1 00 05 09 19 01 29 03 15 00 25 01 95 03 75 01 81 02 "
    "95 01 75 05 81 03 05 01 09 30 09 31 09 38 15 81 25 7F 75 08 95 03 81 06 C0 C0"
)
# Consumer usages AL Select Task/Application, AC Home and AC Back.
NAVIGATION_DESCRIPTOR = bytes.fromhex(
    "05 0C 09 01 A1 01 0A 24 02 0A 23 02 0A A2 01 "
    "15 00 25 01 75 01 95 03 81 02 75 01 95 05 81 03 C0"
)


def create(device_id, descriptor):
    name = b"VietDesk"
    return struct.pack(">BHHHB", 12, device_id, 0, 0, len(name)) + name + struct.pack(">H", len(descriptor)) + descriptor


def report(device_id, data):
    return struct.pack(">BHH", 13, device_id, len(data)) + data


def destroy(device_id):
    return struct.pack(">BH", 14, device_id)


def keyboard(keys):
    modifier = sum(1 << (key - 224) for key in keys if 224 <= key <= 231)
    ordinary = sorted(key for key in keys if 0 < key <= 101)
    if len(ordinary) > 6:
        ordinary = [1] * 6
    return report(KEYBOARD, bytes([modifier, 0, *ordinary, *([0] * (6 - len(ordinary)))]))


def mouse(buttons, dx=0, dy=0, wheel=0):
    return report(MOUSE, struct.pack(">Bbbb", buttons, dx, dy, wheel))


def navigate(action):
    return report(NAVIGATION, bytes(({"back": 1, "home": 2, "recent": 4}[action],))) + report(NAVIGATION, b"\0")


def clipboard_set(text, sequence):
    data = text.encode("utf-8")
    if not data or len(data) > LIMIT - 14:
        raise ValueError("Clipboard trống hoặc vượt giới hạn văn bản của phiên.")
    return struct.pack(">BQBI", 9, sequence, 0, len(data)) + data


def read_exact(stream, length):
    data = stream.read(length)
    if len(data) != length:
        raise EOFError("Kênh điều khiển Android đã ngắt.")
    return data


def device_message(stream):
    kind = read_exact(stream, 1)[0]
    if kind == 0:
        length, = struct.unpack(">I", read_exact(stream, 4))
        if length > LIMIT - 5:
            raise ValueError("Phản hồi clipboard vượt giới hạn.")
        return kind, read_exact(stream, length).decode("utf-8")
    if kind == 1:
        return kind, struct.unpack(">Q", read_exact(stream, 8))[0]
    if kind == 2:
        _, length = struct.unpack(">HH", read_exact(stream, 4))
        return kind, read_exact(stream, length)
    raise ValueError("Thiết bị trả về gói điều khiển không được hỗ trợ.")
