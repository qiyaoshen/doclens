"""C1 离线回归：决策、工具、预算、故障恢复和评分；所有模型请求均模拟。"""

from contextlib import redirect_stdout, redirect_stderr
from dataclasses import replace
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from doclens.adaptive import main
from doclens.adaptive_policy import parse_decision
from doclens.config import ModelConfig
from doclens.data.manifest import freeze_manifest
from doclens.evaluation.inspection import score_run
from doclens.inspection import run_batch, load_state, _save
from doclens.models.client import DECIDE_PROMPT, ModelRequestError, decide_action
from doclens.runner import run_batch as run_baseline
from doclens.storage import write_checked
from doclens.types import QAInput, QAResult
from doclens.service import prepare_input

ROOT = Path(__file__).resolve().parents[2]
CROP = '{"action":"crop","coordinate_space":"normalized_1000","bbox":[100,100,800,800]}'
FINISH = '{"action":"finish"}'


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.images = self.root / "images"
        self.images.mkdir()
        shutil.copy(ROOT / "examples/sample_document.png", self.images / "sample_document.png")
        self.annotations = self.root / "annotations.json"
        shutil.copy(ROOT / "tests/fixtures/docvqa_synthetic.json", self.annotations)
        self.manifest_path = self.root / "manifest.json"
        self.manifest = freeze_manifest(self.annotations, self.images, ["1"], self.manifest_path)
        self.directory = self.root / "c"
        self.config = ModelConfig("fake-secret")
        self.answer = QAResult("deepseek-flash", "deepseek-flash", "2026-11-20", "stop", .1,
                               {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}, {})
        self.initial = patch("doclens.inspection.answer_question", return_value=self.answer).start()
        self.decide = patch("doclens.inspection.decide_action", return_value=replace(self.answer, answer=CROP)).start()
        self.reread = patch("doclens.inspection.reread_region", return_value=self.answer).start()
        self.localize = patch("doclens.inspection.locate_region", side_effect=AssertionError("B localization")).start()
        self.ocr = patch("doclens.inspection.load_ocr_bundle", side_effect=AssertionError("OCR")).start()
        self.addCleanup(patch.stopall)

    def run_c(self, budget=3, resume=False):
        return run_batch(self.manifest, self.images, self.directory, self.config, budget,
                         resume=resume, adaptive=True)

    def test_finish_preserves_initial_and_uses_two_calls(self):
        self.decide.return_value = replace(self.answer, answer=FINISH)
        result = self.run_c()
        record = load_state(self.directory)["records"]["1"]
        self.assertEqual(result["phase_call_counts"], {"initial": 1, "decide": 1})
        self.assertEqual(result["decision_action_counts"], {"finish": 1})
        self.assertEqual((record["answer"], record["reason"], record["tools"]),
                         (self.answer.answer, "model_finish", []))
        self.assertEqual(record["status"], "completed")
        self.reread.assert_not_called()
        self.run_c(resume=True)
        self.initial.assert_called_once()
        self.decide.assert_called_once()

    def test_crop_uses_three_calls_and_original_reread_contract(self):
        result = self.run_c()
        state = load_state(self.directory)
        record = state["records"]["1"]
        self.assertEqual(state["schema_version"], "adaptive-v1")
        self.assertEqual(result["phase_call_counts"], {"initial": 1, "decide": 1, "reread": 1})
        self.assertEqual(record["reason"], "reread_completed")
        self.assertEqual(record["tools"][0]["bbox"], [.1, .1, .8, .8])
        self.assertEqual(self.decide.call_args.args[1], self.answer.answer)
        self.assertEqual(self.initial.call_args.args[0], self.reread.call_args.args[0])
        self.assertEqual(result["known_token_subtotal"]["total_tokens"], 36)
        raw = (self.directory / "state.json").read_text()
        for forbidden in ("fake-secret", "data:image", '"answers"'):
            self.assertNotIn(forbidden, raw)
        self.localize.assert_not_called()
        self.ocr.assert_not_called()

    def test_strict_decision_contract(self):
        self.assertEqual(parse_decision(FINISH).action, "finish")
        self.assertEqual(parse_decision(CROP).region.as_list(), [.1, .1, .8, .8])
        invalid = ['[]', 'null', 'UNKNOWN', '```json\n' + FINISH + '\n```',
                   '{"action":"ocr"}', '{"action":"finish","answer":"new"}',
                   '{"action":"finish","action":"finish"}',
                   '{"action":"crop","bbox":[100,100,800,800]}',
                   CROP.replace('100,100,800,800', '0.1,0.1,0.8,0.8'),
                   CROP.replace('100,100,800,800', 'true,100,800,800'),
                   CROP.replace('100,100,800,800', '-1,100,800,800'),
                   CROP.replace('100,100,800,800', '800,100,100,800')]
        for text in invalid:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_decision(text)

    def test_invalid_and_truncated_decisions_do_not_replace_answer(self):
        for index, (text, finish, reason) in enumerate([
                ('{"action":"finish","answer":"invented"}', 'stop', 'invalid_decision'),
                ('{"action":"ocr"}', 'stop', 'invalid_decision'),
                (FINISH, 'length', 'invalid_decision_response'),
                (None, 'stop', 'invalid_decision_response')]):
            self.directory = self.root / str(index)
            self.decide.return_value = replace(self.answer, answer=text, finish_reason=finish)
            self.run_c()
            record = load_state(self.directory)["records"]["1"]
            self.assertEqual((record["status"], record["reason"], record["answer"]),
                             ("limited", reason, self.answer.answer))
            self.assertEqual(record["tools"], [])
        self.reread.assert_not_called()

    def test_budget_preserves_capacity_before_decision(self):
        self.decide.return_value = replace(self.answer, answer=FINISH)
        for budget, expected in [(0, 0), (1, 1), (2, 1), (3, 2)]:
            with self.subTest(budget=budget):
                self.directory = self.root / str(budget)
                self.assertEqual(self.run_c(budget)["calls_reserved"], expected)
                self.assertEqual(self.run_c(budget, resume=True)["calls_reserved"], expected)
                report = score_run(self.directory, self.annotations)
                self.assertEqual(report["sample_count"], 1)
                self.assertEqual(report["exact_match"], 0 if budget == 0 else 1)
                if budget in (1, 2):
                    self.assertEqual(report["execution"]["status_counts"], {"limited": 1})

    def test_mixed_actions_share_budget_and_grouped_metrics(self):
        self.manifest = freeze_manifest(self.annotations, self.images, ["1", "2", "3"], self.root / "many.json")
        self.decide.side_effect = [replace(self.answer, answer=FINISH), replace(self.answer, answer=CROP)]
        result = self.run_c(6)
        self.assertEqual(result["calls_reserved"], 6)
        self.assertEqual(result["decision_action_counts"], {"finish": 1, "crop": 1})
        self.assertEqual(result["status_counts"], {"completed": 2, "limited": 1})
        report = score_run(self.directory, self.annotations)
        self.assertEqual(report["schema_version"], "adaptive-report-v1")
        self.assertEqual(report["sample_count"], 3)
        self.assertEqual({k: v["sample_count"] for k, v in report["action_groups"].items()},
                         {"finish": 1, "crop": 1, "no_valid_decision": 1})
        self.run_c(6, resume=True)
        self.assertEqual(self.decide.call_count, 2)

    def test_unknown_initial_finish_is_abstention_not_success(self):
        self.initial.return_value = replace(self.answer, answer="UNKNOWN")
        self.decide.return_value = replace(self.answer, answer=FINISH)
        self.run_c()
        report = score_run(self.directory, self.annotations)
        self.assertEqual(report["execution"]["status_counts"], {"abstained": 1})
        self.assertEqual(report["exact_match"], 0)
        self.assertEqual(report["initial_to_final"]["corrections"]["numerator"], 0)

    def test_crop_can_correct_or_regress_and_reports_both(self):
        self.initial.return_value = replace(self.answer, answer="UNKNOWN")
        self.run_c()
        report = score_run(self.directory, self.annotations)
        self.assertEqual(report["action_groups"]["crop"]["initial_to_final"]["corrections"]["numerator"], 1)
        self.directory = self.root / "regression"
        self.initial.return_value = self.answer
        self.reread.return_value = replace(self.answer, answer="UNKNOWN")
        self.run_c()
        report = score_run(self.directory, self.annotations)
        self.assertEqual(report["initial_to_final"]["regressions"]["numerator"], 1)
        self.assertEqual(report["execution"]["status_counts"], {"abstained": 1})

    def test_invalid_initial_blocks_decision(self):
        self.initial.return_value = replace(self.answer, finish_reason="length")
        self.run_c()
        self.assertEqual(load_state(self.directory)["records"]["1"]["status"], "failed")
        self.decide.assert_not_called()

    def test_invalid_reread_retains_initial(self):
        self.reread.return_value = replace(self.answer, answer="new", finish_reason="length")
        self.run_c()
        record = load_state(self.directory)["records"]["1"]
        self.assertEqual(record["answer"], self.answer.answer)
        self.assertEqual(record["reason"], "invalid_reread_response")

    def test_crop_failure_does_not_call_reread(self):
        self.decide.return_value = replace(self.answer, answer=CROP.replace('100,100,800,800', '0,0,1,1'))
        self.run_c()
        self.assertEqual(load_state(self.directory)["records"]["1"]["reason"], "crop_failed")
        self.reread.assert_not_called()

    def test_unknown_decision_request_stops_batch_without_retry(self):
        self.manifest = freeze_manifest(self.annotations, self.images, ["1", "2"], self.root / "many.json")
        self.decide.side_effect = ModelRequestError("safe", outcome_unknown=True)
        result = self.run_c(6)
        self.assertEqual(result["unresolved_calls"], 1)
        self.assertEqual(result["status_counts"], {"limited": 1, "not_run": 1})
        self.assertEqual(result["calls_with_unknown_usage"], 1)
        self.decide.side_effect = None
        self.decide.return_value = replace(self.answer, answer=FINISH)
        self.run_c(6, resume=True)
        self.assertEqual(self.decide.call_count, 2)  # 第二次只处理另一题。
        self.reread.assert_not_called()

    def test_interruptions_at_all_model_phases_never_resend(self):
        for phase, model in [("initial", self.initial), ("decide", self.decide), ("reread", self.reread)]:
            self.directory = self.root / phase
            model.side_effect = KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                self.run_c()
            load_state(self.directory)
            model.side_effect = None
            count = sum(m.call_count for m in [self.initial, self.decide, self.reread])
            self.run_c(resume=True)
            self.assertEqual(count, sum(m.call_count for m in [self.initial, self.decide, self.reread]))

    def test_durable_reservation_precedes_each_request(self):
        def check(phase, response):
            state = load_state(self.directory)
            self.assertEqual(state["records"]["1"]["calls"][-1]["phase"], phase)
            self.assertEqual(state["records"]["1"]["calls"][-1]["status"], "in_progress")
            return response
        self.initial.side_effect = lambda *args: check("initial", self.answer)
        self.decide.side_effect = lambda *args: check("decide", replace(self.answer, answer=CROP))
        self.reread.side_effect = lambda *args: check("reread", self.answer)
        self.run_c()

    def test_save_failures_before_after_each_phase_block_later_requests(self):
        for phase in ("initial", "decide", "reread"):
            for when in ("in_progress", "returned"):
                self.directory = self.root / (phase + when)
                for m in (self.initial, self.decide, self.reread): m.reset_mock()
                def failing(directory, state):
                    calls = state["records"]["1"]["calls"]
                    if calls and calls[-1]["phase"] == phase and calls[-1]["status"] == when:
                        raise OSError("disk full")
                    _save(directory, state)
                with patch("doclens.inspection._save", side_effect=failing), self.assertRaises(OSError):
                    self.run_c()
                count = sum(m.call_count for m in (self.initial, self.decide, self.reread))
                self.assertEqual(count, ("initial", "decide", "reread").index(phase) + (when == "returned"))
                self.run_c(resume=True)
                expected = 3 if phase == "initial" and when == "in_progress" else count
                self.assertEqual(sum(m.call_count for m in (self.initial, self.decide, self.reread)), expected)

    def test_finish_final_save_failure_recovers_without_new_request(self):
        self.decide.return_value = replace(self.answer, answer=FINISH)
        def failing(directory, state):
            if state["records"]["1"]["status"] == "completed":
                raise OSError("disk full")
            _save(directory, state)
        with patch("doclens.inspection._save", side_effect=failing), self.assertRaises(OSError):
            self.run_c()
        self.run_c(resume=True)
        self.initial.assert_called_once()
        self.decide.assert_called_once()
        self.assertEqual(load_state(self.directory)["records"]["1"]["reason"], "interrupted_inspection")

    def test_crop_interruption_never_reexecutes_tool(self):
        with patch("doclens.inspection.crop_region", side_effect=KeyboardInterrupt) as crop:
            with self.assertRaises(KeyboardInterrupt): self.run_c()
            self.run_c(resume=True)
            crop.assert_called_once()
        self.reread.assert_not_called()

    def test_state_rejects_action_tool_answer_and_schema_mismatch(self):
        self.run_c()
        original = load_state(self.directory)
        for kind in ("action", "bbox", "answer", "phase", "strategy", "reason"):
            state = json.loads(json.dumps(original))
            record = state["records"]["1"]
            if kind == "action": record["calls"][1]["response"]["answer"] = FINISH
            if kind == "bbox": record["tools"][0]["bbox"] = [0, 0, 1, 1]
            if kind == "answer": record["answer"] = CROP
            if kind == "phase": record["calls"][1]["phase"] = "localize"
            if kind == "strategy": state["schema_version"] = "inspection-v1"
            if kind == "reason": record["reason"] = "model_finish"
            write_checked(self.directory / "state.json", state)
            with self.subTest(kind=kind), self.assertRaises(ValueError): load_state(self.directory)

    def test_resume_rejects_changed_policy_code_budget_and_cross_strategy(self):
        self.run_c()
        for target in ("DECIDE_PROMPT", "code_hash"):
            kwargs = {"return_value": "changed"} if target == "code_hash" else {"new": "changed"}
            with patch("doclens.inspection." + target, **kwargs), self.assertRaisesRegex(ValueError, "changed"):
                self.run_c(resume=True)
        with self.assertRaisesRegex(ValueError, "changed"): self.run_c(4, resume=True)
        with self.assertRaisesRegex(ValueError, "changed"):
            run_batch(self.manifest, self.images, self.directory, self.config, 3, resume=True)
        self.decide.assert_called_once()

    def test_preflight_no_account_no_state_and_rejects_ocr(self):
        args = ['run', '--manifest', str(self.manifest_path), '--image-root', str(self.images),
                '--run-dir', str(self.directory), '--max-calls', '3']
        with patch('doclens.inspection.load_config', side_effect=AssertionError('config')), redirect_stdout(io.StringIO()) as stream:
            main(args)
        result = json.loads(stream.getvalue())
        self.assertEqual((result['strategy'], result['all_finish_calls'], result['all_crop_calls']),
                         ('bounded_adaptive', 2, 3))
        self.assertFalse(self.directory.exists())
        self.initial.assert_not_called()
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(args + ['--ocr-dir', 'anything'])

    def test_offline_scoring_and_cli_strategy_guard(self):
        self.decide.return_value = replace(self.answer, answer=FINISH)
        self.run_c()
        shutil.rmtree(self.images)
        report = score_run(self.directory, self.annotations, expected_strategy='bounded_adaptive')
        self.assertEqual(report['exact_match'], 1)
        self.assertIsNone(report['action_groups']['crop']['exact_match'])
        with self.assertRaisesRegex(ValueError, 'strategy'):
            score_run(self.directory, self.annotations, expected_strategy='fixed_inspection')
        with redirect_stdout(io.StringIO()) as stream:
            main(['score', '--run-dir', str(self.directory), '--annotations', str(self.annotations)])
        self.assertEqual(json.loads(stream.getvalue())['schema_version'], 'adaptive-report-v1')

    def test_references_never_enter_decision_or_reread(self):
        self.run_c()
        before = (self.decide.call_args, self.reread.call_args)
        data = json.loads(self.annotations.read_text())
        for row in data['data']: row['answers'] = ['DO NOT SEND REFERENCE']
        self.annotations.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'hash differs'): score_run(self.directory, self.annotations)
        self.manifest = freeze_manifest(self.annotations, self.images, ['1'], self.root / 'edited.json')
        self.directory = self.root / 'edited'
        self.run_c()
        self.assertEqual(before, (self.decide.call_args, self.reread.call_args))

    def test_paired_a_report_uses_c_labels(self):
        a = self.root / 'a'
        with patch('doclens.runner.answer_question', return_value=self.answer):
            run_baseline(self.manifest, self.images, a, self.config, 1)
        self.run_c()
        report = score_run(self.directory, self.annotations, a)
        self.assertIn('c_exact_match', report['paired_baseline']['samples'][0])
        self.assertNotIn('b_exact_match', report['paired_baseline']['samples'][0])

    def test_decision_adapter_transmits_image_question_and_initial_only(self):
        prepared = prepare_input(QAInput(self.images / 'sample_document.png', 'When?'))
        fake = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=FINISH), finish_reason='stop')],
                               model='fake', usage=None)
        with patch('doclens.models.client.OpenAI') as sdk:
            sdk.return_value.__enter__.return_value.chat.completions.create.return_value = fake
            decide_action(prepared, 'initial \"quote\"', self.config)
            args = sdk.return_value.__enter__.return_value.chat.completions.create.call_args.kwargs
        self.assertEqual(args['messages'][0]['content'], DECIDE_PROMPT)
        content = args['messages'][1]['content']
        self.assertEqual(json.loads(content[0]['text']), {'question':'When?', 'initial_answer':'initial \"quote\"'})
        self.assertEqual(content[1]['image_url']['url'], prepared.image_url)
        self.assertEqual(len(content), 2)
        self.assertEqual(args['max_tokens'], 256)
