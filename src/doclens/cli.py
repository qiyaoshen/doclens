"""DocLens 最小基线：单张文档图片 + 问题 → 一次模型回答。

--dry-run 仅在本地检查输入，不读取 .env、不联网，也不产生费用。
正常运行会上传图片和问题，产生一次计费请求；不执行 OCR 或重读。
退出码：0 流程完成（不保证答案完整/正确）；1 API/响应错误；2 输入/配置错误。
诊断写入 stderr；正常请求的 JSON 结果写入 stdout。
"""

import argparse
import json
from pathlib import Path
import sys

from doclens.config import load_config
from doclens.models.client import ModelRequestError
from doclens.service import answer_question, prepare_input
from doclens.types import QAInput


def main(argv: list[str] | None = None) -> int:
    """执行命令；argv 为 None 时使用进程参数，也支持测试传入参数列表。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True, help="Local JPEG/PNG/WebP path")
    parser.add_argument("--question", required=True, help="Question to answer from the image")
    parser.add_argument("--dry-run", action="store_true", help="Validate locally; no API request")
    args = parser.parse_args(argv)
    try:
        prepared = prepare_input(QAInput(image_path=args.image, question=args.question))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.dry_run:
        width, height = prepared.size
        print(f"Image OK: {width} x {height}. Question OK. No API request made.")
        return 0

    # 本地输入通过且不是 dry-run 后才读取密钥，保护纯本地操作边界。
    try:
        config = load_config()
    except ValueError as exc:
        parser.error(str(exc))
    try:
        result = answer_question(prepared, config)
    except ModelRequestError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    # 保留旧行为：此类结果只警告，退出码仍为 0；不能据此认定适合评分。
    if result.finish_reason != "stop" or not result.answer:
        print("Warning: answer may be incomplete or unavailable; inspect finish_reason.", file=sys.stderr)
    return 0
