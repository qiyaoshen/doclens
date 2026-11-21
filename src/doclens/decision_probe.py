"""Compare two decision prompts on two fixed training examples with identical initial inputs."""

import argparse
import json
from pathlib import Path

from doclens.adaptive_policy import parse_decision
from doclens.config import PROJECT_ROOT, load_config
from doclens.data.manifest import prepare_sample
from doclens.inspection import load_state, valid_answer
from doclens.models.client import C2_DECIDE_PROMPT, DECIDE_PROMPT, ModelRequestError, decide_action
from doclens.runner import code_hash
from doclens.storage import content_hash, write_atomic

# Deliberately selected training diagnostics. Alternate which policy acts first.
CASES = (("docvqa-ocr-selection-diag15", "7112", ("C1", "C2")),
         ("docvqa-train-adaptive-dev20-5016", "26822", ("C2", "C1")))


def prepare_cases(root):
    """Extract only the persisted initial response; verify the original image bytes."""
    cases = []
    for run_id, sid, order in CASES:
        state = load_state(root / "runs" / run_id)
        call = state["records"][sid]["calls"][0]
        if call["phase"] != "initial" or not valid_answer(call["response"]):
            raise ValueError(f"{sid}: missing complete initial response")
        item = next(row for row in state["manifest"]["samples"] if row["sample_id"] == sid)
        page = prepare_sample(item, root / "data/docvqa")
        cases.append((sid, page, call["response"]["answer"], order, {
            "run": run_id, "call_id": call["call_id"], "image_sha256": item["image_sha256"],
            "question": page.question, "manifest_hash": content_hash(state["manifest"])}))
    return cases


def run_probe(cases, directory, config):
    """Persist each reservation before sending. A fresh directory prevents accidental replay."""
    directory.mkdir(parents=True, exist_ok=False)
    path = directory / "report.json"
    report = {"status": "running", "model": config.model, "base_url": config.base_url,
              "code_hash": code_hash(), "prompt_hashes": {
                  "C1": content_hash(DECIDE_PROMPT), "C2": content_hash(C2_DECIDE_PROMPT)},
              "cases": {}, "calls_reserved": 0}
    for sid, page, answer, order, source in cases:
        calls = []
        report["cases"][sid] = dict(source, initial_answer=answer, calls=calls)
        for policy in order:
            call = {"policy": policy, "status": "reserved"}
            calls.append(call)
            report["calls_reserved"] += 1
            write_atomic(path, report)
            try:
                response = decide_action(page, answer, config, evidence_check=policy == "C2").to_dict()
            except ModelRequestError as exc:
                call.update(status="needs_review" if exc.outcome_unknown else "failed",
                            http_status=exc.status_code)
                report["status"] = "stopped"
                write_atomic(path, report)
                raise
            call.update(response=response, status="returned")
            try:
                if not valid_answer(response):
                    raise ValueError("Incomplete decision response")
                decision = parse_decision(response["answer"])
                call.update(action=decision.action, bbox=decision.region.as_list() if decision.region else None)
            except ValueError:
                call["status"] = "invalid_decision"
            write_atomic(path, report)
    report["status"] = "finished"
    write_atomic(path, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--run-dir", type=Path, default=PROJECT_ROOT / "runs/c2-decision-probe-01")
    args = parser.parse_args()
    cases = prepare_cases(PROJECT_ROOT)
    if args.execute:
        report = run_probe(cases, args.run_dir, load_config())
        print(json.dumps({sid: [(c["policy"], c.get("action", c["status"])) for c in row["calls"]]
                          for sid, row in report["cases"].items()}))
    else:
        print(json.dumps({"cases": [case[0] for case in cases], "planned_calls": 4, "api_calls": 0}))


if __name__ == "__main__":
    main()
