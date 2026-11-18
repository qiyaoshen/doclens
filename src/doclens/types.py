"""当前基线的数据契约；批量评测与工具轨迹字段将在后续迭代加入。"""

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class QAInput:
    """原始推理输入，刻意不接收参考答案；图片路径相对调用者工作目录。"""

    image_path: Path
    question: str


@dataclass(frozen=True)
class PreparedInput:
    """通过本地校验的输入；Base64 不出现在默认 repr 中，避免误写日志。

    由 prepare_input() 构造。复用该对象可避免重复读取和编码同一张图片。
    """

    question: str
    image_url: str = field(repr=False)
    size: tuple[int, int]


@dataclass(frozen=True)
class QAResult:
    """保持旧基线 JSON 字段；缺失答案/用量保留 None，不判断答案正确性。"""

    requested_model: str
    returned_model: str
    answer: str | None
    finish_reason: str
    latency_seconds: float
    usage: dict[str, Any] | None
    settings: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """生成独立的可序列化字典，不包含输入图片或密钥。"""
        return asdict(self)
