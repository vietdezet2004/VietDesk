"""Select one explicitly confirmed wireless ADB transport."""

from dataclasses import dataclass
from ipaddress import ip_address
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import time


PAIRING = "_adb-tls-pairing._tcp"
CONNECT = "_adb-tls-connect._tcp"
GUID = re.compile(r"\[guid=([\w.-]+)\]")
WLAN_INET_RE = re.compile(r"\bwlan\d*\b[^\n]*?\binet\s+(\d{1,3}(?:\.\d{1,3}){3})(?:/\d+)?")
WLAN_ROUTE_RE = re.compile(r"\bdev\s+wlan\d*\b[^\n]*?\bsrc\s+(\d{1,3}(?:\.\d{1,3}){3})\b")


def endpoint(value):
    host, sep, port = value.strip().rpartition(":")
    if not sep or not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError("Nhập địa chỉ IP:cổng hiện trên điện thoại.")
    address = ip_address(host)
    if address.version != 4 or not address.is_private or address.is_loopback or address.is_unspecified:
        raise ValueError("Bản này dùng địa chỉ IPv4 trong mạng nội bộ.")
    return f"{address}:{int(port)}"


@dataclass(frozen=True)
class Service:
    name: str
    kind: str
    address: str


def services_from(text):
    result = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 3 or fields[1].rstrip(".") not in (PAIRING, CONNECT):
            continue
        try:
            address = endpoint(fields[2])
        except ValueError:
            continue
        result.append(Service(fields[0].rstrip("."), fields[1].rstrip("."), address))
    return result


def qr_invitation():
    name = "studio-vietdesk-" + secrets.token_hex(6)
    password = secrets.token_urlsafe(18)
    return name, password, f"WIFI:T:ADB;S:{name};P:{password};;"


def online_from(devices):
    return {fields[0] for line in devices.splitlines()
            if len(fields := line.split()) >= 2 and fields[1] == "device"}


def is_usb_serial(serial):
    return (
        isinstance(serial, str)
        and bool(serial)
        and ":" not in serial
        and not serial.startswith("emulator-")
        and not serial.endswith("." + CONNECT)
        and not serial.endswith("." + PAIRING)
    )


def usb_devices(devices):
    return sorted(serial for serial in online_from(devices) if is_usb_serial(serial))


def usb_profile_guid(usb_serial):
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "-", str(usb_serial or "")).strip("-")[:80]
    return f"adb-usb-{cleaned}" if cleaned else ""


def extract_wifi_ip(output):
    text = output or ""
    for pattern in (WLAN_INET_RE, WLAN_ROUTE_RE):
        for match in pattern.finditer(text):
            candidate = match.group(1)
            try:
                endpoint(f"{candidate}:5555")
                return candidate
            except ValueError:
                continue
    return None


def mdns_serial(item):
    return item.name + "." + CONNECT


def wireless_transports(devices, discovered):
    """List authenticated Wi-Fi transports without conflating separate phones."""
    online = online_from(devices)
    connected = {serial for serial in online if serial.endswith("." + CONNECT)}
    for item in discovered:
        if item.kind == CONNECT and item.address in online and mdns_serial(item) not in connected:
            connected.add(item.address)
    duplicates = {item.address for item in discovered if item.kind == CONNECT and mdns_serial(item) in connected}
    for serial in online - duplicates:
        if ":" in serial:
            try:
                connected.add(endpoint(serial))
            except ValueError:
                pass
    return sorted(connected)


def _services_for_guid(discovered, guid):
    return [item for item in discovered if guid and item.kind == CONNECT
            and (item.name == guid or item.name.startswith(guid + "-"))]


def select_transport(devices, guid, discovered, manual=""):
    """Only use a GUID linked to this pairing or an endpoint chosen by the user."""
    online = online_from(devices)
    if manual:
        if manual in online:
            return manual
        matches = {mdns_serial(item) for item in discovered if item.kind == CONNECT and item.address == manual} & online
        return next(iter(matches)) if len(matches) == 1 else None
    if not guid:
        return None
    services = _services_for_guid(discovered, guid)
    hosts = {item.address for item in services}
    candidates = {serial for serial in online if serial == guid + "." + CONNECT}
    for item in services:
        if mdns_serial(item) in online:
            candidates.add(mdns_serial(item))
        elif item.address in online:
            candidates.add(item.address)
    matches = candidates if len(hosts) <= 1 else set()
    return next(iter(matches)) if len(matches) == 1 else None


