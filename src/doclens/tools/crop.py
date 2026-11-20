"""本地裁剪工具：严格校验模型候选框，处理已冻结字节，不改原图。"""

import base64
from dataclasses import dataclass
import hashlib
from io import BytesIO
import json
import math
import time

from PIL import Image

from doclens.types import PreparedInput

# 这些固定参数也进入 B 的配置摘要；改变后不得恢复旧运行。
CROP_SETTINGS = {"padding": 0.02, "scale": 2, "min_side": 16,
                 "max_side": 8192, "max_bytes": 20 * 1024 * 1024}


# 模型输出协议与内部 Region 坐标分开；旧记录仅按旧协议离线重放。
LOCALIZATION_PROTOCOL = "bbox_normalized_1000_v2"


@dataclass(frozen=True)
class Region:
    """归一化框：原点左上，右/下边界不包含在裁剪像素内。"""

    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self):
        values = (self.left, self.top, self.right, self.bottom)
        if any(type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x <= 1 for x in values):
            raise ValueError("Region coordinates must be finite numbers in [0,1].")
        if self.left >= self.right or self.top >= self.bottom:
            raise ValueError("Region must have positive width and height.")

    def as_list(self) -> list[float]:
        return [self.left, self.top, self.right, self.bottom]


def _parse_object(text: str) -> dict:
    """共享严格 JSON 解析；协议调用者另行校验字段与坐标，不猜测格式。"""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate localization key.")
            result[key] = value
        return result
    try:
        data = json.loads(text, object_pairs_hook=unique)
    except (TypeError, json.JSONDecodeError):
        raise ValueError("Localization must be a JSON object.") from None
    if not isinstance(data, dict):
        raise ValueError("Localization must be a JSON object.")
    return data


def parse_region(text: str) -> Region:
    """旧版 0–1 bbox 解析，仅供历史记录复现；不接受新版坐标或隐式换算。"""
    data = _parse_object(text)
    if set(data) != {"bbox"}:
        raise ValueError("Localization must contain only bbox.")
    if not isinstance(data["bbox"], list) or len(data["bbox"]) != 4:
        raise ValueError("bbox must contain exactly four coordinates.")
    return Region(*data["bbox"])


def parse_localization(text: str) -> Region:
    """解析 v2 明示的 0–1000 整数框，转换为裁剪工具内部的 0–1 Region。

    coordinate_space 必须显式声明且匹配；不能按数值大小推断像素/千分制。
    不接受浮点数、布尔值、越界、反向框、缺字段或额外动作。声明和格式
    正确仍不保证模型实际定位正确，该问题需另行检查原图与候选区域。
    """
    data = _parse_object(text)
    if set(data) != {"coordinate_space", "bbox"} or data["coordinate_space"] != "normalized_1000":
        raise ValueError("Localization requires coordinate_space=normalized_1000 and bbox only.")
    bbox = data["bbox"]
    if not isinstance(bbox, list) or len(bbox) != 4:
        raise ValueError("bbox must contain exactly four coordinates.")
    if any(type(value) is not int or not 0 <= value <= 1000 for value in bbox):
        raise ValueError("Localization coordinates must be integers in [0,1000].")
    return Region(*(value / 1000 for value in bbox))


def crop_region(prepared: PreparedInput, region: Region) -> tuple[PreparedInput, dict]:
    """裁剪内存中的原始字节，添加 2% 整页边距并最多放大两倍。

    候选框本身不越界修正；合法框的边距才截到图像边界。小于 16 像素
    的候选区域在加边距前拒绝。只做插值放大，不生成或补写文字。
    返回图片输入和不含 Base64 的轨迹元数据；本工具不联网、不写磁盘。
    """
    started = time.perf_counter()
    width, height = prepared.size
    pixels = [math.floor(region.left * width), math.floor(region.top * height),
              math.ceil(region.right * width), math.ceil(region.bottom * height)]
    if min(pixels[2] - pixels[0], pixels[3] - pixels[1]) < CROP_SETTINGS["min_side"]:
        raise ValueError("Region is too small to inspect.")
    margin_x = math.ceil(width * CROP_SETTINGS["padding"])
    margin_y = math.ceil(height * CROP_SETTINGS["padding"])
    box = [max(0, pixels[0] - margin_x), max(0, pixels[1] - margin_y),
           min(width, pixels[2] + margin_x), min(height, pixels[3] + margin_y)]
    source = base64.b64decode(prepared.image_url.split(",", 1)[1], validate=True)
    with Image.open(BytesIO(source)) as image:
        if image.size != prepared.size:
            raise ValueError("Prepared image dimensions differ from the source bytes.")
        if image.getexif().get(274, 1) != 1:
            raise ValueError("EXIF-rotated inputs need explicit orientation normalization before inspection.")
        image.load()
        crop = image.crop(tuple(box)).convert("RGB")
        factor = min(CROP_SETTINGS["scale"], CROP_SETTINGS["max_side"] / max(crop.size))
        size = tuple(max(1, math.floor(side * factor)) for side in crop.size)
        if size != crop.size:
            crop = crop.resize(size, Image.Resampling.LANCZOS)
        buffer = BytesIO()
        crop.save(buffer, format="PNG")
    raw = buffer.getvalue()
    if len(raw) > CROP_SETTINGS["max_bytes"]:
        raise ValueError("Encoded crop exceeds the image byte limit.")
    observation = PreparedInput(prepared.question, "data:image/png;base64," + base64.b64encode(raw).decode("ascii"), size)
    trace = {"tool": "crop", "bbox": region.as_list(), "pixel_box": box,
             "source_size": list(prepared.size), "output_size": list(size),
             "image_sha256": hashlib.sha256(raw).hexdigest(),
             "elapsed_seconds": round(time.perf_counter() - started, 6)}
    return observation, trace
