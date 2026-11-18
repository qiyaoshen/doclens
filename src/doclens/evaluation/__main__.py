"""离线命令：python -m doclens.evaluation；JSON 到 stdout，错误到 stderr。"""

import argparse
import json
from pathlib import Path

from doclens.data.docvqa import load_references
from doclens.evaluation.report import evaluate_run, load_predictions


def main(argv: list[str] | None = None) -> int:
    """从已有标注和预测评分；不运行推理、不加载 .env、不自动写文件。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = evaluate_run(load_references(args.annotations), load_predictions(args.predictions))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
