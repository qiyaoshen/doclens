"""按完整参考集合对齐预测并离线汇总；不加载图片、密钥或模型。"""

from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
from collections.abc import Sequence

from doclens.data.docvqa import ReferenceRecord, sample_id
from doclens.evaluation.metrics import anls, exact_match
from doclens.types import QAResult


@dataclass(frozen=True)
class Prediction:
    """单次基线的评测记录；status 是执行状态，不是答案正确性。"""

    sample_id: str
    answer: str | None
    finish_reason: str | None
    status: str = "completed"

    def __post_init__(self) -> None:
        object.__setattr__(self, "sample_id", sample_id(self.sample_id))
        if self.answer is not None and not isinstance(self.answer, str):
            raise ValueError("Prediction answer must be a string or null.")
        if self.finish_reason is not None and not isinstance(self.finish_reason, str):
            raise ValueError("finish_reason must be a string or null.")
        if not isinstance(self.status, str) or self.status not in {"completed", "failed", "abstained", "not_run", "needs_review"}:
            raise ValueError("Unsupported prediction status for the single-pass baseline.")


def from_baseline(identifier: str, result: QAResult) -> Prediction:
    """包装 I01 结果；完整性与 UNKNOWN 由评测器统一归类，不依赖 CLI 退出码。"""
    return Prediction(identifier, result.answer, result.finish_reason)


def load_predictions(path: Path) -> tuple[Prediction, ...]:
    """读取项目预测 JSON 数组；要求显式字段，避免误把裸答案当作完整成功。

    每项字段为 sample_id、answer、finish_reason、status，额外字段不传入评分。
    重复/未知编号在 evaluate_run 中拒绝；空数组允许，所有样本计为未运行。
    """
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("Predictions must be a JSON array.")
    required = {"sample_id", "answer", "finish_reason", "status"}
    predictions = []
    for row in rows:
        if not isinstance(row, dict) or not required.issubset(row):
            raise ValueError("Each prediction needs sample_id, answer, finish_reason and status.")
        predictions.append(Prediction(**{key: row[key] for key in required}))
    return tuple(predictions)


def prediction_state(prediction: Prediction) -> str:
    """只有完整非空答案可评分；UNKNOWN 视为项目拒答标记。"""
    if prediction.status != "completed":
        return prediction.status
    if prediction.finish_reason != "stop" or not prediction.answer or not prediction.answer.strip():
        return "failed"
    if prediction.answer.strip().upper() == "UNKNOWN":
        return "abstained"
    return "completed"


def evaluate_run(references: Sequence[ReferenceRecord], predictions: Sequence[Prediction]) -> dict:
    """按提供的全部参考样本求平均：缺失/失败/拒答均为零，空集合报错。

    本轮参考集合就是完整标注文件，不能按已有预测筛选分母。
    I03 的 score_run 会先按冻结清单选择参考集合；本函数不处理成本或策略对比。
    """
    if not references:
        raise ValueError("Cannot evaluate an empty reference set.")
    ids = [reference.sample_id for reference in references]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate reference IDs.")
    expected = set(ids)
    indexed = {}
    for prediction in predictions:
        if prediction.sample_id not in expected:
            raise ValueError(f"Unknown prediction ID: {prediction.sample_id}")
        if prediction.sample_id in indexed:
            raise ValueError(f"Duplicate prediction ID: {prediction.sample_id}")
        indexed[prediction.sample_id] = prediction
    rows = []
    counts = Counter({state: 0 for state in ("completed", "failed", "abstained", "not_run", "needs_review")})
    for reference in references:
        prediction = indexed.get(reference.sample_id)
        state = prediction_state(prediction) if prediction else "not_run"
        answer = prediction.answer if prediction and state == "completed" else None
        # 即使此题没有预测，仍检查参考答案有效性，不隐藏数据问题。
        rows.append({"sample_id": reference.sample_id, "status": state,
                     "anls": anls(answer, reference.answers),
                     "exact_match": exact_match(answer, reference.answers)})
        counts[state] += 1
    return {
        "schema_version": "i02-v1",
        "metric_policy": {"anls": "lower_only_distance_lt_0.5_v1", "exact_match": "lower_strip_v1",
                          "scale": "0-1", "denominator": "all_reference_samples"},
        "sample_count": len(rows), "prediction_count": len(predictions),
        "status_counts": dict(counts),
        "anls": sum(row["anls"] for row in rows) / len(rows),
        "exact_match": sum(row["exact_match"] for row in rows) / len(rows),
        "samples": rows,
    }
