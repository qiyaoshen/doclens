"""C1 命令入口：初答 → finish/crop 决策 → 可选一次重读。

复用 inspection 的持久化、预算和评分设施；adaptive-v1 独立标识状态。
默认只预检，显式 --execute 才调用模型。当前没有 OCR 或多轮循环。
"""

from doclens.inspection import main as inspection_main


def main(argv: list[str] | None = None) -> int:
    """提供 python -m doclens.adaptive run/score，与 B 使用独立运行目录。"""
    return inspection_main(argv, adaptive=True)


if __name__ == "__main__":
    raise SystemExit(main())
