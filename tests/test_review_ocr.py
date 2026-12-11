"""人工核对 OCR 文本并保存到错题本的测试。"""
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import main


class ReviewOcrTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.original_data_dir = main.DATA_DIR
        main.DATA_DIR = self.root / "data"
        self.ocr_dir = main.DATA_DIR / "ocr"
        self.ocr_dir.mkdir(parents=True)
        self.source = self.ocr_dir / "ocr_test.txt"
        self.source.write_text("题目：以下说法正确的是？\nA. 甲\nB. 乙", encoding="utf-8")

    def tearDown(self):
        main.DATA_DIR = self.original_data_dir
        self.temp_dir.cleanup()

    def run_review(self, answers, path=None):
        output = io.StringIO()
        values = iter(answers)
        result = main.review_ocr_file(
            path,
            input_fn=lambda _prompt: next(values),
            output_fn=lambda message: output.write(str(message) + "\n"),
        )
        return result, output.getvalue()

    def test_saves_after_explicit_yes_and_allows_editing_question(self):
        with mock.patch("main.add_wrong", return_value=23) as add_wrong:
            result, output = self.run_review(
                ["整理后的题干", "B", "复习第二章", "yes"], self.source
            )
        self.assertEqual(result, 23)
        add_wrong.assert_called_once_with("整理后的题干", "B", "复习第二章")
        self.assertIn("OCR 原文", output)
        self.assertIn("已保存到本地错题本", output)

    def test_blank_question_uses_ocr_text_only_after_confirmation(self):
        expected = self.source.read_text(encoding="utf-8").strip()
        with mock.patch("main.add_wrong", return_value=7) as add_wrong:
            result, _ = self.run_review(["", "", "", "yes"], self.source)
        self.assertEqual(result, 7)
        add_wrong.assert_called_once_with(expected, "", "")

    def test_q_cancels_before_answer_prompts(self):
        with mock.patch("main.add_wrong") as add_wrong:
            result, output = self.run_review(["q"], self.source)
        self.assertIsNone(result)
        self.assertIn("已取消", output)
        add_wrong.assert_not_called()

    def test_missing_final_confirmation_does_not_write(self):
        with mock.patch("main.add_wrong") as add_wrong:
            result, output = self.run_review(["", "A", "笔记", "no"], self.source)
        self.assertIsNone(result)
        self.assertIn("错题本没有变化", output)
        add_wrong.assert_not_called()

    def test_empty_ocr_file_is_rejected(self):
        empty = self.ocr_dir / "empty.txt"
        empty.write_text("   \n", encoding="utf-8")
        with mock.patch("main.add_wrong") as add_wrong:
            with self.assertRaisesRegex(ValueError, "没有文字内容"):
                main.review_ocr_file(empty, input_fn=lambda _prompt: "yes")
        add_wrong.assert_not_called()

    def test_latest_saved_ocr_file_is_selected_by_default(self):
        older = self.ocr_dir / "ocr_older.txt"
        newer = self.ocr_dir / "ocr_newer.txt"
        older.write_text("旧题目", encoding="utf-8")
        newer.write_text("最新题目", encoding="utf-8")
        os.utime(self.source, (50, 50))
        os.utime(older, (100, 100))
        os.utime(newer, (200, 200))
        with mock.patch("main.add_wrong", return_value=3) as add_wrong:
            result, output = self.run_review(["", "", "", "yes"])
        self.assertEqual(result, 3)
        self.assertIn(str(newer), output)
        add_wrong.assert_called_once_with("最新题目", "", "")

    def test_cli_accepts_explicit_file(self):
        with mock.patch.object(main, "review_ocr_file") as review:
            with mock.patch("sys.argv", ["main.py", "review-ocr", "--file", str(self.source)]):
                self.assertEqual(main.main(), 0)
        review.assert_called_once_with(str(self.source))


if __name__ == "__main__":
    unittest.main()
