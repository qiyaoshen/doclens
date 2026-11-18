"""小规模顺序基线实验：冻结清单、预检、执行/恢复和离线评分。

CLI run 默认只预检；只有 --execute 才加载账号并发起付费请求。
运行中不加载标准答案。state.json 是权威记录，预测与报告可离线重建。
"""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import time

from doclens.config import ModelConfig, PROJECT_ROOT, load_config
from doclens.data.docvqa import load_references
from doclens.data.manifest import file_hash, freeze_manifest, load_manifest, preflight, prepare_sample, validate_manifest
from doclens.evaluation.report import Prediction, evaluate_run, prediction_state
from doclens.models.client import ModelRequestError, PROMPT
from doclens.service import answer_question
from doclens.storage import content_hash, read_checked, run_lock, write_atomic, write_checked


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def code_hash() -> str:
    """包括未提交的源码及锁文件，防止同一运行在代码变化后静默续跑。"""
    paths = sorted((PROJECT_ROOT / "src/doclens").rglob("*.py"))
    paths += [PROJECT_ROOT / "pyproject.toml", PROJECT_ROOT / "uv.lock"]
    return content_hash({str(path.relative_to(PROJECT_ROOT)): file_hash(path) for path in paths})


def _configuration(config: ModelConfig, max_calls: int) -> dict:
    """显式白名单，无 API key；调用上限是请求次数上限，不是金额上限。"""
    if type(max_calls) is not int or max_calls < 0:
        raise ValueError("max_calls must be a nonnegative integer.")
    if not config.model.strip():
        raise ValueError("Model must not be blank.")
    return {"strategy": "single_pass", "base_url": config.base_url, "model": config.model,
            "max_calls": max_calls, "prompt_hash": content_hash(PROMPT),
            "settings": {"thinking": "disabled", "max_tokens": 256, "detail": "high", "max_retries": 0, "timeout": 60.0},
            "python_version": platform.python_version()}


def _save(directory: Path, state: dict) -> None:
    state["updated_at"] = _now()
    write_checked(directory / "state.json", state)


def _transition(record: dict, status: str) -> None:
    record["status"] = status
    record["events"].append({"status": status, "at": _now()})


def load_state(directory: Path) -> dict:
    """拒绝损坏账本；累计已预留调用数必须与逐题记录相符。"""
    state = read_checked(directory / "state.json")
    required = {"schema_version", "run_id", "manifest", "config", "config_hash", "code_hash",
                "created_at", "updated_at", "calls_reserved", "stop_reason", "records"}
    if set(state) != required or state.get("schema_version") != "run-v1":
        raise ValueError("Unsupported run state schema.")
    if not isinstance(state["manifest"], dict) or not isinstance(state["config"], dict):
        raise ValueError("Invalid manifest/configuration in run state.")
    budget = state["config"].get("max_calls")
    if type(budget) is not int or budget < 0:
        raise ValueError("Invalid saved call budget.")
    validate_manifest(state["manifest"])
    records = state["records"]
    if not isinstance(records, dict) or set(records) != {item["sample_id"] for item in state["manifest"]["samples"]}:
        raise ValueError("Run records do not match the manifest.")
    for record in records.values():
        if not isinstance(record, dict) or record.get("status") not in (
            "not_run", "in_progress", "completed", "failed", "abstained", "needs_review"
        ) or type(record.get("call_reserved")) is not bool or not isinstance(record.get("events"), list):
            raise ValueError("Invalid sample state.")
        if not {"answer", "finish_reason", "response"}.issubset(record):
            raise ValueError("Incomplete sample record.")
        if record["response"] is not None and not isinstance(record["response"], dict):
            raise ValueError("Invalid saved model response.")
        Prediction("validate", record["answer"], record["finish_reason"],
                   "needs_review" if record["status"] == "in_progress" else record["status"])
        if record["status"] == "not_run" and record["call_reserved"]:
            raise ValueError("Invalid not_run reservation.")
        if record["status"] != "not_run" and not record["call_reserved"]:
            raise ValueError("Missing call reservation.")
    if type(state.get("calls_reserved")) is not int or state["calls_reserved"] != sum(record["call_reserved"] for record in records.values()):
        raise ValueError("Call ledger is inconsistent.")
    if state["config_hash"] != content_hash(state["config"]) or state["calls_reserved"] > state["config"]["max_calls"]:
        raise ValueError("Run configuration or budget is inconsistent.")
    return state


