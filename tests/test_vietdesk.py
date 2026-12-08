import io
import queue
import socket
import struct
import threading
import unittest
from unittest.mock import Mock, patch

from vietdesk.adb import Adb, endpoint, qr_invitation, select_transport, services_from, wireless_transports
from vietdesk import protocol as wire
from vietdesk.session import Session


class PairingTests(unittest.TestCase):
    def test_qr_has_single_use_name_and_secret(self):
        name, password, code = qr_invitation()
        self.assertEqual(code, f"WIFI:T:ADB;S:{name};P:{password};;")
        self.assertNotEqual(qr_invitation()[:2], (name, password))

    def test_selects_only_the_device_belonging_to_the_pairing(self):
        discovered = services_from(
            "adb-telephone-Q _adb-tls-connect._tcp. 192.168.1.7:40001\n"
            "adb-other-X _adb-tls-connect._tcp. 192.168.1.8:40001\n"
            "studio-code _adb-tls-pairing._tcp. 192.168.1.7:40102")
        ready = ("adb-other-X._adb-tls-connect._tcp device\n"
                 "adb-telephone-Q._adb-tls-connect._tcp device\n"
                 "192.168.1.10:40001 offline")
        self.assertEqual(select_transport(ready, "adb-telephone", discovered),
                         "adb-telephone-Q._adb-tls-connect._tcp")
        self.assertIsNone(select_transport(ready, None, discovered))
        self.assertIsNone(select_transport(ready, "adb-telephone-more", discovered))
        self.assertEqual(select_transport(ready + "\n192.168.1.7:40001 device", "adb-telephone", discovered),
                         "adb-telephone-Q._adb-tls-connect._tcp")

    def test_refuses_non_private_or_invalid_endpoints(self):
        self.assertEqual(endpoint(" 192.168.1.6:38763 "), "192.168.1.6:38763")
        for bad in ("example.com:1234", "127.0.0.1:1234", "8.8.8.8:53", "192.168.1.7:0"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                endpoint(bad)

    def test_discovery_returns_only_a_unique_address_for_the_saved_device(self):
        adb = Adb.__new__(Adb)
        adb.services = Mock(return_value=services_from(
            "adb-phone-suffix _adb-tls-connect._tcp. 192.168.1.7:41100\n"
            "adb-other-suffix _adb-tls-connect._tcp. 192.168.1.8:41100"))
        self.assertEqual(adb.discovered_endpoint("adb-phone"), "192.168.1.7:41100")
        adb.services.return_value.extend(services_from(
            "adb-phone-duplicate _adb-tls-connect._tcp. 192.168.1.9:42200"))
        self.assertEqual(adb.discovered_endpoint("adb-phone"), "")

    def test_lists_connected_wireless_devices_without_duplicating_mdns_alias(self):
        discovered = services_from("adb-redmi-X _adb-tls-connect._tcp 192.168.1.9:40001")
        ready = ("usb-device device\n192.168.1.9:40001 device\n"
                 "adb-redmi-X._adb-tls-connect._tcp device\n"
                 "adb-phone-Y._adb-tls-connect._tcp unauthorized")
        self.assertEqual(wireless_transports(ready, discovered), ["adb-redmi-X._adb-tls-connect._tcp"])
        self.assertEqual(select_transport("adb-redmi-X._adb-tls-connect._tcp device", None, discovered,
                                          "192.168.1.9:40001"), "adb-redmi-X._adb-tls-connect._tcp")

    def test_authenticated_wireless_ip_survives_missing_mdns(self):
        ready = "192.168.1.9:40001 device\n192.168.1.8:40001 offline\nusb-fixture device"
        self.assertEqual(wireless_transports(ready, []), ["192.168.1.9:40001"])

    def test_reconnect_uses_only_discovered_connect_endpoints_and_verifies_transport(self):
        adb = Adb.__new__(Adb)
        adb.connected_wireless = Mock(return_value=[])
        adb.services = Mock(return_value=services_from(
            "adb-test _adb-tls-connect._tcp 192.168.1.9:40001\n"
            "adb-other _adb-tls-connect._tcp 192.168.1.8:40001\n"
            "pairing-test _adb-tls-pairing._tcp 192.168.1.9:40002"))
        adb.connect = Mock(side_effect=lambda address: address)
        adb.run = Mock(side_effect=["", RuntimeError("offline")])

        self.assertEqual(adb.reconnect_wireless(), ["192.168.1.9:40001"])
        self.assertEqual([call.args[0] for call in adb.connect.call_args_list],
                         ["192.168.1.9:40001", "192.168.1.8:40001"])


class ProtocolTests(unittest.TestCase):
    def test_vietnamese_clipboard_preserves_unicode(self):
        text = "Tiếng Việt 🔒\nxuống dòng"
        payload = text.encode("utf-8")
        self.assertEqual(wire.clipboard_set(text, 5),
                         struct.pack(">BQBI", 9, 5, 0, len(payload)) + payload)
        self.assertEqual(wire.device_message(io.BytesIO(struct.pack(">BI", 0, len(payload)) + payload)),
                         (0, text))

    def test_reports_and_movement_coalescing_preserve_event_order(self):
        session = Session(None, "", None, None)
        session.post("move", 2, 5)
        session.post("move", 3, -1)
        session.post("button", 1, True)
        session.post("move", 7, 3)
        frames = [session._encode(event) for event in session.events]
        self.assertEqual(frames, [wire.mouse(0, 5, 4), wire.mouse(1), wire.mouse(1, 7, 3)])
        self.assertEqual(session._encode(("release",)), wire.keyboard(set()) + wire.mouse(0))
        self.assertEqual(wire.keyboard({224, 4}), bytes((13, 0, 1, 0, 8, 1, 0, 4, 0, 0, 0, 0, 0)))

    def test_control_socket_transfers_only_explicit_clipboard_requests(self):
        events = queue.Queue()
        desktop, phone = socket.socketpair()
        phone.settimeout(2)
        session = Session(None, "", None, lambda event, value: events.put((event, value)))
        session.socket = desktop
        session.stream = desktop.makefile("rb")
        sender = threading.Thread(target=session._send)
        receiver = threading.Thread(target=session._listen)
        sender.start()
        receiver.start()
        try:
            phone.sendall(bytes((0, 0, 0, 0, 1)) + b"x")  # unsolicited clipboard is ignored
            # ACK for an explicit write acts as an ordering barrier.
            session.clipboard_set("bản thử")
            self.assertEqual(wire.read_exact(phone.makefile("rb"), len(wire.clipboard_set("bản thử", 1))),
                             wire.clipboard_set("bản thử", 1))
            phone.sendall(struct.pack(">BQ", 1, 1))
            self.assertEqual(events.get(timeout=2)[0], "status")
            session.clipboard_get()
            self.assertEqual(phone.recv(2), b"\x08\0")
            session.set_clipboard_paused(True)
            session.set_clipboard_paused(False)
            phone.sendall(struct.pack(">BI", 0, 4) + b"late" + struct.pack(">BQ", 1, 1))
            self.assertEqual(events.get(timeout=2)[0], "status")
            session.clipboard_get()
            self.assertEqual(phone.recv(2), b"\x08\0")
            text = "cháo".encode("utf-8")
            phone.sendall(struct.pack(">BI", 0, len(text)) + text)
            self.assertEqual(events.get(timeout=2), ("clipboard", "cháo"))
        finally:
            session.close()
            phone.close()
            sender.join(2)
            receiver.join(2)
        self.assertFalse(sender.is_alive())
        self.assertFalse(receiver.is_alive())

    def test_failed_start_cleans_up_only_its_remote_server_file(self):
        adb = Mock()
        adb.run.side_effect = ["", RuntimeError("Forward failed"), ""]
        session = Session(adb, "chosen-serial", "test-server", Mock())
        with patch("vietdesk.session.secrets.randbits", return_value=0x1234abcd) as random:
            with self.assertRaisesRegex(RuntimeError, "Forward failed"):
                session.start()
        random.assert_called_once_with(31)
        adb.run.assert_called_with("shell", "rm", "-f", "/data/local/tmp/vietdesk-1234abcd.jar",
                                   serial="chosen-serial", timeout=3)
