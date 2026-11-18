"""冻结显式选择的题目顺序、问题与图片摘要；清单中不包含参考答案。"""

import base64
import hashlib
from pathlib import Path

from doclens.data.docvqa import load_inputs, sample_id
from doclens.service import prepare_input
from doclens.storage import content_hash, read_checked, write_checked
from doclens.types import QAInput, PreparedInput


def file_hash(path: Path) -> str:
    """分块计算文件 SHA256，避免一次性加载大型标注文件。"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _image_hash(prepared: PreparedInput) -> str:
    # 对实际准备发送的字节取摘要，而不是随后重新读取可能变化的文件。
    return hashlib.sha256(base64.b64decode(prepared.image_url.split(",", 1)[1])).hexdigest()


def freeze_manifest(annotations: Path, image_root: Path, identifiers: list[str], output: Path) -> dict:
    """显式固定编号与顺序；全量加载只做本地检查，不读取配置或请求模型。"""
    if output.exists():
        raise ValueError("Manifest already exists; use a new path instead of overwriting it.")
    ids = [sample_id(identifier) for identifier in identifiers]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Select at least one unique sample ID.")
    annotation_hash = file_hash(annotations)
    available = {sample.sample_id: sample for sample in load_inputs(annotations, image_root)}
    samples = []
    for identifier in ids:
        if identifier not in available:
            raise ValueError(f"Unknown selected ID: {identifier}")
        source = available[identifier].qa_input
        prepared = prepare_input(source)
        item = {"sample_id": identifier, "question": source.question,
                "image": source.image_path.relative_to(image_root.resolve()).as_posix(),
                "image_sha256": _image_hash(prepared), "size": list(prepared.size)}
        item["input_hash"] = content_hash(item)
        samples.append(item)
    if file_hash(annotations) != annotation_hash:
        raise ValueError("Annotations changed during manifest preparation.")
    manifest = {"schema_version": "manifest-v1", "annotation_sha256": annotation_hash, "samples": samples}
    validate_manifest(manifest)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_checked(output, manifest)
    return manifest


def validate_manifest(manifest: dict) -> None:
    """只接受本版明确字段，验证逐题摘要与编号，不让原始答案混入运行器。"""
    if set(manifest) != {"schema_version", "annotation_sha256", "samples"} or manifest["schema_version"] != "manifest-v1":
        raise ValueError("Unsupported manifest schema.")
    if not isinstance(manifest["annotation_sha256"], str) or len(manifest["annotation_sha256"]) != 64:
        raise ValueError("Invalid annotation hash.")
    if not isinstance(manifest["samples"], list) or not manifest["samples"]:
        raise ValueError("Manifest must contain samples.")
    seen = set()
    for item in manifest["samples"]:
        if not isinstance(item, dict) or set(item) != {"sample_id", "question", "image", "image_sha256", "size", "input_hash"}:
            raise ValueError("Invalid manifest sample fields.")
        identifier = sample_id(item["sample_id"])
        if identifier != item["sample_id"] or identifier in seen:
            raise ValueError("Manifest IDs must be unique strings.")
        seen.add(identifier)
        if not isinstance(item["question"], str) or not item["question"].strip():
            raise ValueError("Manifest question is blank.")
        if not isinstance(item["image"], str) or not item["image"]:
            raise ValueError("Invalid image path.")
        path = Path(item["image"])
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Manifest image must remain below image_root.")
        if not isinstance(item["size"], list) or len(item["size"]) != 2 or any(type(n) is not int or n <= 0 for n in item["size"]):
            raise ValueError("Invalid image dimensions.")
        if not isinstance(item["image_sha256"], str) or len(item["image_sha256"]) != 64:
            raise ValueError("Invalid image hash.")
        if item["input_hash"] != content_hash({key: value for key, value in item.items() if key != "input_hash"}):
            raise ValueError("Manifest input hash mismatch.")


def load_manifest(path: Path) -> dict:
    manifest = read_checked(path)
    validate_manifest(manifest)
    return manifest


def prepare_sample(item: dict, image_root: Path) -> PreparedInput:
    """在每次请求前复查路径、图片摘要和尺寸，并返回同一份编码后的图片。"""
    base = image_root.resolve()
    path = (base / item["image"]).resolve()
    if not path.is_relative_to(base):
        raise ValueError("Manifest image escapes image_root.")
    prepared = prepare_input(QAInput(path, item["question"]))
    if _image_hash(prepared) != item["image_sha256"] or list(prepared.size) != item["size"]:
        raise ValueError("Image changed since manifest creation; create a new manifest/run.")
    return prepared


def preflight(manifest: dict, image_root: Path) -> None:
    """请求前检查全部清单输入，不将所有 Base64 常驻内存。"""
    validate_manifest(manifest)
    for item in manifest["samples"]:
        prepare_sample(item, image_root)
