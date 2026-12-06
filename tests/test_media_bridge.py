"""Unit tests for Stage 9: scrcpy 5.0.1 Audio Bridge, Screen Recorder, and Camera/Mic Bridge."""

import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from vietdesk.media_bridge import (
    MediaBridge,
    audio_only_command,
    camera_command,
    ensure_camera_supported,
    record_command,
    stop_scrcpy_gracefully,
)
from vietdesk.preview import command as preview_command


class MediaCommandBuilderTests(unittest.TestCase):
    def test_preview_audio_and_audio_only_flags(self):
        silent = preview_command("scrcpy.exe", "redmi")
        self.assertIn("--no-audio", silent)

        with_audio = preview_command("scrcpy.exe", "redmi", audio=True, audio_dup=True)
        self.assertNotIn("--no-audio", with_audio)
        self.assertIn("--audio-codec=opus", with_audio)
        self.assertIn("--audio-source=playback", with_audio)
        self.assertIn("--audio-dup", with_audio)

        bg_audio = audio_only_command("scrcpy.exe", "redmi")
        self.assertIn("--no-video", bg_audio)
        self.assertIn("--no-window", bg_audio)
        self.assertIn("--no-control", bg_audio)
        self.assertIn("--audio-source=output", bg_audio)

    def test_record_command_validates_extension_and_audio_mode(self):
        rec = record_command("scrcpy.exe", "redmi", "/tmp/demo.mkv", with_audio=True)
        self.assertIn("--record=/tmp/demo.mkv", rec)
        self.assertIn("--record-format=mkv", rec)
        self.assertIn("--audio-dup", rec)
        with self.assertRaises(ValueError):
            record_command("scrcpy.exe", "redmi", "/tmp/demo.avi")

    def test_camera_command_validates_inputs_and_supports_torch_mic_and_v4l2(self):
        cam = camera_command(
            "scrcpy",
            "redmi",
            facing="back",
            size="1920x1080",
            fps=30,
            torch=True,
            with_mic=True,
            borderless=True,
            v4l2_sink="/dev/video2",
        )
        self.assertIn("--video-source=camera", cam)
        self.assertIn("--camera-facing=back", cam)
        self.assertIn("--camera-torch", cam)
        self.assertIn("--audio-source=mic-camcorder", cam)
        self.assertIn("--window-borderless", cam)
        self.assertIn("--v4l2-sink=/dev/video2", cam)

        with self.assertRaises(ValueError):
            camera_command("scrcpy", "redmi", facing="side")
        with self.assertRaises(ValueError):
            camera_command("scrcpy", "redmi", size="1920x1080;id")
        with self.assertRaises(ValueError):
            camera_command("scrcpy", "redmi", v4l2_sink="/dev/sda1")

    def test_camera_sdk_guard_requires_android_12_plus(self):
        adb = Mock()
        adb.run.return_value = "30\n"
        with self.assertRaises(RuntimeError):
            ensure_camera_supported(adb, "old-phone")
        adb.run.return_value = "34\n"
        self.assertEqual(ensure_camera_supported(adb, "redmi"), 34)


class MediaBridgeLifecycleTests(unittest.TestCase):
    def test_graceful_stop_signals_before_terminating(self):
        proc = Mock()
        proc.poll.return_value = None
        stop_scrcpy_gracefully(proc, timeout=1.0)
        proc.send_signal.assert_called_once()
        proc.wait.assert_called_once_with(timeout=1.0)
        proc.terminate.assert_not_called()

        # Fallback to terminate if send_signal raises OSError
        proc2 = Mock()
        proc2.poll.return_value = None
        proc2.send_signal.side_effect = OSError("unsupported")
        stop_scrcpy_gracefully(proc2, timeout=1.0)
        proc2.terminate.assert_called_once()

    def test_recording_lifecycle_creates_mkv_and_closes_cleanly(self):
        adb = Mock()
        adb.env = {}
        adb.port = 5037
        runtime = ("adb.exe", "scrcpy-server", "scrcpy.exe")
        fake_proc = Mock()
        fake_proc.poll.return_value = None
        bridge = MediaBridge()
        with tempfile.TemporaryDirectory() as tmp, patch("vietdesk.media_bridge._spawn", return_value=fake_proc):
            out_path = bridge.start_recording(adb, runtime, "redmi", dest_dir=tmp)
            self.assertTrue(str(out_path).endswith(".mkv"))
            self.assertTrue(bridge.is_recording())
            finished = bridge.stop_recording()
            self.assertEqual(finished, out_path)
            self.assertFalse(bridge.is_recording())
            fake_proc.send_signal.assert_called_once()
