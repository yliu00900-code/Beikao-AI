"""PNG 截图完整性校验测试。"""
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from automation.adb import _is_complete_png


def chunk(kind, data):
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)


def tiny_png():
    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    pixels = zlib.compress(b"\x00\x7f")
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", pixels)
        + chunk(b"IEND", b"")
    )


class PngIntegrityTests(unittest.TestCase):
    def check_bytes(self, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "capture.png"
            path.write_bytes(data)
            return _is_complete_png(path)

    def test_valid_png_is_accepted(self):
        self.assertTrue(self.check_bytes(tiny_png()))

    def test_truncated_idat_is_rejected(self):
        data = tiny_png()
        self.assertFalse(self.check_bytes(data[:-8]))

    def test_bad_chunk_crc_is_rejected(self):
        data = bytearray(tiny_png())
        data[-5] ^= 0x01
        self.assertFalse(self.check_bytes(data))

    def test_missing_iend_is_rejected(self):
        data = tiny_png()
        self.assertFalse(self.check_bytes(data[:-12]))

    def test_trailing_bytes_after_iend_are_rejected(self):
        self.assertFalse(self.check_bytes(tiny_png() + b"extra"))


if __name__ == "__main__":
    unittest.main()
