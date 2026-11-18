"""确定性文本指标，输出 0–1；阈值和规范化规则见 docs/data/README.md。

ANLS 按原始公式及 Google Research Pix2Struct 的公开实现约定：lower，
不裁空格，归一化编辑距离严格小于 0.5 才计分；多参考取最大值。
EM 是本项目单独冻结的 lower + strip 规则，不删标点或压缩内部空格。
"""

from collections.abc import Sequence


def _check_references(answers: Sequence[str]) -> None:
    if isinstance(answers, str) or not answers or any(
        not isinstance(answer, str) or not answer.strip() for answer in answers
    ):
        raise ValueError("At least one nonblank reference answer is required.")


def levenshtein(left: str, right: str) -> int:
    """Unicode 字符级插入/删除/替换距离；仅保存两行，空间 O(min(m,n))。"""
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for i, char_left in enumerate(left, 1):
        current = [i]
        for j, char_right in enumerate(right, 1):
            current.append(min(current[-1] + 1, previous[j] + 1,
                               previous[j - 1] + (char_left != char_right)))
        previous = current
    return previous[-1]


def anls(prediction: str | None, answers: Sequence[str]) -> float:
    """单题最大 ANLS；空预测为零，缺失参考答案是数据错误。"""
    _check_references(answers)
    if prediction is not None and not isinstance(prediction, str):
        raise ValueError("Prediction must be a string or null.")
    if prediction is None or not prediction.strip():
        return 0.0
    predicted = prediction.lower()
    best = 0.0
    for answer in answers:
        target = answer.lower()
        distance = levenshtein(predicted, target)
        length = max(len(predicted), len(target))
        # 使用整数比较，明确排除距离恰好为 0.5 的边界。
        if 2 * distance < length:
            best = max(best, 1.0 - distance / length)
    return best


def exact_match(prediction: str | None, answers: Sequence[str]) -> float:
    """项目 EM：忽略大小写及首尾空白，保留内部空白、标点与数字格式。"""
    _check_references(answers)
    if prediction is not None and not isinstance(prediction, str):
        raise ValueError("Prediction must be a string or null.")
    if prediction is None or not prediction.strip():
        return 0.0
    return float(any(prediction.lower().strip() == answer.lower().strip() for answer in answers))
