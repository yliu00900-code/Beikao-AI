"""Tesseract OCR：支持检测语言包、中文缺失时降级提示，以及本地图片识别。"""
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from automation.adb import take_screenshot
from config import DATA_DIR


def available_languages():
    if not shutil.which("tesseract"):
        raise RuntimeError("找不到 tesseract。请在 Termux 执行：pkg install tesseract")
    try:
        result = subprocess.run(
            ["tesseract", "--list-langs"], capture_output=True, text=True, timeout=15
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("读取 Tesseract 语言包列表超时。请检查 Termux 是否卡顿后重试。") from exc
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "无法读取 Tesseract 语言包列表")
    lines = (result.stdout or result.stderr).splitlines()
    # Tesseract 的首行是说明，后续每行是语言代码。
    return [line.strip() for line in lines[1:] if line.strip()]


def select_language(requested, languages):
    """返回 OCR 语言参数及可选提示；显式请求缺失语言时拒绝静默降级。"""
    installed = set(languages)
    if requested:
        wanted = [part.strip() for part in requested.split("+") if part.strip()]
        missing = [lang for lang in wanted if lang not in installed]
        if missing:
            raise RuntimeError(
                "缺少指定语言包：" + ", ".join(missing) +
                "。已安装语言：" + (", ".join(languages) or "无")
            )
        return "+".join(wanted), None
    if "chi_sim" in installed and "eng" in installed:
        return "chi_sim+eng", None
    if "chi_sim" in installed:
        return "chi_sim", None
    if "eng" in installed:
        return "eng", "尚未安装 chi_sim 中文语言包，本次仅使用 eng；中文识别准确度可能很低。"
    if languages:
        return languages[0], "没有发现 chi_sim 或 eng，本次使用已安装的语言：" + languages[0]
    raise RuntimeError("Tesseract 没有可用语言包。请先安装至少一个 traineddata 语言文件。")


def recognize(image_path=None, language=None, device_serial=None):
    """识别指定图片或 ADB 截图；没有识别到文字时返回空字符串。"""
    langs = available_languages()
    selected, warning = select_language(language, langs)
    if warning:
        print("[OCR 提示] " + warning, file=sys.stderr)

    if image_path is None:
        source = take_screenshot(device_serial)
    else:
        source = Path(image_path).expanduser()
        if not source.is_file():
            raise RuntimeError(f"图片文件不存在：{source}")

    try:
        result = subprocess.run(
            ["tesseract", str(source), "stdout", "-l", selected],
            capture_output=True, text=True, timeout=60
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "OCR 识别超过 60 秒，已停止本次识别。可尝试裁剪图片、降低图片分辨率后重试。"
        ) from exc
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "OCR 识别失败")
    # 不把“未识别到文字”的提示伪装成 OCR 内容，避免 --save 保存一条假记录。
    return result.stdout.strip()


def save_ocr_text(text, output_path=None):
    """将 OCR 文本保存到本机；默认写入已被 .gitignore 忽略的 data/ocr/。"""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("OCR 结果为空，没有可保存的文字。")

    if output_path is None:
        output_dir = DATA_DIR / "ocr"
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = output_dir / f"ocr_{stamp}.txt"
    else:
        path = Path(output_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)

    try:
        # 使用独占创建模式，文件已存在时拒绝覆盖，保护旧识别记录。
        with path.open("x", encoding="utf-8", newline="\\n") as output:
            output.write(text.strip() + "\\n")
    except FileExistsError as exc:
        raise FileExistsError(
            f"保存文件已存在，为避免覆盖，请换一个文件名：{path}"
        ) from exc
    return path
