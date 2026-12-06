import http.client
import json
import time
import unittest
from urllib.parse import quote
from unittest.mock import Mock

from vietdesk.actions import PNG_SIGNATURE
from vietdesk.web_companion import WebCompanion, valid_command


class WebCompanionTests(unittest.TestCase):
    def setUp(self):
        self.adb = Mock()
        self.adb.run.return_value = "34567"
        self.notify = Mock()
        self.remote = WebCompanion(self.adb, "redmi", self.notify)
        self.addCleanup(self.remote.close)

    def request(self, path, body=None, *, cookie=None, origin=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.remote.http.server_port, timeout=2)
        headers = {"Host": self.remote.host if host is None else host}
        if cookie:
            headers["Cookie"] = cookie
        if body is not None:
            headers["Origin"] = self.remote.origin if origin is None else origin
            headers["Content-Type"] = "application/json"
            body = json.dumps(body)
        try:
            conn.request("GET" if body is None else "POST", path, body=body, headers=headers)
            response = conn.getresponse()
            response.read()
            return response.status, response.getheader("Set-Cookie")
        finally:
            conn.close()

    def test_token_is_single_use_and_commands_require_cookie_and_correct_origin(self):
        self.assertEqual(self.remote.http.server_address[0], "127.0.0.1")
        self.assertEqual(self.adb.run.call_args.args[:3], ("reverse", "--no-rebind", "tcp:0"))
        self.assertEqual(self.request("/", host="untrusted")[0], 403)
        token = self.remote.invitation().split("#")[1]
        self.assertEqual(self.request("/redeem", {"token": token}, origin="http://wrong")[0], 403)
        status, header = self.request("/redeem", {"token": token})
        self.assertEqual(status, 204)
        cookie = header.split(";", 1)[0]
        self.assertIn("HttpOnly", header)
        self.assertIsNone(self.remote.invitation())
        self.assertEqual(self.request("/redeem", {"token": token})[0], 403)
        self.assertEqual(self.request("/command", {"action": "click"})[0], 403)
        self.assertEqual(self.request("/command", {"action": "shell"}, cookie=cookie)[0], 400)
        self.assertEqual(self.request("/command", {"action": "slide_next"}, cookie=cookie)[0], 204)
        self.notify.assert_called_once_with(self.remote, ("slide_next", None))
        self.remote.deactivate()
        self.assertEqual(self.request("/session", cookie=cookie)[0], 403)

    def test_rejects_invalid_pointer_coordinates_and_unexpected_text(self):
        self.assertIsNone(valid_command({"action": "move", "value": [500, 1]}))
        self.assertIsNone(valid_command({"action": "laser", "value": [float("nan"), 0]}))
        self.assertIsNone(valid_command({"action": "scroll", "value": [0, 999]}))
        self.assertIsNone(valid_command({"action": "text", "value": "a\0b"}))
        self.assertEqual(valid_command({"action": "text", "value": "Xin chào"}), ("text", "Xin chào"))
        self.assertEqual(valid_command({"action": "scroll", "value": [0, -45]}), ("scroll", (0, -45)))
        self.assertEqual(valid_command({"action": "right_click"}), ("right_click", None))
        self.assertEqual(valid_command({"action": "vscode_term"}), ("vscode_term", None))

    def test_camera_image_upload_requires_auth_and_validates_image_signature(self):
        token = self.remote.invitation().split("#")[1]
        _, header = self.request("/redeem", {"token": token})
        cookie = header.split(";", 1)[0]

        def raw_upload(payload, *, auth_cookie=cookie, origin=None, filename="Ảnh bảng trắng.png"):
            conn = http.client.HTTPConnection("127.0.0.1", self.remote.http.server_port, timeout=2)
            headers = {
                "Host": self.remote.host,
                "Origin": self.remote.origin if origin is None else origin,
                "Content-Type": "application/octet-stream",
                "X-File-Name": quote(filename),
            }
            if auth_cookie:
                headers["Cookie"] = auth_cookie
            try:
                conn.request("POST", "/upload", body=payload, headers=headers)
                res = conn.getresponse()
                res.read()
                return res.status
            finally:
                conn.close()

        valid_png = PNG_SIGNATURE + b"\x00" * 16
        self.assertEqual(raw_upload(valid_png, auth_cookie=None), 403)
        self.assertEqual(raw_upload(valid_png, origin="http://evil.local"), 403)
        self.assertEqual(raw_upload(b"<!doctype html><script>alert(1)</script>"), 415)
        time.sleep(0.03)
        self.assertEqual(raw_upload(valid_png), 204)
        self.assertEqual(self.notify.call_args.args[0], self.remote)
        kind, (saved_name, raw_bytes) = self.notify.call_args.args[1]
        self.assertEqual(kind, "image_upload")
        self.assertTrue(saved_name.startswith("Ảnh bảng trắng-") and saved_name.endswith(".png"))
        self.assertEqual(raw_bytes, valid_png)
