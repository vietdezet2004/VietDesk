import http.client
import json
import unittest
from unittest.mock import Mock

from vietdesk.agent_quota import antigravity_rows, claude_rows, codex_rows
from vietdesk.host_companion import HostCompanion


class HostCompanionTests(unittest.TestCase):
    def setUp(self):
        self.adb = Mock()
        self.adb.run.return_value = "49200"
        self.metrics = Mock()
        self.metrics.sample.return_value = {"at": 1700000000, "ram_total": 8192}
        self.panel = HostCompanion(self.adb, "USB-fixture", self.metrics)
        self.addCleanup(self.panel.close)
        self.adb.run.return_value = f"fixture tcp:49200 {self.panel.local}"

    def request(self, method, path, token="", host="127.0.0.1:49200"):
        connection = http.client.HTTPConnection("127.0.0.1", self.panel.http.server_port, timeout=2)
        try:
            connection.request(method, path, headers={"Authorization": f"Bearer {token}", "Host": host})
            response = connection.getresponse()
            return response.status, json.load(response)
        finally:
            connection.close()

    def test_pair_once_and_revoke_over_http(self):
        invite = self.panel.invitation().rsplit("/", 1)[1]
        self.assertFalse(self.panel.paired())
        self.assertEqual(self.request("GET", "/snapshot")[0], 401)
        self.assertEqual(self.request("POST", "/pair", invite, host="example.com")[0], 403)
        self.metrics.sample.assert_not_called()
        code, reply = self.request("POST", "/pair", invite)
        self.assertEqual(code, 200)
        self.assertTrue(self.panel.paired())
        self.assertEqual(self.request("POST", "/pair", invite)[0], 401)
        token = reply["token"]
        self.assertEqual(self.request("GET", "/snapshot", token)[1]["metrics"]["ram_total"], 8192)
        self.assertEqual(self.request("POST", "/disconnect", token)[0], 200)
        self.assertEqual(self.request("GET", "/snapshot", token)[0], 401)
        self.assertTrue(self.panel.expired())
        self.assertFalse(self.panel.paired())

    def test_video_requires_authorization_and_desktop_activation(self):
        self.assertEqual(self.request("GET", "/display.ts")[0], 401)
        invite = self.panel.invitation().rsplit("/", 1)[1]
        _, result = self.request("POST", "/pair", invite)
        self.assertEqual(self.request("GET", "/display.ts", result["token"])[0], 409)

    def test_rebind_reuses_only_the_owned_port(self):
        self.adb.run.reset_mock()
        self.panel.rebind("USB-fixture")
        self.adb.run.assert_called_once_with("reverse", "--list", serial="USB-fixture", timeout=3)
        self.adb.run.return_value = ""
        self.panel.rebind("same-phone-over-wifi")
        self.adb.run.assert_called_with("reverse", "--no-rebind", "tcp:49200", self.panel.local,
                                        serial="same-phone-over-wifi", timeout=3)


class QuotaTests(unittest.TestCase):
    def test_keeps_only_documented_quota_fields(self):
        self.assertEqual(claude_rows({"email": "fixture@example.com", "rate_limits": {
            "five_hour": {"used_percentage": 32, "resets_at": 1700000000},
            "seven_day": {"used_percentage": -1},
        }}), [{"name": "5 giờ", "remaining": 68, "unit": "%", "reset_at": 1700000000}])
        self.assertEqual(codex_rows({"rateLimits": {"primary": {
            "usedPercent": 25, "windowDurationMins": 300, "resetsAt": 1700000000,
        }}})[0]["remaining"], 75)
        rows = antigravity_rows({"quota": {"gemini-weekly": {"remaining_fraction": 0.5,
                                                           "reset_time": "2023-11-14T22:13:20Z"}}})
        self.assertEqual(rows, [{"name": "gemini-weekly", "remaining": 50, "unit": "%", "reset_at": 1700000000}])