def run_batch(manifest: dict, image_root: Path, directory: Path, config: ModelConfig,
              max_calls: int, *, resume: bool = False) -> dict:
    """运行每题最多一次；所有终态跳过，未知请求保留预留额度且不重发。

    API 错误不重试。认证、限流、连接不明停止调度；持久化失败直接抛错。
    KeyboardInterrupt/其他非预期异常保留 in_progress，恢复时转 needs_review。
    """
    preflight(manifest, image_root)
    configuration = _configuration(config, max_calls)
    revision = code_hash()
    directory.mkdir(parents=True, exist_ok=True)
    with run_lock(directory):
        state_path = directory / "state.json"
        if resume:
            if not state_path.exists():
                raise ValueError("No saved state to resume.")
            state = load_state(directory)
            if state["manifest"] != manifest or state["config"] != configuration or state["code_hash"] != revision:
                raise ValueError("Manifest/configuration/code changed; do not resume this run.")
            for record in state["records"].values():
                if record["status"] == "in_progress":
                    _transition(record, "needs_review")
                    record["error_code"] = "interrupted_unknown_outcome"
            # 恢复后的不明状态必须先保存，再考虑下一道尚未运行的题。
            _save(directory, state)
        else:
            if any(path.name != ".lock" for path in directory.iterdir()):
                raise ValueError("Run directory is not empty; use --resume or a new directory.")
            state = {"schema_version": "run-v1", "run_id": directory.name, "manifest": manifest,
                     "config": configuration, "config_hash": content_hash(configuration), "code_hash": revision,
                     "created_at": _now(), "calls_reserved": 0, "stop_reason": None,
                     "records": {item["sample_id"]: {"status": "not_run", "call_reserved": False,
                         "answer": None, "finish_reason": None, "response": None, "events": []}
                         for item in manifest["samples"]}}
            _save(directory, state)
        state["stop_reason"] = "finished"
        for item in manifest["samples"]:
            record = state["records"][item["sample_id"]]
            if record["status"] != "not_run":
                continue
            if state["calls_reserved"] >= max_calls:
                state["stop_reason"] = "call_budget_exhausted"
                break
            started = time.perf_counter()
            prepared = prepare_sample(item, image_root)
            state["calls_reserved"] += 1
            record["call_reserved"] = True
            record["call_id"] = f"{state['run_id']}:{state['calls_reserved']}"
            _transition(record, "in_progress")
            _save(directory, state)  # 必须早于付费调用；失败时不会进入 answer_question。
            halt = False
            try:
                result = answer_question(prepared, config)
            except ModelRequestError as exc:
                record["error_code"] = "connection_unknown" if exc.outcome_unknown else "api_error"
                record["http_status"] = exc.status_code
                _transition(record, "needs_review" if exc.outcome_unknown else "failed")
                halt = exc.outcome_unknown or exc.status_code in {401, 403, 429}
                if halt:
                    state["stop_reason"] = record["error_code"]
            else:
                record["answer"] = result.answer
                record["finish_reason"] = result.finish_reason
                record["response"] = result.to_dict()
                _transition(record, prediction_state(Prediction(item["sample_id"], result.answer, result.finish_reason)))
            record["elapsed_seconds"] = round(time.perf_counter() - started, 3)
            _save(directory, state)  # 写入失败时立刻退出，禁止调用下一题。
            if halt:
                break
        _save(directory, state)
        return summarize(state)