class Adb:
    def __init__(self, executable):
        self.executable = str(Path(executable).resolve(strict=True))
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            self.port = reserved.getsockname()[1]
        self.started = False
        self.env = dict(os.environ)
        self.env.pop("ADB_SERVER_SOCKET", None)
        self.env.pop("ANDROID_ADB_SERVER_PORT", None)

    def command(self, *args, serial=None):
        base = [self.executable, "-P", str(self.port)]
        if serial is not None:
            base.extend(["-s", serial])
        return base + list(args)

    def run(self, *args, serial=None, secret=None, timeout=8):
        input_options = {"input": secret} if secret is not None else {"stdin": subprocess.DEVNULL}
        try:
            result = subprocess.run(
                self.command(*args, serial=serial), capture_output=True,
                encoding="utf-8", errors="replace", timeout=timeout, env=self.env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                **input_options,
            )
        except subprocess.TimeoutExpired:
            # Arguments may contain a private file path or a one-time invitation.
            raise subprocess.TimeoutExpired(["adb", args[0]], timeout) from None
        if result.returncode:
            raise RuntimeError("ADB không thực hiện được yêu cầu: " + args[0])
        return result.stdout.strip()

    def start(self):
        if not self.started:
            self.run("start-server")
            self.started = True

    def services(self):
        return services_from(self.run("mdns", "services"))

    def pair(self, address, password):
        message = self.run("pair", endpoint(address), secret=password + "\n", timeout=20)
        if not message.startswith("Successfully paired"):
            raise RuntimeError("Điện thoại từ chối ghép nối hoặc mã đã hết hiệu lực.")
        match = GUID.search(message)
        return match.group(1) if match else None

    def connect(self, address):
        serial = endpoint(address)
        devices = self.run("devices")
        try:
            discovered = self.services()
        except (RuntimeError, subprocess.TimeoutExpired):
            discovered = []
        existing = select_transport(devices, None, discovered, serial)
        if existing:
            return existing
        self.run("connect", serial)
        if select_transport(self.run("devices"), None, [], serial) != serial:
            raise RuntimeError("ADB chưa xác thực được thiết bị ở địa chỉ đã nhập.")
        return serial

    def resolve(self, guid):
        return select_transport(self.run("devices"), guid, self.services())

    def discovered_endpoint(self, guid):
        addresses = {service.address for service in _services_for_guid(self.services(), guid)}
        return next(iter(addresses)) if len(addresses) == 1 else ""

    def connected_wireless(self):
        devices = self.run("devices")
        try:
            return wireless_transports(devices, self.services())
        except (RuntimeError, subprocess.TimeoutExpired):
            return wireless_transports(devices, [])

    def reconnect_wireless(self):
        """Try already-authorized ADB endpoints advertised on the local network."""
        connected = self.connected_wireless()
        if connected:
            return connected
        try:
            targets = dict.fromkeys(item.address for item in self.services() if item.kind == CONNECT)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            return []
        connected = set()
        for address in targets:
            try:
                serial = self.connect(address)
                self.run("shell", "true", serial=serial, timeout=3)
            except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
                continue
            connected.add(serial)
        return sorted(connected)

    def connected_usb(self):
        return usb_devices(self.run("devices"))

    def bridge_usb_to_wifi(self, usb_serial, port=5555, retries=5, retry_delay=0.55):
        if not is_usb_serial(usb_serial):
            raise ValueError("Chọn một thiết bị Android đang cắm cáp USB.")
        port_num = int(port)
        if not 1024 <= port_num <= 65535:
            raise ValueError("Cổng TCP/IP ADB phải nằm trong khoảng 1024–65535.")
        probe = (
            "ip -o -4 addr show wlan0 2>/dev/null; "
            "ip -o -4 addr show wlan1 2>/dev/null; "
            "ip route get 1.1.1.1 2>/dev/null"
        )
        ip_out = self.run("shell", probe, serial=usb_serial, timeout=6)
        host = extract_wifi_ip(ip_out)
        if not host:
            raise RuntimeError("Điện thoại chưa kết nối cùng mạng Wi-Fi nội bộ.")
        target = endpoint(f"{host}:{port_num}")
        self.run("tcpip", str(port_num), serial=usb_serial, timeout=10)
        for attempt in range(max(1, int(retries))):
            if retry_delay > 0:
                time.sleep(retry_delay if attempt else min(0.3, retry_delay))
            try:
                self.run("connect", target, timeout=6)
            except (RuntimeError, subprocess.TimeoutExpired):
                pass
            if target in online_from(self.run("devices")):
                return target
        raise RuntimeError("Đã bật cổng không dây qua USB nhưng chưa kết nối được tới " + target)

    def close(self):
        if self.started:
            try:
                self.run("kill-server", timeout=4)
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                pass
            self.started = False
