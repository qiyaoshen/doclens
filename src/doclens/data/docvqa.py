"""原版单页 DocVQA JSON 适配，不支持多页版或 2026 新竞赛格式。

推理与参考答案使用独立加载接口；不向模型传递原始标注字典。
输入加载器仅白名单提取 questionId/question/image，完全忽略 answers。
"""

from dataclasses import dataclass
import json
from pathlib import Path

from doclens.types import QAInput


@dataclass(frozen=True)
class QASample:
    """数据集编号与无答案的推理输入；不改变 I01 的 QAInput 接口。"""

    sample_id: str
    qa_input: QAInput


@dataclass(frozen=True)
class ReferenceRecord:
    """只供离线评分的一个样本及其所有可接受答案。"""

    sample_id: str
    answers: tuple[str, ...]


def sample_id(value: object) -> str:
    """统一整数/字符串编号；拒绝 bool、空白编号及隐式截断。"""
    if type(value) is int and value >= 0:
        return str(value)
    if isinstance(value, str) and value and value == value.strip():
        return value
    raise ValueError("Sample ID must be a nonnegative integer or a nonblank, trimmed string.")


def _rows(path: Path) -> list[tuple[str, dict]]:
    """检查标注容器与唯一编号，保留原始顺序，仅内部保留原始行，不对外暴露。"""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("Expected a DocVQA object containing a data array.")
    if payload.get("dataset_name", "docvqa") not in ("docvqa", "SP-DocVQA"):
        raise ValueError("Only original single-page DocVQA annotations are supported.")
    rows, seen = [], set()
    for row in payload["data"]:
        if not isinstance(row, dict):
            raise ValueError("Each DocVQA row must be an object.")
        identifier = sample_id(row.get("questionId"))
        if identifier in seen:
            raise ValueError(f"Duplicate sample ID: {identifier}")
        seen.add(identifier)
        rows.append((identifier, row))
    if not rows:
        raise ValueError("The annotation file contains no samples.")
    return rows


def load_inputs(annotation_path: Path, image_root: Path) -> tuple[QASample, ...]:
    """加载无答案样本；图片相对 image_root，越界路径/缺失文件立即报错。

    此处只检查文件存在；图片格式、尺寸和字节编码仍由 prepare_input 负责。
    即使标注没有 answers（例如 test split），也可加载推理输入。
    """
    base = image_root.resolve()
    samples = []
    for identifier, row in _rows(annotation_path):
        question, image = row.get("question"), row.get("image")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Sample {identifier}: question must be a nonblank string.")
        if not isinstance(image, str) or not image.strip():
            raise ValueError(f"Sample {identifier}: image must be a relative path.")
        relative = Path(image)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Sample {identifier}: image path escapes image_root.")
        path = (base / relative).resolve()
        if not path.is_relative_to(base):
            raise ValueError(f"Sample {identifier}: image symlink escapes image_root.")
        if not path.is_file():
            raise ValueError(f"Sample {identifier}: image file is missing.")
        samples.append(QASample(identifier, QAInput(path, question)))
    return tuple(samples)


def load_references(annotation_path: Path) -> tuple[ReferenceRecord, ...]:
    """独立加载参考答案；无答案的 test split 不可本地评分，不静默跳过。"""
    references = []
    for identifier, row in _rows(annotation_path):
        answers = row.get("answers")
        if not isinstance(answers, list) or not answers or any(
            not isinstance(answer, str) or not answer.strip() for answer in answers
        ):
            raise ValueError(f"Sample {identifier}: nonempty reference answers are required for scoring.")
        references.append(ReferenceRecord(identifier, tuple(answers)))
    return tuple(references)