def summarize(state: dict) -> dict:
    """已知 token 小计与未知用量分开；预留次数不冒充服务端确认计费次数。"""
    records = state["records"]
    totals = {key: 0 for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
    unknown = 0
    for record in records.values():
        if not record["call_reserved"]:
            continue
        usage = (record.get("response") or {}).get("usage")
        if not isinstance(usage, dict) or any(type(usage.get(key)) is not int or usage[key] < 0 for key in totals):
            unknown += 1
        else:
            for key in totals:
                totals[key] += usage[key]
    states = {}
    for record in records.values():
        label = "needs_review" if record["status"] == "in_progress" else record["status"]
        states[label] = states.get(label, 0) + 1
    observed = [record["elapsed_seconds"] for record in records.values() if "elapsed_seconds" in record]
    latency = {"observed_count": len(observed),
               "mean": sum(observed) / len(observed) if observed else None,
               "max": max(observed) if observed else None}
    return {"run_id": state["run_id"], "sample_count": len(records), "calls_reserved": state["calls_reserved"],
            "max_calls": state["config"]["max_calls"], "status_counts": states,
            "known_token_subtotal": totals, "calls_with_unknown_usage": unknown,
            "observed_sample_latency_seconds": latency,
            "monetary_cost": None, "stop_reason": state["stop_reason"]}


def score_run(directory: Path, annotations: Path) -> dict:
    """只对冻结清单评分，重建派生文件；无需图片或模型配置，预算耗尽也可执行。"""
    with run_lock(directory):
        state = load_state(directory)
        if file_hash(annotations) != state["manifest"]["annotation_sha256"]:
            raise ValueError("Reference annotation hash differs from the frozen manifest.")
        reference_map = {record.sample_id: record for record in load_references(annotations)}
        identifiers = [item["sample_id"] for item in state["manifest"]["samples"]]
        if any(identifier not in reference_map for identifier in identifiers):
            raise ValueError("Missing references for manifest samples.")
        predictions = []
        for identifier in identifiers:
            record = state["records"][identifier]
            status = "needs_review" if record["status"] == "in_progress" else record["status"]
            predictions.append(Prediction(identifier, record["answer"], record["finish_reason"], status))
        report = evaluate_run([reference_map[identifier] for identifier in identifiers], predictions)
        report["metric_policy"]["denominator"] = "all_frozen_manifest_samples"
        report["manifest_hash"] = content_hash(state["manifest"])
        report["execution"] = summarize(state)
        write_atomic(directory / "predictions.json", [asdict(prediction) for prediction in predictions])
        write_atomic(directory / "report.json", report)
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze", help="Freeze explicit sample IDs; local only")
    freeze.add_argument("--annotations", type=Path, required=True)
    freeze.add_argument("--image-root", type=Path, required=True)
    freeze.add_argument("--sample-ids", nargs="+", required=True)
    freeze.add_argument("--output", type=Path, required=True)
    run = commands.add_parser("run", help="Preflight by default; --execute makes billable calls")
    run.add_argument("--manifest", type=Path, required=True)
    run.add_argument("--image-root", type=Path, required=True)
    run.add_argument("--run-dir", type=Path, required=True)
    run.add_argument("--max-calls", type=int, required=True)
    run.add_argument("--execute", action="store_true")
    run.add_argument("--resume", action="store_true")
    score = commands.add_parser("score", help="Rebuild predictions and report without model calls")
    score.add_argument("--run-dir", type=Path, required=True)
    score.add_argument("--annotations", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "freeze":
            manifest = freeze_manifest(args.annotations, args.image_root, args.sample_ids, args.output)
            result = {"manifest": str(args.output), "sample_count": len(manifest["samples"]), "api_calls": 0}
        elif args.command == "score":
            result = score_run(args.run_dir, args.annotations)
        else:
            manifest = load_manifest(args.manifest)
            if args.max_calls < 0:
                raise ValueError("max_calls must be nonnegative.")
            preflight(manifest, args.image_root)
            if not args.execute:
                result = {"mode": "preflight", "sample_count": len(manifest["samples"]),
                          "max_calls": args.max_calls, "api_calls": 0,
                          "note": "Inputs checked only; account and saved-run compatibility are checked during execution."}
            else:
                result = run_batch(manifest, args.image_root, args.run_dir, load_config(), args.max_calls, resume=args.resume)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        parser.exit(130, "Interrupted. Resume marks unfinished calls needs_review; it does not resend them.\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
