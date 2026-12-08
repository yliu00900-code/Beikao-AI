import unittest
from unittest import mock

from automation.gesture import (
    _read_screen_size, _validate_swipe_coordinates, preview_swipe, swipe_next,
)


class SwipeSafetyTests(unittest.TestCase):
    def setUp(self):
        self.calibration = mock.patch(
            "automation.gesture.SWIPE_COORDINATES_CALIBRATED", True, create=True
        )
        self.calibration.start()

    def tearDown(self):
        self.calibration.stop()

    def test_confirmation_is_required_before_device_lookup(self):
        with mock.patch("automation.gesture.connected_devices") as devices, \
             mock.patch("automation.gesture.subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "明确确认"):
                swipe_next()
        devices.assert_not_called()
        run.assert_not_called()

    def test_uncalibrated_coordinates_block_swipe_even_with_confirmation(self):
        with mock.patch(
            "automation.gesture.SWIPE_COORDINATES_CALIBRATED", False, create=True
        ), mock.patch("automation.gesture.connected_devices") as devices, \
             mock.patch("automation.gesture.subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "尚未校准"):
                swipe_next("device-A", confirmed=True)
        devices.assert_not_called()
        run.assert_not_called()

    def test_no_connected_device_fails_without_touch(self):
        with mock.patch("automation.gesture.connected_devices", return_value=[]), \
             mock.patch("automation.gesture.subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "没有已连接"):
                swipe_next(confirmed=True)
        run.assert_not_called()

    def test_multiple_devices_require_explicit_serial(self):
        with mock.patch(
            "automation.gesture.connected_devices",
            return_value=["192.0.2.1:40001", "192.0.2.2:40002"],
        ), mock.patch("automation.gesture.subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "--device"):
                swipe_next(confirmed=True)
        run.assert_not_called()

    def test_unknown_serial_is_rejected(self):
        with mock.patch("automation.gesture.connected_devices", return_value=["device-A"]), \
             mock.patch("automation.gesture.subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "未连接"):
                swipe_next("device-B", confirmed=True)
        run.assert_not_called()

    def test_explicit_serial_is_the_only_target(self):
        results = [
            mock.Mock(returncode=0, stdout="Physical size: 1080x2400\n"),
            mock.Mock(returncode=0),
        ]
        with mock.patch(
            "automation.gesture.connected_devices",
            return_value=["device-A", "device-B"],
        ), mock.patch("automation.gesture.subprocess.run", side_effect=results) as run:
            selected = swipe_next("device-B", confirmed=True)

        self.assertEqual(selected, "device-B")
        command = run.call_args.args[0]
        self.assertEqual(command[:3], ["adb", "-s", "device-B"])
        self.assertEqual(command[3:6], ["shell", "input", "swipe"])
        self.assertEqual(run.call_count, 2)

    def test_single_device_can_be_selected_unambiguously(self):
        results = [
            mock.Mock(returncode=0, stdout="Physical size: 1080x2400\n"),
            mock.Mock(returncode=0),
        ]
        with mock.patch("automation.gesture.connected_devices", return_value=["device-A"]), \
             mock.patch("automation.gesture.subprocess.run", side_effect=results) as run:
            selected = swipe_next(confirmed=True)
        self.assertEqual(selected, "device-A")
        self.assertEqual(run.call_args.args[0][:3], ["adb", "-s", "device-A"])
        self.assertEqual(run.call_count, 2)

    def test_preview_shows_target_coordinates_and_calibration_status(self):
        with mock.patch("automation.gesture.connected_devices", return_value=["device-A"]), \
             mock.patch(
                 "automation.gesture.SWIPE_COORDINATES_CALIBRATED", False, create=True
             ), mock.patch("automation.gesture.subprocess.run") as run:
            preview = preview_swipe()

        self.assertIn("只读，不会触摸屏幕", preview)
        self.assertIn("device-A", preview)
        self.assertIn("(900, 900)", preview)
        self.assertIn("(180, 900)", preview)
        self.assertIn("未校准", preview)
        run.assert_not_called()

    def test_preview_requires_device_when_multiple_are_connected(self):
        with mock.patch(
            "automation.gesture.connected_devices",
            return_value=["device-A", "device-B"],
        ), mock.patch("automation.gesture.subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "--device"):
                preview_swipe()
        run.assert_not_called()

    def test_preview_uses_explicit_device(self):
        with mock.patch(
            "automation.gesture.connected_devices",
            return_value=["device-A", "device-B"],
        ), mock.patch("automation.gesture.subprocess.run") as run:
            preview = preview_swipe("device-B")
        self.assertIn("device-B", preview)
        run.assert_not_called()

    def test_screen_size_prefers_override_size(self):
        result = mock.Mock(
            returncode=0,
            stdout="Physical size: 1080x2400\nOverride size: 720x1600\n",
        )
        with mock.patch("automation.gesture.subprocess.run", return_value=result):
            self.assertEqual(_read_screen_size("device-A"), (720, 1600))

    def test_out_of_bounds_coordinate_is_rejected(self):
        with mock.patch("automation.gesture.SWIPE_END_X", 1080):
            with self.assertRaisesRegex(RuntimeError, "超出屏幕范围"):
                _validate_swipe_coordinates(1080, 2400)

    def test_valid_coordinate_is_accepted(self):
        _validate_swipe_coordinates(1080, 2400)

    def test_unparseable_screen_size_fails_closed(self):
        result = mock.Mock(returncode=0, stdout="unknown output")
        with mock.patch("automation.gesture.subprocess.run", return_value=result):
            with self.assertRaisesRegex(RuntimeError, "无法解析屏幕分辨率"):
                _read_screen_size("device-A")


    def test_zero_screen_dimension_is_rejected(self):
        result = mock.Mock(returncode=0, stdout="Physical size: 0x2400\\n")
        with mock.patch("automation.gesture.subprocess.run", return_value=result):
            with self.assertRaisesRegex(RuntimeError, "无效屏幕分辨率"):
                _read_screen_size("device-A")

    def test_screen_size_timeout_fails_closed(self):
        with mock.patch(
            "automation.gesture.subprocess.run",
            side_effect=__import__("subprocess").TimeoutExpired("adb", 10),
        ):
            with self.assertRaisesRegex(RuntimeError, "无法读取设备屏幕分辨率"):
                _read_screen_size("device-A")


if __name__ == "__main__":
    unittest.main()
