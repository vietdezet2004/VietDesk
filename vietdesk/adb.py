"""Select one explicitly confirmed wireless ADB transport."""

from dataclasses import dataclass
from ipaddress import ip_address
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess


PAIRING = "_adb-tls-pairing._tcp"
CONNECT = "_adb-tls-connect._tcp"
GUID = re.compile(r"\[guid=([\w.-]+)\]")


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


def mdns_serial(item):
    return item.name + "." + CONNECT


def wireless_transports(devices, discovered):
    """List authenticated Wi-Fi transports without conflating separate phones."""
    online = online_from(devices)
    connected = {serial for serial in online if serial.endswith("." + CONNECT)}
    for item in discovered:
        if item.kind == CONNECT and item.address in online and mdns_serial(item) not in connected:
            connected.add(item.address)
    return sorted(connected)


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
    services = [item for item in discovered if item.kind == CONNECT
                and (item.name == guid or item.name.startswith(guid + "-"))]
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
        result = subprocess.run(
            self.command(*args, serial=serial), capture_output=True,
            encoding="utf-8", errors="replace", timeout=timeout, env=self.env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            **input_options,
        )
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

    def connected_wireless(self):
        devices = self.run("devices")
        connected = wireless_transports(devices, [])
        if len(connected) == len(online_from(devices)):
            return connected
        try:
            return wireless_transports(devices, self.services())
        except (RuntimeError, subprocess.TimeoutExpired):
            return connected

    def close(self):
        if self.started:
            try:
                self.run("kill-server", timeout=4)
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                pass
            self.started = False
