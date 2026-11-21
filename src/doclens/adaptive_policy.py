"""C1 的动作契约：只允许结束或查看一个区域，不执行工具、不读取答案标注。"""

from dataclasses import dataclass
import json

from doclens.tools.crop import Region, _parse_object, parse_localization

ADAPTIVE_PROTOCOL = "finish_or_crop_v1"
ADAPTIVE_SETTINGS = {"max_calls_per_sample": 3, "max_crops_per_sample": 1,
                     "reserve_reread_before_decision": True}


@dataclass(frozen=True)
class Decision:
    """已验证动作；finish 没有区域，crop 使用原图归一化 Region。"""

    action: str
    region: Region | None = None


def parse_decision(text: str) -> Decision:
    """拒绝未知动作、额外字段和不合法坐标；不猜测或自动修复响应。"""
    data = _parse_object(text)
    if data == {"action": "finish"}:
        return Decision("finish")
    if data.get("action") == "crop" and set(data) == {"action", "coordinate_space", "bbox"}:
        region = parse_localization(json.dumps({key: data[key] for key in ("coordinate_space", "bbox")}))
        return Decision("crop", region)
    raise ValueError("Decision must be finish or crop with the exact required fields.")


def recorded_decision(record: dict) -> Decision | None:
    """从已保存的完整决策响应重建动作；未完成或无效响应没有可执行动作。

    用于状态校验和报告；不把动作 JSON 当成问答答案，不新增模型调用。
    """
    calls = record["calls"]
    if len(calls) < 2:
        return None
    call = calls[1]
    response = call.get("response")
    if (call.get("phase") != "decide" or call.get("status") != "returned"
            or not isinstance(response, dict) or response.get("finish_reason") != "stop"
            or not isinstance(response.get("answer"), str)):
        return None
    try:
        return parse_decision(response["answer"])
    except ValueError:
        return None
