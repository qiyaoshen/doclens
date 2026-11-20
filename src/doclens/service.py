"""问答服务：把本地输入准备与一次计费请求分开，供 CLI 和未来批处理复用。"""

from doclens.config import ModelConfig
from doclens.models.client import generate
from doclens.tools.image import image_input
from doclens.types import PreparedInput, QAInput, QAResult


def prepare_input(question_input: QAInput) -> PreparedInput:
    """校验问题和图片并编码；不读配置、不联网，失败抛出 ValueError/OSError。"""
    if not question_input.question.strip():
        raise ValueError("Question must not be blank.")
    image_url, size = image_input(question_input.image_path)
    return PreparedInput(question=question_input.question, image_url=image_url, size=size)


def answer_question(prepared: PreparedInput, config: ModelConfig) -> QAResult:
    """对 prepare_input() 的结果执行一次请求；不打印、不保存、不重试。

    请求错误保留为 ModelRequestError，由 CLI 或未来批处理调用者处理。
    此函数保持策略 A；B 的固定编排由 inspection.run_batch 复用本函数作为初答。
    """
    return generate(prepared, config)
