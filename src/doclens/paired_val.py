"""Run both frozen decision policies on one shared whole-page answer per sample."""
import argparse
import json
from pathlib import Path

from doclens.adaptive_policy import parse_decision
from doclens.config import PROJECT_ROOT, load_config
from doclens.data.docvqa import load_references
from doclens.data.manifest import file_hash, load_manifest, preflight, prepare_sample
from doclens.evaluation.report import Prediction, evaluate_run
from doclens.evaluation.inspection import transitions
from doclens.inspection import accepted_reread, valid_answer, REREAD_ACCEPTANCE_POLICY
from doclens.models.client import DECIDE_PROMPT, C2_DECIDE_PROMPT, ModelRequestError, decide_action, reread_region
from doclens.runner import code_hash
from doclens.service import answer_question
from doclens.storage import content_hash, write_checked, read_checked, write_atomic
from doclens.tools.crop import crop_region

SPEC = PROJECT_ROOT / "docs/experiments/paired-val20-5018.json"
DATA = PROJECT_ROOT / "data/docvqa"
ANNOTATIONS = DATA / "annotations/val_v1.0_withQT.json"
OUTPUT = PROJECT_ROOT / "runs/paired-val20-5018"


def execute(manifest, images, directory, config):
    """Write a reservation before every request. Never reuse an existing run directory."""
    directory.mkdir(parents=True, exist_ok=False)
    path = directory / "state.json"
    state = dict(manifest_hash=content_hash(manifest), code_hash=code_hash(), model=config.model,
                 base_url=config.base_url, status="running", calls=[], cases={})
    cap = 5 * len(manifest["samples"])

    def request(sid, phase, policy, function, *args, **kwargs):
        if len(state["calls"]) >= cap:
            raise RuntimeError("Request limit reached")
        entry = dict(sample_id=sid, phase=phase, policy=policy, status="reserved")
        state["calls"].append(entry)
        write_checked(path, state)
        try:
            response = function(*args, **kwargs).to_dict()
        except ModelRequestError as exc:
            entry.update(status="needs_review" if exc.outcome_unknown else "failed", http_status=exc.status_code)
            state["status"] = "stopped"
            write_checked(path, state)
            raise
        entry.update(status="returned", response=response)
        write_checked(path, state)
        return response

    for index, item in enumerate(manifest["samples"]):
        sid = item["sample_id"]
        page = prepare_sample(item, images)
        row = state["cases"][sid] = {}
        first = request(sid, "initial", "shared", answer_question, page, config)
        row["initial"] = first["answer"] if valid_answer(first) else None
        for label in (("C1", "C2") if index % 2 == 0 else ("C2", "C1")):
            branch = row[label] = dict(answer=row["initial"], status="invalid_initial", action=None)
            if row["initial"] is None:
                continue
            result = request(sid, "decide", label, decide_action, page, row["initial"], config,
                             evidence_check=label == "C2")
            try:
                if not valid_answer(result):
                    raise ValueError("Invalid decision response")
                decision = parse_decision(result["answer"])
            except ValueError:
                branch["status"] = "invalid_decision"
                continue
            branch.update(action=decision.action, status="finish")
            if decision.region is None:
                continue
            branch["bbox"] = decision.region.as_list()
            try:
                crop, branch["trace"] = crop_region(page, decision.region)
            except (ValueError, OSError):
                branch["status"] = "crop_failed"
                continue
            final = request(sid, "reread", label, reread_region, page, crop, config)
            if accepted_reread(final, {"reread_acceptance_policy": REREAD_ACCEPTANCE_POLICY}):
                branch.update(status="reread_accepted", answer=final["answer"])
            else:
                branch["status"] = "reread_rejected"
        write_checked(path, state)
    state["status"] = "finished"
    write_checked(path, state)


def score(manifest, directory, annotations):
    """Score all frozen questions and distinguish shared and incremental usage."""
    state = read_checked(directory / "state.json")
    if state["manifest_hash"] != content_hash(manifest) or state["status"] != "finished":
        raise ValueError("A finished run on this manifest is required")
    if file_hash(annotations) != manifest["annotation_sha256"]:
        raise ValueError("Annotation version differs")
    refs = {r.sample_id: r for r in load_references(annotations)}
    ids = [s["sample_id"] for s in manifest["samples"]]
    report = {}
    for label in ("initial", "C1", "C2"):
        predictions = []
        for sid in ids:
            row = state["cases"][sid]
            answer = row["initial"] if label == "initial" else row[label]["answer"]
            predictions.append(Prediction(sid, answer, "stop" if answer else None))
        result = evaluate_run([refs[sid] for sid in ids], predictions)
        calls = [c for c in state["calls"] if c["policy"] == ("shared" if label == "initial" else label)]
        tokens = [(c["response"].get("usage") or {}).get("total_tokens") for c in calls]
        result.update(calls=len(calls), known_tokens=sum(t for t in tokens if isinstance(t,int)),
                      unknown_usage=sum(t is None for t in tokens))
        if label != "initial":
            result["changes"] = transitions(report["initial"], result, set(ids))
            for sample in result["samples"]:
                sample.update(state["cases"][sample["sample_id"]][label])
        report[label] = result
    write_atomic(directory / "scores.json", report)
    return {k: {x:r[x] for x in ("exact_match","anls","calls","known_tokens")} for k,r in report.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["preflight","execute","score"])
    mode = parser.parse_args().mode
    spec = json.loads(SPEC.read_text())
    manifest = load_manifest(PROJECT_ROOT / spec["manifest_path"])
    if content_hash(manifest) != spec["manifest_hash"]:
        parser.error("Manifest differs from frozen selection")
    if mode == "score":
        print(json.dumps(score(manifest, OUTPUT, ANNOTATIONS), indent=2))
        return
    if code_hash() != spec["code_hash"] or [content_hash(p) for p in (DECIDE_PROMPT,C2_DECIDE_PROMPT)] != spec["prompt_hashes"]:
        parser.error("Implementation or policy differs from frozen version")
    preflight(manifest, DATA)
    if mode == "preflight":
        print(json.dumps(dict(samples=len(manifest["samples"]), max_calls=5*len(manifest["samples"]), api_calls=0)))
        return
    config = load_config()
    if (config.model, config.base_url) != ("deepseek-flash","https://api.deepseek.com"):
        parser.error("Frozen experiment requires the official deepseek-flash configuration")
    execute(manifest, DATA, OUTPUT, config)
    print(json.dumps(score(manifest, OUTPUT, ANNOTATIONS), indent=2))


if __name__ == "__main__":
    main()
