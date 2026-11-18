"""兼容原来的 python baseline.py 命令；实际实现位于 src/doclens/。

首次使用或依赖变更后，在仓库根目录执行 uv sync --locked 安装本地包。
保留 main/image_input 导入入口；导入本文件不会读取 .env 或调用模型。
"""

from doclens.cli import main
from doclens.tools.image import image_input  # 保留初始版本的公开辅助函数。


if __name__ == "__main__":
    raise SystemExit(main())
