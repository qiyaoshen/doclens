"""本地 JSON 原子保存与独占运行锁（macOS/Linux）。不保存密钥或请求图片。"""

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile


def content_hash(value: object) -> str:
    """规范 JSON 的 SHA256，用于一致性核对；不是防篡改数字签名。"""
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def write_atomic(path: Path, value: object) -> None:
    """同目录临时文件写完并刷盘后替换；失败向上传播，调用者必须停止调度。"""
    encoded = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=f".{path.name}.", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        # 文件替换也需要目录刷盘；即使此步失败也不继续请求。
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write_checked(path: Path, payload: dict) -> None:
    """保存数据与内容摘要，检测未完整写入或意外编辑。"""
    write_atomic(path, {"sha256": content_hash(payload), "payload": payload})


def read_checked(path: Path) -> dict:
    """读取摘要包装的文件；损坏或格式不符时不猜测恢复。"""
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or set(document) != {"sha256", "payload"}:
        raise ValueError("Expected a checksummed JSON document.")
    if not isinstance(document["payload"], dict) or document["sha256"] != content_hash(document["payload"]):
        raise ValueError("JSON checksum mismatch; inspect the saved file before continuing.")
    return document["payload"]


@contextmanager
def run_lock(directory: Path):
    """一个目录同时只允许一个运行/评分进程；退出或崩溃后由系统释放锁。

    .lock 文件可以保留，不以文件是否存在判定占用；不自动删除锁文件。
    """
    with (directory / ".lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Run directory is already in use by another process.") from None
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
