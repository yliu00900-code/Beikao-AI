"""需要明确确认且完成坐标校准才执行的单次屏幕滑动。"""
import re
import subprocess

from config import (
    SWIPE_START_X, SWIPE_START_Y, SWIPE_END_X, SWIPE_END_Y,
    SWIPE_DURATION_MS,
)
from automation.adb import connected_devices

# 默认关闭；核对当前设备坐标后，用户可手动改为 True。
SWIPE_COORDINATES_CALIBRATED = False


def _resolve_device(device_serial=None):
    """解析唯一目标设备；多设备时不擅自选择。"""
    devices = connected_devices()
    if not devices:
        raise RuntimeError("没有已连接的 ADB 设备")

    if device_serial:
        if device_serial not in devices:
            raise RuntimeError(
                f"指定设备 {device_serial} 未连接。当前设备：{', '.join(devices)}"
            )
        return device_serial

    if len(devices) > 1:
        raise RuntimeError(
            "检测到多台设备，请使用 --device 指定目标设备：" + ", ".join(devices)
        )
    return devices[0]


def _read_screen_size(device_serial):
    """读取设备当前有效分辨率；存在 Override size 时优先使用它。"""
    try:
        result = subprocess.run(
            ["adb", "-s", device_serial, "shell", "wm", "size"],
            check=True, capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"无法读取设备屏幕分辨率：{exc}") from exc

    matches = re.findall(r"(?:Physical|Override) size:\\s*(\\d+)x(\\d+)", result.stdout or "")
    if not matches:
        raise RuntimeError("无法解析屏幕分辨率；为避免误触，已拒绝滑动。")
    width, height = map(int, matches[-1])
    if width <= 0 or height <= 0:
        raise RuntimeError("设备返回了无效屏幕分辨率；已拒绝滑动。")
    return width, height


def _validate_swipe_coordinates(width, height):
    """确保起点、终点都位于当前屏幕像素范围内。"""
    points = {
        "起点": (SWIPE_START_X, SWIPE_START_Y),
        "终点": (SWIPE_END_X, SWIPE_END_Y),
    }
    for label, (x, y) in points.items():
        if not (0 <= x < width and 0 <= y < height):
            raise RuntimeError(
                f"{label}坐标 ({x}, {y}) 超出屏幕范围 "
                f"（宽 {width}，高 {height}）；已拒绝滑动。"
            )
    if SWIPE_DURATION_MS <= 0:
        raise RuntimeError("滑动持续时间必须大于 0；已拒绝滑动。")


def preview_swipe(device_serial=None):
    """只读预览目标设备和手势坐标，不执行任何触屏命令。"""
    selected = _resolve_device(device_serial)
    calibrated = SWIPE_COORDINATES_CALIBRATED
    calibration = "已标记校准" if calibrated else "未校准（执行会被禁止）"
    return "\\n".join([
        "滑动预览（只读，不会触摸屏幕）",
        f"目标设备：{selected}",
        f"起点坐标：({SWIPE_START_X}, {SWIPE_START_Y})",
        f"终点坐标：({SWIPE_END_X}, {SWIPE_END_Y})",
        f"持续时间：{SWIPE_DURATION_MS} ms",
        f"坐标状态：{calibration}",
        "请按当前设备分辨率核对坐标；本次没有执行手势。",
    ])


def swipe_next(device_serial=None, confirmed=False):
    """执行一次滑动；必须校准、显式确认、指定唯一设备且坐标有效。"""
    if not confirmed:
        raise RuntimeError("为避免误触，必须明确确认后才能滑动；请通过命令行添加 --confirm。")
    if not SWIPE_COORDINATES_CALIBRATED:
        raise RuntimeError(
            "滑动坐标尚未校准。请先运行 doctor 查看屏幕分辨率，"
            "核对 config.py 中四个坐标后，将本文件顶部的 SWIPE_COORDINATES_CALIBRATED 改为 True。"
        )

    selected = _resolve_device(device_serial)
    width, height = _read_screen_size(selected)
    _validate_swipe_coordinates(width, height)
    subprocess.run(
        ["adb", "-s", selected, "shell", "input", "swipe",
         str(SWIPE_START_X), str(SWIPE_START_Y),
         str(SWIPE_END_X), str(SWIPE_END_Y),
         str(SWIPE_DURATION_MS)],
        check=True, timeout=15
    )
    return selected
