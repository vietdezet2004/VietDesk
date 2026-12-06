"""Unit tests for Stage 10: 1-click USB-to-WiFi ADB bridge and Battery/Storage telemetry."""

import unittest
from unittest.mock import Mock, patch

from vietdesk.adb import Adb, extract_wifi_ip, usb_devices, usb_profile_guid
from vietdesk.settings import valid_guid
from vietdesk.telemetry import (
    DeviceTelemetry,
    LowBatteryTracker,
    fetch_telemetry,
    parse_battery,
    parse_storage_free_gb,
)


class UsbToWifiBridgeTests(unittest.TestCase):
    def test_usb_device_filtering_excludes_wireless_and_emulators(self):
        devices_txt = "\n".join([
            "List of devices attached",
            "R58N123ABC\tdevice",
            "192.168.1.33:5555\tdevice",
            "adb-redmi-k70._adb-tls-connect._tcp\tdevice",
            "emulator-5554\tdevice",
            "UNAUTH999\tunauthorized",
        ])
        self.assertEqual(usb_devices(devices_txt), ["R58N123ABC"])
        guid = usb_profile_guid("R58N123ABC")
        self.assertTrue(valid_guid(guid))

    def test_extracts_wlan_private_ipv4_and_ignores_cellular_or_public(self):
        sample = (
            "12: rmnet_data0    inet 8.8.4.4/24 scope global rmnet_data0\n"
            "24: wlan0    inet 192.168.1.88/24 brd 192.168.1.255 scope global wlan0\n"
        )
        self.assertEqual(extract_wifi_ip(sample), "192.168.1.88")
        route_sample = "1.1.1.1 via 10.0.0.1 dev wlan0 src 10.0.0.42 uid 0\n"
        self.assertEqual(extract_wifi_ip(route_sample), "10.0.0.42")
        self.assertIsNone(extract_wifi_ip("12: rmnet0 inet 203.0.113.5/24\n"))

    def test_bridge_usb_to_wifi_retries_while_adbd_restarts(self):
        adb = Adb.__new__(Adb)
        responses = [
            "24: wlan0    inet 192.168.1.50/24 scope global wlan0",  # shell ip probe
            "restarting in TCP mode port: 5555",  # tcpip 5555
            RuntimeError("cannot connect"),  # 1st connect attempt while adbd restarts
            "List of devices attached\nR58N123ABC\tdevice",  # 1st devices check
            "connected to 192.168.1.50:5555",  # 2nd connect attempt
            "List of devices attached\nR58N123ABC\tdevice\n192.168.1.50:5555\tdevice",  # 2nd devices check
        ]

        def fake_run(*_args, **_kwargs):
            item = responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        with patch.object(adb, "run", side_effect=fake_run):
            endpoint = adb.bridge_usb_to_wifi("R58N123ABC", port=5555, retries=3, retry_delay=0)
        self.assertEqual(endpoint, "192.168.1.50:5555")


class TelemetryParsingTests(unittest.TestCase):
    def test_parses_battery_storage_and_deduplicates_low_battery_alert(self):
        sample = (
            "Current Battery Service state:\n"
            "  AC powered: false\n"
            "  USB powered: false\n"
            "  Wireless powered: false\n"
            "  status: 3\n"
            "  level: 14\n"
            "  scale: 100\n"
            "---VIETDESK-DF---\n"
            "Filesystem       1K-blocks     Used Available Use% Mounted on\n"
            "/dev/block/dm-39 235929600 92274688 117964800  44% /data\n"
        )
        adb = Mock()
        adb.run.return_value = sample
        info = fetch_telemetry(adb, "redmi")
        self.assertEqual(info.battery_percent, 14)
        self.assertFalse(info.charging)
        self.assertEqual(info.free_gb, 112.5)
        self.assertEqual(info.badge_text(), "🔋 14% · Trống 112.5 GB")

        tracker = LowBatteryTracker(low_threshold=15, reset_threshold=20)
        self.assertTrue(tracker.should_warn(info))
        self.assertFalse(tracker.should_warn(DeviceTelemetry(12, False, 112.5)))
        self.assertFalse(tracker.should_warn(DeviceTelemetry(12, True, 112.5)))  # Plugged in resets
        self.assertTrue(tracker.should_warn(DeviceTelemetry(11, False, 112.5)))  # Unplugged again warns

    def test_handles_missing_or_malformed_telemetry_gracefully(self):
        self.assertEqual(parse_battery(""), (None, False))
        self.assertIsNone(parse_storage_free_gb("Filesystem\n"))
        self.assertEqual(DeviceTelemetry().badge_text(), "")
