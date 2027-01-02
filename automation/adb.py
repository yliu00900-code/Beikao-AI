"""ADB 连接检查与屏幕截图。"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from config import CAPTURE_DIR, LATEST_SCREENSHOT


_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _png_expected_bytes(width, height, bit_depth, color_type, interlace):
    """按 PNG 规范计算所有扫描线（含每行 filter 字节）的解压长度。"""
    channels_by_type = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    allowed_depths = {
        0: {1, 2, 4, 8, 16},
        2: {8, 16},
        3: {1, 2, 4, 8},
        4: {8, 16},
        6: {8, 16},
    }
    if color_type not in channels_by_type:
        return None
    if bit_depth not in allowed_depths[color_type] or interlace not in (0, 1):
        return None

    channels = channels_by_type[color_type]
    passes = [(0, 0, 1, 1)] if interlace == 0 else [
        (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8),
        (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2),
        (0, 1, 1, 2),
    ]
    total = 0
    for x_start, y_start, x_step, y_step in passes:
        pass_width = max(0, (width - x_start + x_step - 1) // x_step)
        pass_height = max(0, (height - y_start + y_step - 1) // y_step)
        if pass_width and pass_height:
            row_bytes = (pass_width * channels * bit_depth + 7) // 8
            total += pass_height * (row_bytes + 1)
    return total


def _is_complete_png(path):
    """验证 PNG 结构，并将 IDAT 解压输出严格限制为图像规范长度。"""
    import struct
    import zlib

    try:
        with open(path, "rb") as image:
            if image.read(8) != _PNG_SIGNATURE:
                return False
            first = True
            seen_idat = False
            idat_ended = False
            expected_output = None
            output_count = 0
            decompressor = zlib.decompressobj()
            while True:
                header = image.read(8)
                if len(header) != 8:
                    return False
                length, chunk_type = struct.unpack(">I4s", header)
                if length > 100 * 1024 * 1024:
                    return False
                data = image.read(length)
                crc_bytes = image.read(4)
                if len(data) != length or len(crc_bytes) != 4:
                    return False
                expected_crc = struct.unpack(">I", crc_bytes)[0]
                if (zlib.crc32(chunk_type + data) & 0xffffffff) != expected_crc:
                    return False
                if first:
                    if chunk_type != b"IHDR" or length != 13:
                        return False
                    width, height = struct.unpack(">II", data[:8])
                    if width == 0 or height == 0 or width > 16384 or height > 16384:
                        return False
                    if width * height > 64 * 1024 * 1024:
                        return False
                    bit_depth, color_type, compression, filter_method, interlace = data[8:]
                    if compression != 0 or filter_method != 0:
                        return False
                    expected_output = _png_expected_bytes(
                        width, height, bit_depth, color_type, interlace
                    )
                    if expected_output is None:
                        return False
                    first = False
                elif chunk_type == b"IHDR":
                    return False

                if chunk_type == b"IDAT":
                    if idat_ended or decompressor.eof:
                        return False
                    seen_idat = True
                    pending = data
                    while pending:
                        # 多解压 1 字节即可识别超长数据；绝不无界展开压缩流。
                        remaining = expected_output + 1 - output_count
                        if remaining <= 0:
                            return False
                        decoded = decompressor.decompress(pending, remaining)
                        output_count += len(decoded)
                        if output_count > expected_output:
                            return False
                        pending = decompressor.unconsumed_tail
                        if decompressor.unused_data:
                            return False
                        if pending and not decoded:
                            return False
                elif chunk_type == b"IEND":
                    if (length != 0 or not seen_idat or not decompressor.eof
                            or output_count != expected_output):
                        return False
                    return image.read(1) == b""
                elif seen_idat:
                    idat_ended = True
    except (OSError, ValueError, struct.error, zlib.error):
        return False


def _run_adb(*args, timeout=20):
    if not shutil.which("adb"):
        raise RuntimeError("找不到 adb。请在 Termux 执行：pkg install android-tools")
    result = subprocess.run(["adb", *args], capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "ADB 命令失败")
    return result.stdout.strip()


def connected_devices():
    output = _run_adb("devices")
    return [line.split("\t")[0] for line in output.splitlines()[1:] if line.strip().endswith("\tdevice")]


def check_adb():
    output = _run_adb("devices")
    devices = [line for line in output.splitlines()[1:] if line.strip().endswith("\tdevice")]
    return "ADB 已连接：\n" + "\n".join(devices) if devices else (
        "未发现已授权设备。请开启无线调试并执行 adb pair / adb connect。\n" + output
    )


def take_screenshot(device_serial=None):
    """保存当前连接设备截图；多设备时要求指定序列号，并保护上一张有效截图。"""
    devices = connected_devices()
    if not devices:
        raise RuntimeError("没有已连接的 ADB 设备，请先运行 python main.py check")
    if device_serial and device_serial not in devices:
        raise RuntimeError(f"指定设备 {device_serial} 未连接。当前设备：{', '.join(devices)}")
    if not device_serial:
        if len(devices) > 1:
            raise RuntimeError("检测到多台设备，请使用 --device 指定其中一台：" + ", ".join(devices))
        device_serial = devices[0]

    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        # 先写入同目录临时文件；只有收到有效 PNG 后才替换 latest.png。
        with tempfile.NamedTemporaryFile(
            prefix=".latest-", suffix=".png", dir=CAPTURE_DIR, delete=False
        ) as output:
            temporary_path = Path(output.name)
            result = subprocess.run(
                ["adb", "-s", device_serial, "exec-out", "screencap", "-p"],
                stdout=output, stderr=subprocess.PIPE, timeout=30
            )

        if result.returncode:
            message = result.stderr.decode("utf-8", "ignore").strip()
            raise RuntimeError(message or "ADB 截图失败，上一张有效截图已保留。")

        if not _is_complete_png(temporary_path):
            raise RuntimeError("ADB 返回的 PNG 不完整或校验失败，已保留上一张有效截图。")

        os.replace(temporary_path, LATEST_SCREENSHOT)
        temporary_path = None
        return LATEST_SCREENSHOT
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ADB 截图超时，请检查无线调试连接后重试。") from exc
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
