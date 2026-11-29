"""OCR 识别文本本地保存测试。"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from recognition.ocr import save_ocr_text
import recognition.ocr as ocr


class SaveOcrTextTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.original_data_dir = ocr.DATA_DIR
        ocr.DATA_DIR = self.root / "data"

    def tearDown(self):
        ocr.DATA_DIR = self.original_data_dir
        self.temp_dir.cleanup()

    def test_saves_chinese_text_to_explicit_path(self):
        target = self.root / "downloads" / "识别结果.txt"
        saved = save_ocr_text("题目：下列说法正确的是？\nA. 示例", target)
        self.assertEqual(saved, target)
        self.assertEqual(target.read_text(encoding="utf-8"), "题目：下列说法正确的是？\nA. 示例\n")

    def test_default_save_uses_local_data_ocr_directory(self):
        saved = save_ocr_text("本地 OCR 结果")
        self.assertEqual(saved.parent, self.root / "data" / "ocr")
        self.assertTrue(saved.name.startswith("ocr_"))
        self.assertEqual(saved.suffix, ".txt")
        self.assertEqual(saved.read_text(encoding="utf-8"), "本地 OCR 结果\n")

    def test_existing_file_is_never_overwritten(self):
        target = self.root / "existing.txt"
        target.write_text("旧记录", encoding="utf-8")
        with self.assertRaisesRegex(FileExistsError, "拒绝覆盖"):
            save_ocr_text("新记录", target)
        self.assertEqual(target.read_text(encoding="utf-8"), "旧记录")

    def test_empty_text_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "OCR 结果为空"):
            save_ocr_text("   ", self.root / "empty.txt")


if __ocr_test__ == "__main__":
    unittest.main()
