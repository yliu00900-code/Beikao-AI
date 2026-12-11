"""需要明确确认才执行的单次屏幕滑动。"""
import subprocess

from config import (
    SWIPE_START_X, SWIPE_START_Y, SWIPE_END_X, SWIPE_END_Y,
    SWIPE_DURATION_MS,
)
from automation.adb import connected_devices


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


def preview_swipe(device_serial=None):
    """只读预览目标设备和手势坐标，不执行任何触屏命令。"""
    selected = _resolve_device(device_serial)
    return "\n".join([
        "滑动预览（只读，不会触摸屏幕）",
        f"目标设备：{selected}",
        f"起点坐标：({SWIPE_START_X}, {SWIPE_START_Y})",
        f"终点坐标：({SWIPE_END_X}, {SWIPE_END_Y})",
        f"持续时间：{SWIPE_DURATION_MS} ms",
        "请先确认 config.py 中的坐标已按当前屏幕校准；本次没有执行手势。",
    ])


def swipe_next(device_serial=None, confirmed=False):
    """执行一次滑动；必须显式确认，且多设备时必须指定目标序列号。"""
    if not confirmed:
        raise RuntimeError("为避免误触，必须明确确认后才能滑动；请通过命令行添加 --confirm。")

    selected = _resolve_device(device_serial)
    subprocess.run(
        ["adb", "-s", selected, "shell", "input", "swipe",
         str(SWIPE_START_X), str(SWIPE_START_Y),
         str(SWIPE_END_X), str(SWIPE_END_Y),
         str(SWIPE_DURATION_MS)],
        check=True, timeout=15
    )
    return selected
