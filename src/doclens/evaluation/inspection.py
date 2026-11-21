"""B/C 查看策略的离线评分与配对报告；不加载图片、配置或请求模型。"""

from dataclasses import asdict
from pathlib import Path

from doclens.data.docvqa import load_references
from doclens.adaptive_policy import recorded_decision
from doclens.data.manifest import file_hash
from doclens.evaluation.report import Prediction, evaluate_run
from doclens.inspection import load_state, summarize, valid_answer
from doclens.runner import load_state as load_baseline, summarize as summarize_baseline
from doclens.storage import content_hash, run_lock, write_atomic


def transitions(before: dict, after: dict, eligible: set[str]) -> dict:
    """以冻结 EM 判定变化，返回分子、分母和零分母时的 None。"""
    left = {x["sample_id"]: x for x in before["samples"]}
    right = {x["sample_id"]: x for x in after["samples"]}
    correct = [sid for sid in left if sid in eligible and left[sid]["exact_match"] == 1]
    wrong = [sid for sid in left if sid in eligible and left[sid]["exact_match"] == 0]
    corrected = [sid for sid in wrong if right[sid]["exact_match"] == 1]
    regressed = [sid for sid in correct if right[sid]["exact_match"] == 0]
    return {"eligible_count": len(eligible), "excluded_no_complete_initial": len(left) - len(eligible),
            "corrections": {"numerator": len(corrected), "denominator": len(wrong),
                            "rate": len(corrected) / len(wrong) if wrong else None, "sample_ids": corrected},
            "regressions": {"numerator": len(regressed), "denominator": len(correct),
                            "rate": len(regressed) / len(correct) if correct else None, "sample_ids": regressed}}


def score_run(directory: Path, annotations: Path, baseline_directory: Path | None = None,
              *, expected_strategy: str | None = None) -> dict:
    """完整清单作分母；limited 保留完整已知答案的分数，另报执行状态。

    定位、重答产生的未知请求仍计入用量未知项，不抹掉已持久化的初答。
    即使当前源码已更新，也可评分历史状态；恢复仍需源码完全相同。
    """
    with run_lock(directory):
        state = load_state(directory)
        strategy = state["config"]["strategy"]
        if expected_strategy is not None and strategy != expected_strategy:
            raise ValueError("Run strategy differs from the selected CLI; use its matching entry point.")
        adaptive = strategy == "bounded_adaptive"
        manifest = state["manifest"]
        if file_hash(annotations) != manifest["annotation_sha256"]:
            raise ValueError("Reference annotation hash differs from the frozen manifest.")
        reference_map = {r.sample_id: r for r in load_references(annotations)}
        ids = [x["sample_id"] for x in manifest["samples"]]
        if not set(ids).issubset(reference_map):
            raise ValueError("Missing reference IDs.")
        refs = [reference_map[sid] for sid in ids]
        final, initial, usable_initial = [], [], set()
        for sid in ids:
            record = state["records"][sid]
            response = record["calls"][0]["response"] if record["calls"] else None
            if valid_answer(response):
                usable_initial.add(sid)
            initial.append(Prediction(sid, response.get("answer") if response else None,
                                      response.get("finish_reason") if response else None,
                                      "completed" if response else "not_run"))
            # 状态完整性已由 load_state 校验；只能给持久化的完整回答计分。
            status = "completed" if record["answer"] is not None else (
                "needs_review" if record["status"] == "in_progress" else record["status"])
            final.append(Prediction(sid, record["answer"], record["finish_reason"], status))
        report = evaluate_run(refs, final)
        first = evaluate_run(refs, initial)
        report["schema_version"] = "adaptive-report-v1" if adaptive else "inspection-report-v1"
        report["metric_policy"].update(denominator="all_frozen_manifest_samples",
                                      limited="score_last_complete_persisted_answer; execution_status_reported_separately")
        report["manifest_hash"] = content_hash(manifest)
        report["execution"] = summarize(state)
        report["initial"] = first
        report["initial_to_final"] = transitions(first, report, usable_initial)
        for row in report["samples"]:
            record = state["records"][row["sample_id"]]
            row.update(execution_status="needs_review" if record["status"] == "in_progress" else record["status"],
                       reason=record["reason"])
        if adaptive:
            # 动作只来自推理轨迹；参考答案仅在这里用于事后分组分析，不反馈给决策。
            for row in report["samples"]:
                decision = recorded_decision(state["records"][row["sample_id"]])
                row["decision_action"] = decision.action if decision else None
            report["action_groups"] = {}
            for action in ("finish", "crop", None):
                group = [row for row in report["samples"] if row["decision_action"] == action]
                group_ids = {row["sample_id"] for row in group}
                report["action_groups"][action or "no_valid_decision"] = {
                    "sample_count": len(group),
                    "anls": sum(row["anls"] for row in group) / len(group) if group else None,
                    "exact_match": sum(row["exact_match"] for row in group) / len(group) if group else None,
                    "initial_to_final": transitions(
                        {"samples": [row for row in first["samples"] if row["sample_id"] in group_ids]},
                        {"samples": group}, usable_initial & group_ids)}
        if baseline_directory is not None:
            if baseline_directory.resolve() == directory.resolve():
                raise ValueError("Baseline and inspection directories must differ.")
            with run_lock(baseline_directory):
                baseline = load_baseline(baseline_directory)
            if baseline["manifest"] != manifest:
                raise ValueError("Paired comparison requires identical frozen inputs and order.")
            shared = ("base_url", "model", "prompt_hash", "settings", "python_version")
            if any(baseline["config"][key] != state["config"][key] for key in shared):
                raise ValueError("Baseline initial-answer configuration differs.")
            predictions = [Prediction(sid, baseline["records"][sid]["answer"],
                                      baseline["records"][sid]["finish_reason"],
                                      "needs_review" if baseline["records"][sid]["status"] == "in_progress"
                                      else baseline["records"][sid]["status"]) for sid in ids]
            a_report = evaluate_run(refs, predictions)
            paired = transitions(a_report, report, set(ids))
            paired.update(baseline_run_id=baseline["run_id"], baseline_anls=a_report["anls"],
                          baseline_exact_match=a_report["exact_match"],
                          anls_delta=report["anls"] - a_report["anls"],
                          exact_match_delta=report["exact_match"] - a_report["exact_match"],
                          baseline_execution=summarize_baseline(baseline),
                          baseline_code_hash=baseline["code_hash"], inspection_code_hash=state["code_hash"],
                          note="Independent runs; A answers are not B initial answers. Missing/failed A answers score zero.")
            paired["samples"] = [{"sample_id": a["sample_id"], "a_anls": a["anls"], "b_anls": b["anls"],
                                  "a_exact_match": a["exact_match"], "b_exact_match": b["exact_match"]}
                                 for a, b in zip(a_report["samples"], report["samples"])]
            if adaptive:
                paired["note"] = "Independent runs; A answers are not C initial answers. Missing/failed A answers score zero."
                paired["adaptive_code_hash"] = paired.pop("inspection_code_hash")
                for row in paired["samples"]:
                    row["c_anls"] = row.pop("b_anls")
                    row["c_exact_match"] = row.pop("b_exact_match")
            report["paired_baseline"] = paired
        # 派生文件仍可重建；state 才是权威记录，不能仅凭旧 report 判断当前状态。
        write_atomic(directory / "predictions.json", [dict(asdict(p), execution_status=r["execution_status"])
                                                     for p, r in zip(final, report["samples"])])
        write_atomic(directory / "report.json", report)
        return report
