"""读取并校验模型连接配置；仅显式调用 load_config() 时读取 .env。"""

from dataclasses import dataclass, field
import os
from pathlib import Path

from dotenv import load_dotenv

# 本轮支持源码检出 + uv editable 安装；路径不随 PyCharm 的工作目录变化。
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ModelConfig:
    """当前连接配置，密钥不参与 repr；请求参数仍固定在模型适配器中。"""

    api_key: str = field(repr=False)
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"

    def __post_init__(self) -> None:
        """直接构造与从环境读取均执行相同校验，避免绕过地址限制。"""
        object.__setattr__(self, "api_key", self.api_key.strip())
        object.__setattr__(self, "base_url", self.base_url.rstrip("/"))
        if not self.api_key:
            raise ValueError("Set DEEPSEEK_API_KEY in the project .env file.")
        if self.base_url not in {"https://api.deepseek.com", "https://api.deepseek.com/v1"}:
            raise ValueError("This baseline expects the official DeepSeek endpoint.")


def load_config(env_path: Path | None = None) -> ModelConfig:
    """加载配置，已有环境变量优先于 .env；配置错误抛出 ValueError。

    默认读取源码仓库根目录的 .env，可显式传路径用于测试或其他调用者。
    dotenv 将文件中的值补充到进程环境中；不要用此函数切换多套账号。
    """
    load_dotenv(env_path if env_path is not None else PROJECT_ROOT / ".env", override=False)
    return ModelConfig(
        api_key=os.getenv("DEEPSEEK_API_KEY", ""),
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
    )
