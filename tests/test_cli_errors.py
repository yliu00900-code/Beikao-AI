"""CLI 错误提示与 OCR 空结果处理测试。"""
import contextlib
import io
import sqlite3
import subprocess
import sys
import unittest
from unittest import mock

import main


class CliErrorHandlingTests(unittest.TestCase):
    def invoke(self, arguments):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.object(sys, "argv", ["main.py", *arguments]):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                exit_code = main.main()
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_runtime_error_is_reported_without_traceback(self):
        with mock.patch("main.run_diagnostics", side_effect=RuntimeError("ADB 未连接")):
            exit_code, _, stderr = self.invoke(["doctor"])

        self.assertEqual(exit_code, 1)
        self.assertIn("[错误] ADB 未连接", stderr)
        self.assertNotIn("Traceback", stderr)

    def test_subprocess_timeout_is_reported_without_traceback(self):
        timeout = subprocess.TimeoutExpired(cmd="adb", timeout=15)
        with mock.patch("main.swipe_next", side_effect=timeout):
            exit_code, _, stderr = self.invoke(["swipe-next", "--confirm"])

        self.assertEqual(exit_code, 1)
        self.assertIn("[错误]", stderr)
        self.assertNotIn("Traceback", stderr)

    def test_database_error_is_reported_without_traceback(self):
        with mock.patch(
            "main.add_wrong",
            side_effect=sqlite3.OperationalError("database is locked"),
        ):
            exit_code, _, stderr = self.invoke(["add-wrong", "--question", "测试题"])

        self.assertEqual(exit_code, 1)
        self.assertIn("database is locked", stderr)
        self.assertNotIn("Traceback", stderr)

    def test_successful_read_only_command_returns_zero(self):
        with mock.patch("main.run_diagnostics", return_value="诊断完成"):
            exit_code, stdout, stderr = self.invoke(["doctor"])

        self.assertEqual(exit_code, 0)
        self.assertIn("诊断完成", stdout)
        self.assertEqual(stderr, "")

    def test_empty_ocr_result_is_not_saved(self):
        with mock.patch("main.recognize", return_value=""):
            with mock.patch("main.save_ocr_text") as save:
                exit_code, stdout, stderr = self.invoke(["ocr", "--save"])

        self.assertEqual(exit_code, 0)
        self.assertIn("没有识别到文字", stdout)
        self.assertIn("未保存空识别结果", stdout)
        self.assertEqual(stderr, "")
        save.assert_not_called()

    def test_dry_run_never_sends_touch_command_even_with_confirm(self):
        with mock.patch("main.preview_swipe", return_value="只读预览") as preview, \
             mock.patch("main.swipe_next") as swipe:
            exit_code, stdout, stderr = self.invoke(
                ["swipe-next", "--dry-run", "--confirm"]
            )

        self.assertEqual(exit_code, 0)
        self.assertIn("只读预览", stdout)
        self.assertEqual(stderr, "")
        preview.assert_called_once_with(None)
        swipe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
