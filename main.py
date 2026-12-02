"""Beikao-AI 命令行入口。"""
import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path

from config import DATA_DIR
from automation.adb import check_adb, take_screenshot
from automation.diagnostics import run_diagnostics
from automation.gesture import preview_swipe, swipe_next
from recognition.ocr import recognize, save_ocr_text
from database.questions import add_wrong, list_wrong


def _latest_ocr_file():
    """返回 data/ocr 中最新的自动命名 OCR 文本文件。"""
    ocr_dir = DATA_DIR / "ocr"
    files = list(ocr_dir.glob("ocr_*.txt"))
    if not files:
        raise FileNotFoundError(
            "没有找到已保存的 OCR 文本。请先运行 python main.py ocr --save，"
            "或使用 review-ocr --file 指定文件。"
        )
    return max(files, key=lambda path: path.stat().st_mtime_ns)


def review_ocr_file(file_path=None, input_fn=None, output_fn=None):
    """人工核对 OCR 文本，并在二次确认后保存到本地错题本。"""
    input_fn = input if input_fn is None else input_fn
    output_fn = print if output_fn is None else output_fn
    path = Path(file_path).expanduser() if file_path else _latest_ocr_file()
    try:
        ocr_text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"找不到 OCR 文件：{path}") from exc
    if not ocr_text:
        raise ValueError(f"OCR 文件没有文字内容：{path}")

    output_fn(f"OCR 来源：{path}")
    output_fn("------ OCR 原文（请先核对）------")
    output_fn(ocr_text)
    output_fn("--------------------------------")

    entered_question = input_fn(
        "题目内容（可修改；直接回车使用 OCR 全文；输入 q 取消）："
    ).strip()
    if entered_question.lower() in {"q", "quit", "cancel"}:
        output_fn("已取消，错题本没有变化。")
        return None
    question = entered_question or ocr_text
    answer = input_fn("答案/记录（可留空，不会自动填写）：").strip()
    note = input_fn("复习笔记（可留空）：").strip()

    output_fn("------ 待保存内容 ------")
    output_fn("题目：" + question)
    output_fn("答案/记录：" + answer)
    output_fn("复习笔记：" + note)
    output_fn("------------------------")
    confirmation = input_fn("确认写入本地错题本？请输入 yes 确认：").strip().lower()
    if confirmation != "yes":
        output_fn("未收到 yes 确认，已取消；错题本没有变化。")
        return None

    record_id = add_wrong(question, answer, note)
    output_fn(f"已保存到本地错题本，编号：{record_id}")
    return record_id


def build_parser():
    parser = argparse.ArgumentParser(description="Beikao-AI Android 刷题辅助原型")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="检查 ADB 连接")
    sub.add_parser("doctor", help="只读检查 ADB、屏幕分辨率和 OCR 环境")
    screenshot = sub.add_parser("screenshot", help="截取手机屏幕")
    screenshot.add_argument("--device", help="多台设备时指定 ADB 序列号")
    ocr = sub.add_parser("ocr", help="截图或指定本地图片并执行 OCR")
    ocr.add_argument("--image", help="识别本地图片路径；不指定则截图")
    ocr.add_argument("--lang", help="指定语言，例如 chi_sim+eng；默认自动检测")
    ocr.add_argument("--device", help="多台设备时指定 ADB 序列号")
    ocr.add_argument("--save", action="store_true", help="将识别文本保存到本机 data/ocr/ 目录")
    ocr.add_argument("--output", help="指定文本保存路径；提供后自动保存，且不会覆盖已有文件")
    add = sub.add_parser("add-wrong", help="手动添加错题")
    add.add_argument("--question", required=True)
    add.add_argument("--answer", default="")
    add.add_argument("--note", default="")
    sub.add_parser("list-wrong", help="查看错题本")
    review = sub.add_parser("review-ocr", help="人工核对已保存的 OCR 文本后加入错题本")
    review.add_argument("--file", help="OCR 文本文件；不指定时使用 data/ocr 中最新文件")
    swipe = sub.add_parser("swipe-next", help="预览或执行一次右向左滑动")
    swipe.add_argument("--device", help="多台设备时指定 ADB 序列号")
    swipe.add_argument("--dry-run", action="store_true", help="只预览设备和坐标，不触摸屏幕")
    swipe.add_argument("--confirm", action="store_true", help="明确确认执行一次手势")
    return parser


def main():
    args = build_parser().parse_args()
    try:
        if args.command == "check":
            print(check_adb())
        elif args.command == "doctor":
            print(run_diagnostics())
        elif args.command == "screenshot":
            print(f"截图已保存：{take_screenshot(args.device)}")
        elif args.command == "ocr":
            recognized_text = recognize(args.image, args.lang, args.device)
            if recognized_text:
                print(recognized_text)
                if args.save or args.output:
                    saved_path = save_ocr_text(recognized_text, args.output)
                    print(f"识别文本已保存到本机：{saved_path}")
                    print("保存文件仅在本机；请勿上传包含个人答题数据的文件到公开仓库。")
            else:
                print("没有识别到文字，请检查图片清晰度和语言数据。")
                if args.save or args.output:
                    print("未保存空识别结果。")
        elif args.command == "add-wrong":
            print(f"已记录错题，编号：{add_wrong(args.question, args.answer, args.note)}")
        elif args.command == "list-wrong":
            rows = list_wrong()
            if not rows:
                print("错题本为空。")
            for row in rows:
                print(f"#{row['id']} 题目：{row['question']}")
                print(f"   参考答案：{row['answer']}")
                print(f"   笔记：{row['note']}")
                print()
        elif args.command == "review-ocr":
            review_ocr_file(args.file)
        elif args.command == "swipe-next":
            if args.dry_run:
                # dry-run 优先于 --confirm；两者同时提供也绝不触摸屏幕。
                print(preview_swipe(args.device))
            else:
                if not args.confirm:
                    raise RuntimeError("为避免误触，请先预览，再确认操作后添加 --confirm 参数。")
                device = swipe_next(args.device, confirmed=True)
                print(f"已向设备 {device} 发送一次滑动手势。")
    except EOFError:
        print("[已取消] 输入中断，未保存错题。", file=sys.stderr)
        return 1
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError, sqlite3.Error) as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
