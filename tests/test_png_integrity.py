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

    def test_oversized_dimensions_are_rejected(self):
        header = struct.pack(">IIBBBBB", 20000, 1, 8, 0, 0, 0, 0)
        data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
        self.assertFalse(self.check_bytes(data))

    def test_total_pixel_limit_is_enforced(self):
        # 每边都低于单边上限，但总像素超过 6400 万。
        header = struct.pack(">IIBBBBB", 8192, 8192, 8, 0, 0, 0, 0)
        data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
        self.assertFalse(self.check_bytes(data))

    def test_trailing_bytes_inside_idat_are_rejected(self):
        data = tiny_png()
        offset = 8 + 25
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        payload = data[offset + 8:offset + 8 + length] + b"junk"
        body = b"IDAT" + payload
        idat = struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)
        iend = data[offset + 12 + length:]
        self.assertFalse(self.check_bytes(data[:offset] + idat + iend))

    def test_nonconsecutive_idat_chunks_are_rejected(self):
        data = tiny_png()
        offset = 8 + 25
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        idat_end = offset + 12 + length
        idat = data[offset:idat_end]
        iend = data[idat_end:]
        text_chunk = chunk(b"tEXt", b"note\x00x")
        self.assertFalse(self.check_bytes(data[:offset] + idat + text_chunk + idat + iend))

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
