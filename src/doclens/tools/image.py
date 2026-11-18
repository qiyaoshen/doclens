"""图片输入校验与编码；不联网、不执行 OCR、不改变原始像素。"""

import base64
from pathlib import Path

from PIL import Image


def image_input(path: Path) -> tuple[str, tuple[int, int]]:
    """校验本地图片，返回 (Base64 data URL, (宽度, 高度))。

    path 相对于调用时的工作目录，也可传入绝对路径。
    支持 JPEG、PNG、WebP；本地限制为不超过 20 MiB、单边不超过 8192 像素。
    文件读取失败抛出 OSError；不支持的格式或超限输入抛出 ValueError。
    保留原始图片字节，不裁剪、不缩放；服务端仍可能预处理图片。
    """
    if path.stat().st_size > 20 * 1024 * 1024:
        raise ValueError("For this baseline, use an image smaller than 20 MiB.")
    # 按实际文件内容识别格式，不依赖扩展名；MIME 类型用于构造 data URL。
    with Image.open(path) as img:
        formats = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
        if img.format not in formats:
            raise ValueError("Use a JPEG, PNG, or WebP image.")
        mime = formats[img.format]
        size = img.size
        if max(size) > 8192:
            raise ValueError("Image dimensions must not exceed 8192 pixels per side.")
        # 检查文件结构；这一步不代表 OCR、文字清晰度检查或完整像素解码。
        img.verify()
    # Base64 只是一种传输编码，不是加密，也不执行文字识别。
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}", size

