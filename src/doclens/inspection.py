"""B/C 共享的有界查看运行器；每个外部请求独立记账。

B 使用 inspection-v1（固定定位，可选 OCR），C1 使用 adaptive-v1
（finish/crop 决策，最多一次裁剪）。二者共享冻结输入、预算、原子保存、
保守恢复和 A 初答；不同策略使用独立目录，仅 --execute 读取账号并调用模型。
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import time

from doclens.config import ModelConfig, load_config
from doclens.adaptive_policy import (ADAPTIVE_PROTOCOL, ADAPTIVE_SETTINGS, parse_decision, recorded_decision)
from doclens.models.client import DECIDE_PROMPT, decide_action
from doclens.ocr_selection import load_ocr_bundle, selection_payload, parse_selection, SELECTION_SETTINGS
from doclens.models.client import OCR_SELECT_PROMPT, select_ocr_candidates
from doclens.data.manifest import load_manifest, preflight, prepare_sample, validate_manifest
from doclens.models.client import LOCALIZE_PROMPT, REREAD_PROMPT, ModelRequestError, locate_region, reread_region
from doclens.runner import _configuration, _now, code_hash
from doclens.service import answer_question
from doclens.storage import content_hash, read_checked, run_lock, write_checked
from doclens.tools.crop import CROP_SETTINGS, LOCALIZATION_PROTOCOL, crop_region, parse_localization

PHASES = ("initial", "localize", "reread")
REREAD_ACCEPTANCE_POLICY = "reject_quote_only_v1"

STATUSES = {"not_run", "in_progress", "completed", "limited", "failed", "abstained", "needs_review"}


def configuration(config: ModelConfig, max_calls: int, ocr_bundle: dict | None = None, *, adaptive: bool = False) -> dict:
    """继承 A 的初答参数；额外提示词和工具参数进入恢复兼容性摘要。"""
    if adaptive and ocr_bundle is not None:
        raise ValueError("C1 does not support OCR candidate selection.")
    result = _configuration(config, max_calls)
    result["reread_acceptance_policy"] = REREAD_ACCEPTANCE_POLICY
    if adaptive:
        result.update(strategy="bounded_adaptive", decision_prompt_hash=content_hash(DECIDE_PROMPT),
                      decision_protocol=ADAPTIVE_PROTOCOL, adaptive_settings=dict(ADAPTIVE_SETTINGS),
                      reread_prompt_hash=content_hash(REREAD_PROMPT), crop_settings=dict(CROP_SETTINGS))
        return result
    result.update(strategy="fixed_inspection", localization_prompt_hash=content_hash(LOCALIZE_PROMPT),
                  reread_prompt_hash=content_hash(REREAD_PROMPT), crop_settings=dict(CROP_SETTINGS),
                  localization_protocol=LOCALIZATION_PROTOCOL)
    if ocr_bundle is not None:
        result.update(localization_source="ocr_candidates",
                      localization_prompt_hash=content_hash(OCR_SELECT_PROMPT),
                      localization_protocol="ocr_selected_ids_v1",
                      ocr_bundle_hash=content_hash(ocr_bundle), selection_settings=dict(SELECTION_SETTINGS),
                      ocr_preparation_seconds=sum(x["preparation_seconds"] for x in ocr_bundle.values()))
    return result


def _save(directory: Path, state: dict) -> None:
    state["updated_at"] = _now()
    write_checked(directory / "state.json", state)


def valid_answer(response: dict | None) -> bool:
    """UNKNOWN 是完整但拒答的响应；截断和空值不能替换已知答案。"""
    return bool(response and response.get("finish_reason") == "stop"
                and isinstance(response.get("answer"), str) and response["answer"].strip())


def accepted_reread(response: dict | None, config: dict) -> bool:
    """新运行拒绝仅含引号的重答；旧记录缺少策略字段时保持历史行为。

    只检查输出是否有内容，不验证事实。单字符、数字、数学符号、UNKNOWN
    仍可接受；不删除有效答案的引号，也不访问问题、图像或参考答案。
    """
    if not valid_answer(response):
        return False
    policy = config.get("reread_acceptance_policy")
    if policy is None:
        return True
    if policy != REREAD_ACCEPTANCE_POLICY:
        raise ValueError("Unsupported reread acceptance policy.")
    quotes = "\"'`‘’‚‛“”„‟«»‹›「」『』＂＇"
    return any(not ch.isspace() and ch not in quotes for ch in response["answer"])


def load_state(directory: Path) -> dict:
    """读取 B/C 账本并校验策略对应的阶段和终态；不猜测修复错误状态。"""
    s = read_checked(directory / "state.json")
    required = {"schema_version", "run_id", "manifest", "config", "config_hash", "code_hash",
                "created_at", "updated_at", "calls_reserved", "stop_reason", "records"}
    if set(s) != required or s["schema_version"] not in {"inspection-v1", "adaptive-v1"}:
        raise ValueError("Unsupported inspection state schema.")
    validate_manifest(s["manifest"])
    config = s["config"]
    adaptive = s["schema_version"] == "adaptive-v1"
    strategy = "bounded_adaptive" if adaptive else "fixed_inspection"
    phases = ("initial", "decide", "reread") if adaptive else PHASES
    if not isinstance(config, dict) or config.get("strategy") != strategy:
        raise ValueError("Invalid inspection configuration.")
    if adaptive and (config.get("decision_protocol") != ADAPTIVE_PROTOCOL
                     or config.get("adaptive_settings") != ADAPTIVE_SETTINGS
                     or "localization_source" in config):
        raise ValueError("Unsupported adaptive policy configuration.")
    if config.get("reread_acceptance_policy") not in {None, REREAD_ACCEPTANCE_POLICY}:
        raise ValueError("Unsupported reread acceptance policy.")
    budget = config.get("max_calls")
    if type(budget) is not int or budget < 0 or content_hash(config) != s["config_hash"]:
        raise ValueError("Invalid inspection configuration/budget.")
    ids = [item["sample_id"] for item in s["manifest"]["samples"]]
    if not isinstance(s["records"], dict) or set(ids) != set(s["records"]):
        raise ValueError("Inspection records differ from the manifest.")
    ocr_bundle = None
    if config.get("localization_source") == "ocr_candidates":
        ocr_bundle = read_checked(directory / "ocr-inputs.json")
        if content_hash(ocr_bundle) != config.get("ocr_bundle_hash") or set(ocr_bundle) != set(ids):
            raise ValueError("OCR snapshot differs from the recorded configuration.")
    call_ids = []
    for sid, record in s["records"].items():
        if not isinstance(record, dict) or not {"status", "answer", "finish_reason", "calls", "tools", "reason"}.issubset(record):
            raise ValueError("Incomplete inspection record.")
        if record["status"] not in STATUSES or not isinstance(record["calls"], list) or not isinstance(record["tools"], list):
            raise ValueError("Invalid inspection status/trace.")
        if record["answer"] is not None and not isinstance(record["answer"], str):
            raise ValueError("Invalid saved answer.")
        calls = record["calls"]
        if any(not isinstance(c, dict) for c in calls):
            raise ValueError("Invalid call record.")
        if len(calls) > 3 or [c.get("phase") for c in calls] != list(phases[:len(calls)]):
            raise ValueError("Invalid inspection phase order.")
        if (record["status"] == "not_run") != (len(calls) == 0):
            raise ValueError("Missing or unexpected call reservation.")
        tools = record["tools"]
        if len(tools) > 1 or any(not isinstance(t, dict) or t.get("tool") != "crop"
                                or t.get("status") not in {"in_progress", "completed", "failed", "interrupted"}
                                for t in tools):
            raise ValueError("Invalid fixed-inspection tool trace.")
        if tools and len(calls) < 2:
            raise ValueError("Crop requires a saved localization call.")
        if len(calls) == 3 and (not tools or tools[0]["status"] != "completed"):
            raise ValueError("Reread requires a completed crop.")
        if ocr_bundle is not None and tools:
            selected, region = parse_selection(calls[1]["response"]["answer"], ocr_bundle[sid])
            if region is None or tools[0].get("selected_ids") != selected or tools[0].get("bbox") != region.as_list():
                raise ValueError("Crop trace differs from the saved OCR selection.")
        for call in calls:
            if not {"call_id", "phase", "status", "response", "at"}.issubset(call):
                raise ValueError("Incomplete call record.")
            if call["status"] not in {"in_progress", "returned", "failed", "needs_review"}:
                raise ValueError("Invalid call status.")
            if call["status"] == "returned":
                response = call["response"]
                if not isinstance(response, dict) or not {"answer", "finish_reason", "usage"}.issubset(response):
                    raise ValueError("Missing saved response.")
                if response["answer"] is not None and not isinstance(response["answer"], str):
                    raise ValueError("Invalid response text.")
            elif call["response"] is not None:
                raise ValueError("Unexpected response for an unfinished/failed call.")
            if not isinstance(call["call_id"], str):
                raise ValueError("Invalid call ID.")
            call_ids.append(call["call_id"])
        if any(c["status"] != "returned" for c in calls[:-1]):
            raise ValueError("Cannot advance past an unresolved/failed request.")
        # 最终输出必须来自完整持久化的回答阶段；定位/决策 JSON 不能被误当答案。
        usable = [c["response"] for c in calls if (c["phase"] == "initial" and valid_answer(c["response"]))
                  or (c["phase"] == "reread" and accepted_reread(c["response"], config))]
        expected = usable[-1] if usable else None
        if (record["answer"], record["finish_reason"]) != ((expected["answer"], "stop") if expected else (None, None)):
            raise ValueError("Final answer does not match the last valid saved response.")
        if adaptive:
            # 所有工具动作必须能追溯至已保存且完整的 crop 决策；finish 不允许附带工具。
            decision = recorded_decision(record)
            if len(calls) >= 2 and not valid_answer(calls[0]["response"]):
                raise ValueError("Adaptive decision requires a complete initial answer.")
            if tools and (decision is None or decision.action != "crop"
                          or tools[0].get("bbox") != decision.region.as_list()):
                raise ValueError("Crop trace differs from the saved adaptive decision.")
            finished = (decision is not None and decision.action == "finish"
                        and len(calls) == 2 and not tools)
            reread = (decision is not None and decision.action == "crop"
                      and len(calls) == 3 and accepted_reread(calls[-1]["response"], config))
            if record["status"] in {"completed", "abstained"}:
                reason = "model_finish" if finished else "reread_completed"
                if not (finished or reread) or record["reason"] != reason:
                    raise ValueError("Adaptive completion does not match its action/answer.")
        elif record["status"] in {"completed", "abstained"} and (len(calls) != 3 or not accepted_reread(calls[-1]["response"], config)):
            raise ValueError("Incomplete inspection cannot be completed.")
        if record["status"] == "limited" and expected is None:
            raise ValueError("Limited inspection requires a retained complete answer.")
        if record["status"] in {"failed", "needs_review"} and expected is not None:
            raise ValueError("Known complete answers must be retained as limited results.")
        if record["status"] in {"completed", "abstained"}:
            abstained = record["answer"].strip().upper() == "UNKNOWN"
            if abstained != (record["status"] == "abstained"):
                raise ValueError("Answer and abstention status disagree.")
        if record["status"] != "in_progress" and any(c["status"] == "in_progress" for c in calls):
            raise ValueError("Unfinished call cannot belong to a terminal sample.")
    if type(s["calls_reserved"]) is not int or s["calls_reserved"] != len(call_ids) or len(call_ids) > budget:
        raise ValueError("Inspection call ledger is inconsistent.")
    if sorted(call_ids) != sorted(f"{s['run_id']}:{i}" for i in range(1, len(call_ids) + 1)):
        raise ValueError("Inspection call IDs are inconsistent.")
    return s


class StopInspection(Exception):
    """已知的流程终止原因；不捕获存储错误或进程中断。"""

    def __init__(self, reason: str, *, halt: bool = False, unknown: bool = False):
        self.reason, self.halt, self.unknown = reason, halt, unknown


def _call(state: dict, record: dict, directory: Path, phase: str, request):
    """先原子持久化预留，再请求；响应和最后有效答案一并保存。"""
    if state["calls_reserved"] >= state["config"]["max_calls"]:
        raise StopInspection("call_budget_exhausted")
    state["calls_reserved"] += 1
    call = {"call_id": f"{state['run_id']}:{state['calls_reserved']}", "phase": phase,
            "status": "in_progress", "response": None, "at": _now()}
    record["calls"].append(call)
    record["status"] = "in_progress"
    _save(directory, state)
    started = time.perf_counter()
    failure = None
    try:
        response = request().to_dict()
    except ModelRequestError as exc:
        call.update(status="needs_review" if exc.outcome_unknown else "failed", http_status=exc.status_code)
        failure = StopInspection("connection_unknown" if exc.outcome_unknown else "api_error",
                                 halt=exc.outcome_unknown or exc.status_code in {401, 403, 429},
                                 unknown=exc.outcome_unknown)
    else:
        call.update(status="returned", response=response)
        if ((phase == "initial" and valid_answer(response))
                or (phase == "reread" and accepted_reread(response, state["config"]))):
            record.update(answer=response["answer"], finish_reason="stop")
    call["elapsed_seconds"] = round(time.perf_counter() - started, 6)
    _save(directory, state)  # 写失败即退出，不能继续下一次外部请求。
    if failure:
        raise failure
    return response


def run_batch(manifest: dict, image_root: Path, directory: Path, config: ModelConfig,
              max_calls: int, *, resume: bool = False, ocr_directory: Path | None = None,
              adaptive: bool = False) -> dict:
    """每题最多三次模型调用、一次裁剪；无自动重试，不读取标准答案。

    adaptive=True 使用 C1：初答后决定 finish 或 crop；最多一次裁剪，
    决策前为可能的重读预留额度；finish 不改写初答，也不证明其正确。
    可选 ocr_directory 切换 B 定位来源：加载冻结候选、选择编号、合并框；
    不在计费运行中重做 OCR。无合适候选或选择无效时保留初答并记 limited。
    任何中断中的题在恢复时整体终止，跳过剩余阶段。已知完整初答仍可
    作为 limited 输出；不明请求另以调用级 needs_review 标识并保留额度。
    """
    if adaptive and ocr_directory is not None:
        raise ValueError("C1 does not support --ocr-dir.")
    preflight(manifest, image_root)
    ocr_bundle = load_ocr_bundle(ocr_directory, manifest) if ocr_directory is not None else None
    cfg, revision = configuration(config, max_calls, ocr_bundle, adaptive=adaptive), code_hash()
    directory.mkdir(parents=True, exist_ok=True)
    with run_lock(directory):
        if resume:
            s = load_state(directory)
            if s["manifest"] != manifest or s["config"] != cfg or s["code_hash"] != revision:
                raise ValueError("Manifest/configuration/code changed; do not resume this run.")
            for record in s["records"].values():
                if record["status"] == "in_progress":
                    for call in record["calls"]:
                        if call["status"] == "in_progress":
                            call["status"] = "needs_review"
                    for tool in record["tools"]:
                        if tool["status"] == "in_progress":
                            tool["status"] = "interrupted"
                    record.update(status="limited" if record["answer"] is not None else "needs_review",
                                  reason="interrupted_inspection")
            _save(directory, s)
        else:
            if any(p.name != ".lock" for p in directory.iterdir()):
                raise ValueError("Run directory is not empty; use --resume or a new directory.")
            if ocr_bundle is not None:
                write_checked(directory / "ocr-inputs.json", ocr_bundle)
            s = {"schema_version": "adaptive-v1" if adaptive else "inspection-v1", "run_id": directory.name, "manifest": manifest,
                 "config": cfg, "config_hash": content_hash(cfg), "code_hash": revision, "created_at": _now(),
                 "calls_reserved": 0, "stop_reason": None,
                 "records": {x["sample_id"]: {"status": "not_run", "answer": None, "finish_reason": None,
                             "calls": [], "tools": [], "reason": None} for x in manifest["samples"]}}
            _save(directory, s)
        s["stop_reason"] = "finished"
        for item in manifest["samples"]:
            record = s["records"][item["sample_id"]]
            if record["status"] != "not_run":
                continue
            if s["calls_reserved"] >= max_calls:
                s["stop_reason"] = "call_budget_exhausted"
                break
            started = time.perf_counter()
            prepared = prepare_sample(item, image_root)
            halt = False
            try:
                initial = _call(s, record, directory, "initial", lambda: answer_question(prepared, config))
                if not valid_answer(initial):
                    raise StopInspection("invalid_initial_response")
                # 定位和查看必须有完整的两次额度，避免花费定位后无法读取工具结果。
                if max_calls - s["calls_reserved"] < 2:
                    raise StopInspection("insufficient_inspection_budget", halt=True)
                selected = None
                if adaptive:
                    location = _call(s, record, directory, "decide",
                                     lambda: decide_action(prepared, initial["answer"], config))
                elif ocr_bundle is None:
                    location = _call(s, record, directory, "localize", lambda: locate_region(prepared, config))
                else:
                    entry = ocr_bundle[item["sample_id"]]
                    try:
                        payload = selection_payload(prepared.question, entry)
                    except ValueError as exc:
                        raise StopInspection(str(exc)) from None
                    location = _call(s, record, directory, "localize",
                                     lambda: select_ocr_candidates(prepared, payload, config))
                if not valid_answer(location):
                    raise StopInspection("invalid_decision_response" if adaptive else "invalid_localization_response")
                try:
                    if adaptive:
                        decision = parse_decision(location["answer"])
                        region = decision.region
                    elif ocr_bundle is None:
                        region = parse_localization(location["answer"])
                    else:
                        selected, region = parse_selection(location["answer"], entry)
                except ValueError:
                    raise StopInspection("invalid_decision" if adaptive else
                                         "invalid_selection" if ocr_bundle is not None else "invalid_region") from None
                if adaptive and decision.action == "finish":
                    record.update(status="abstained" if initial["answer"].strip().upper() == "UNKNOWN" else "completed",
                                  reason="model_finish", elapsed_seconds=round(time.perf_counter() - started, 6))
                    _save(directory, s)
                    continue
                if region is None:
                    raise StopInspection("no_suitable_candidates")
                tool = {"tool": "crop", "status": "in_progress", "bbox": region.as_list(), "at": _now()}
                if selected is not None:
                    tool["selected_ids"] = selected
                record["tools"].append(tool)
                _save(directory, s)
                tool_started = time.perf_counter()
                try:
                    crop, trace = crop_region(prepared, region)
                except (ValueError, OSError):
                    tool.update(status="failed", elapsed_seconds=round(time.perf_counter() - tool_started, 6))
                    raise StopInspection("crop_failed") from None
                tool.update(trace, status="completed")
                _save(directory, s)
                final = _call(s, record, directory, "reread", lambda: reread_region(prepared, crop, config))
                if not valid_answer(final):
                    raise StopInspection("invalid_reread_response")
                if not accepted_reread(final, s["config"]):
                    raise StopInspection("quote_only_reread_response")
                record["status"] = "abstained" if final["answer"].strip().upper() == "UNKNOWN" else "completed"
                if adaptive:
                    record["reason"] = "reread_completed"
            except StopInspection as exc:
                record.update(status="limited" if record["answer"] is not None else
                              ("needs_review" if exc.unknown else "failed"), reason=exc.reason)
                halt = exc.halt
                if halt:
                    s["stop_reason"] = exc.reason
            record["elapsed_seconds"] = round(time.perf_counter() - started, 6)
            _save(directory, s)
            if halt:
                break
        _save(directory, s)
        return summarize(s)


def summarize(state: dict) -> dict:
    """汇总所有阶段用量；缺失用量与不明请求不算作零成本。"""
    records = list(state["records"].values())
    calls = [call for r in records for call in r["calls"]]
    totals = dict.fromkeys(("prompt_tokens", "completion_tokens", "total_tokens"), 0)
    unknown = 0
    for call in calls:
        usage = (call["response"] or {}).get("usage")
        if not isinstance(usage, dict) or any(type(usage.get(k)) is not int or usage[k] < 0 for k in totals):
            unknown += 1
        else:
            for key in totals:
                totals[key] += usage[key]
    observed = [r["elapsed_seconds"] for r in records if "elapsed_seconds" in r]
    tools = [t for r in records for t in r["tools"]]
    result = {"run_id": state["run_id"], "sample_count": len(records), "calls_reserved": len(calls),
            "max_calls": state["config"]["max_calls"],
            "status_counts": dict(Counter("needs_review" if r["status"] == "in_progress" else r["status"] for r in records)),
            "phase_call_counts": dict(Counter(c["phase"] for c in calls)),
            "unresolved_calls": sum(c["status"] in {"in_progress", "needs_review"} for c in calls),
            "tool_attempts": len(tools), "tool_completed": sum(t["status"] == "completed" for t in tools),
            "known_token_subtotal": totals, "calls_with_unknown_usage": unknown,
            "observed_sample_latency_seconds": {"observed_count": len(observed),
                "mean": sum(observed) / len(observed) if observed else None, "max": max(observed) if observed else None},
            "monetary_cost": None, "stop_reason": state["stop_reason"]}
    if state["config"]["strategy"] == "bounded_adaptive":
        decisions = [recorded_decision(record) for record in records]
        result.update(strategy="bounded_adaptive",
                      decision_action_counts=dict(Counter(d.action for d in decisions if d is not None)),
                      samples_without_valid_decision=sum(d is None for d in decisions),
                      fallback_reason_counts=dict(Counter(r["reason"] for r in records
                                                          if r["status"] in {"limited", "failed", "needs_review"})))
    if state["config"].get("localization_source") == "ocr_candidates":
        result.update(localization_source="ocr_candidates", ocr_bundle_hash=state["config"]["ocr_bundle_hash"],
                      ocr_preparation_seconds=state["config"]["ocr_preparation_seconds"],
                      fallback_reason_counts=dict(Counter(r["reason"] for r in records if r["reason"])))
    return result


def main(argv: list[str] | None = None, *, adaptive: bool = False) -> int:
    parser = argparse.ArgumentParser(description="C1 bounded finish/crop experiments" if adaptive else __doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Preflight by default; --execute makes billable requests")
    run.add_argument("--manifest", type=Path, required=True)
    run.add_argument("--image-root", type=Path, required=True)
    run.add_argument("--run-dir", type=Path, required=True)
    run.add_argument("--max-calls", type=int, required=True)
    run.add_argument("--execute", action="store_true")
    run.add_argument("--resume", action="store_true")
    run.add_argument("--ocr-dir", type=Path, help="Use verified precomputed OCR candidates instead of model bbox")
    score = commands.add_parser("score", help="Offline scoring and optional paired A comparison")
    score.add_argument("--run-dir", type=Path, required=True)
    score.add_argument("--annotations", type=Path, required=True)
    score.add_argument("--baseline-run", type=Path)
    args = parser.parse_args(argv)
    if adaptive and args.command == "run" and args.ocr_dir is not None:
        parser.error("C1 does not support --ocr-dir.")
    try:
        if args.command == "score":
            from doclens.evaluation.inspection import score_run
            result = score_run(args.run_dir, args.annotations, args.baseline_run,
                               expected_strategy="bounded_adaptive" if adaptive else "fixed_inspection")
        else:
            manifest = load_manifest(args.manifest)
            if args.max_calls < 0:
                raise ValueError("max_calls must be nonnegative.")
            preflight(manifest, args.image_root)
            bundle = load_ocr_bundle(args.ocr_dir, manifest) if args.ocr_dir is not None else None
            if args.execute:
                result = run_batch(manifest, args.image_root, args.run_dir, load_config(), args.max_calls, resume=args.resume, ocr_directory=args.ocr_dir, adaptive=adaptive)
            else:
                result = {"mode": "preflight", "strategy": "bounded_adaptive" if adaptive else "fixed_inspection", "sample_count": len(manifest["samples"]),
                          "normal_path_calls": 3 * len(manifest["samples"]), "max_calls": args.max_calls, "api_calls": 0,
                          "note": "Account and saved-run compatibility are checked only during execution."}
                if adaptive:
                    result.pop("normal_path_calls")
                    result.update(all_finish_calls=2 * len(manifest["samples"]),
                                  all_crop_calls=3 * len(manifest["samples"]),
                                  decision_protocol=ADAPTIVE_PROTOCOL,
                                  budget_policy="Reserve decision plus reread capacity after each initial answer.")
                if bundle is not None:
                    result["localization_source"] = "ocr_candidates"
                    result["ocr_bundle_hash"] = content_hash(bundle)
                    result["candidate_counts"] = {sid: len(e["candidates"]) for sid, e in bundle.items()}
                    result["selection_inputs"] = {}
                    for item in manifest["samples"]:
                        sid = item["sample_id"]
                        try:
                            payload = selection_payload(item["question"], bundle[sid])
                        except ValueError as exc:
                            result["selection_inputs"][sid] = {"fallback_reason": str(exc)}
                        else:
                            result["selection_inputs"][sid] = {"payload_characters": len(payload)}
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        parser.exit(130, "Interrupted. Resume will not resend unfinished calls.\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
