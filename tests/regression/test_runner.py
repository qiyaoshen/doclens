"""批量实验回归：使用临时目录和模拟模型覆盖预算、中断、落盘与恢复。"""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from doclens.config import ModelConfig
from doclens.data.manifest import freeze_manifest, load_manifest, preflight
from doclens.models.client import ModelRequestError
from doclens.runner import main, run_batch, load_state, score_run
from doclens.storage import read_checked, run_lock, write_atomic, write_checked
from doclens.types import QAResult

ROOT = Path(__file__).resolve().parents[2]


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.images = self.root / "images"
        self.images.mkdir()
        shutil.copy(ROOT / "examples/sample_document.png", self.images / "sample_document.png")
        self.annotations = self.root / "annotations.json"
        shutil.copy(ROOT / "tests/fixtures/docvqa_synthetic.json", self.annotations)
        self.path = self.root / "manifest.json"
        self.manifest = freeze_manifest(self.annotations, self.images, ["1", "2", "3"], self.path)
        self.directory = self.root / "run"
        self.config = ModelConfig("fake-secret-never-save")
        self.answer = QAResult("deepseek-flash", "deepseek-flash", "2026-11-20", "stop", 0.2,
                               {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}, {})

    def run_batch(self, budget=3, resume=False):
        return run_batch(self.manifest, self.images, self.directory, self.config, budget, resume=resume)

    def test_freeze_order_no_answers_and_duplicate_or_unknown_ids(self):
        manifest = freeze_manifest(self.annotations, self.images, ["3", "1"], self.root / "ordered.json")
        self.assertEqual([item["sample_id"] for item in manifest["samples"]], ["3", "1"])
        self.assertNotIn('"answers"', json.dumps(manifest))
        self.assertEqual(load_manifest(self.path), self.manifest)
        for ids in [[], ["1", "1"], ["404"]]:
            with self.assertRaises(ValueError):
                freeze_manifest(self.annotations, self.images, ids, self.root / "bad.json")
        with self.assertRaisesRegex(ValueError, "already exists"):
            freeze_manifest(self.annotations, self.images, ["1"], self.path)

    def test_preflight_no_config_no_request_no_run_directory(self):
        with patch("doclens.runner.load_config", side_effect=AssertionError("config read")), \
             patch("doclens.runner.answer_question", side_effect=AssertionError("model called")), redirect_stdout(io.StringIO()) as output:
            code = main(["run", "--manifest", str(self.path), "--image-root", str(self.images),
                         "--run-dir", str(self.directory), "--max-calls", "3"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())["api_calls"], 0)
        self.assertFalse(self.directory.exists())

    def test_cap_persists_on_resume_and_keeps_full_denominator(self):
        with patch("doclens.runner.answer_question", return_value=self.answer) as model:
            summary = self.run_batch(budget=1)
            self.assertEqual(model.call_count, 1)
            again = self.run_batch(budget=1, resume=True)
            self.assertEqual(model.call_count, 1)
        self.assertEqual(summary["calls_reserved"], 1)
        self.assertEqual(again["known_token_subtotal"]["total_tokens"], 12)
        report = score_run(self.directory, self.annotations)
        self.assertEqual(report["sample_count"], 3)
        self.assertAlmostEqual(report["anls"], 1/3)
        self.assertEqual(report["status_counts"]["not_run"], 2)

    def test_all_results_saved_no_secret_or_image_payload(self):
        with patch("doclens.runner.answer_question", return_value=self.answer) as model:
            summary = self.run_batch()
        self.assertEqual(model.call_count, 3)
        self.assertEqual(summary["known_token_subtotal"]["total_tokens"], 36)
        state = load_state(self.directory)
        self.assertEqual(state["records"]["1"]["response"]["latency_seconds"], 0.2)
        self.assertEqual([event["status"] for event in state["records"]["1"]["events"]], ["in_progress", "completed"])
        raw = (self.directory / "state.json").read_text()
        self.assertNotIn(self.config.api_key, raw)
        self.assertNotIn("data:image", raw)
        self.assertNotIn('"answers"', raw)

    def test_zero_budget_makes_no_calls_but_scores(self):
        with patch("doclens.runner.answer_question") as model:
            self.run_batch(budget=0)
        model.assert_not_called()
        report = score_run(self.directory, self.annotations)
        self.assertEqual(report["anls"], 0)
        self.assertEqual(report["execution"]["calls_reserved"], 0)

    def test_interruption_never_resends_unknown_call(self):
        with patch("doclens.runner.answer_question", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_batch()
        state = load_state(self.directory)
        self.assertEqual(state["records"]["1"]["status"], "in_progress")
        # 即使尚未恢复，离线报告也将未完成请求视为待核查。
        report = score_run(self.directory, self.annotations)
        self.assertEqual(report["status_counts"]["needs_review"], 1)
        with patch("doclens.runner.answer_question", return_value=self.answer) as model:
            summary = self.run_batch(resume=True)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(summary["calls_reserved"], 3)
        self.assertEqual(summary["calls_with_unknown_usage"], 1)
        self.assertEqual(load_state(self.directory)["records"]["1"]["status"], "needs_review")

    def test_connection_error_stops_and_unknown_usage_is_not_zero(self):
        with patch("doclens.runner.answer_question", side_effect=ModelRequestError("safe", outcome_unknown=True)) as model:
            summary = self.run_batch()
        self.assertEqual(model.call_count, 1)
        self.assertEqual(summary["status_counts"]["needs_review"], 1)
        self.assertEqual(summary["calls_with_unknown_usage"], 1)
        self.assertIsNone(summary["monetary_cost"])

    def test_auth_failure_stops_and_failed_terminal_is_skipped(self):
        with patch("doclens.runner.answer_question", side_effect=ModelRequestError("safe", status_code=401)) as model:
            summary = self.run_batch()
        self.assertEqual(model.call_count, 1)
        self.assertEqual(summary["status_counts"]["failed"], 1)
        with patch("doclens.runner.answer_question", return_value=self.answer) as model:
            self.run_batch(resume=True)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(load_state(self.directory)["records"]["1"]["status"], "failed")

    def test_incomplete_and_unknown_responses_keep_status(self):
        truncated = QAResult("m", "m", "2026-11-20", "length", 0.1, None, {})
        abstained = QAResult("m", "m", "UNKNOWN", "stop", 0.1, None, {})
        with patch("doclens.runner.answer_question", side_effect=[truncated, abstained, self.answer]):
            summary = self.run_batch()
        self.assertEqual(summary["status_counts"], {"failed": 1, "abstained": 1, "completed": 1})
        self.assertEqual(summary["calls_with_unknown_usage"], 2)

    def test_resume_rejects_changed_budget_model_code_and_manifest(self):
        with patch("doclens.runner.answer_question", return_value=self.answer):
            self.run_batch(budget=1)
        with patch("doclens.runner.answer_question") as model:
            with self.assertRaisesRegex(ValueError, "changed"):
                self.run_batch(budget=2, resume=True)
            with patch("doclens.runner.code_hash", return_value="other"), self.assertRaisesRegex(ValueError, "changed"):
                self.run_batch(budget=1, resume=True)
            with self.assertRaisesRegex(ValueError, "changed"):
                run_batch(self.manifest, self.images, self.directory, ModelConfig("fake", model="other"), 1, resume=True)
            alternate = freeze_manifest(self.annotations, self.images, ["2", "1"], self.root / "alternate.json")
            with self.assertRaisesRegex(ValueError, "changed"):
                run_batch(alternate, self.images, self.directory, self.config, 1, resume=True)
        model.assert_not_called()

    def test_changed_image_rejected_before_any_request(self):
        from PIL import Image
        Image.new("RGB", (30, 10)).save(self.images / "sample_document.png")
        with patch("doclens.runner.answer_question") as model, self.assertRaisesRegex(ValueError, "changed"):
            self.run_batch()
        model.assert_not_called()

    def test_missing_or_mismatched_references_rejected(self):
        self.run_batch(budget=0)
        data = json.loads(self.annotations.read_text())
        data["data"][0]["answers"] = ["changed"]
        self.annotations.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "hash differs"):
            score_run(self.directory, self.annotations)

    def test_save_before_request_failure_means_no_call(self):
        from doclens.runner import _save
        saves = 0
        def fail_before_request(directory, state):
            nonlocal saves
            saves += 1
            if saves == 2:
                raise OSError("disk full")
            _save(directory, state)
        with patch("doclens.runner._save", side_effect=fail_before_request), \
             patch("doclens.runner.answer_question") as model, self.assertRaises(OSError):
            self.run_batch()
        model.assert_not_called()

    def test_save_after_request_failure_blocks_next_and_prevents_resend(self):
        from doclens.runner import _save
        saves = 0
        def fail_after_request(directory, state):
            nonlocal saves
            saves += 1
            if saves == 3:
                raise OSError("disk full")
            _save(directory, state)
        with patch("doclens.runner._save", side_effect=fail_after_request), \
             patch("doclens.runner.answer_question", return_value=self.answer) as model, self.assertRaises(OSError):
            self.run_batch()
        self.assertEqual(model.call_count, 1)
        self.assertEqual(load_state(self.directory)["records"]["1"]["status"], "in_progress")
        with patch("doclens.runner.answer_question", return_value=self.answer) as model:
            self.run_batch(resume=True)
        self.assertEqual(model.call_count, 2)

    def test_checksum_corruption_and_ledger_inconsistency_rejected(self):
        self.run_batch(budget=0)
        path = self.directory / "state.json"
        envelope = json.loads(path.read_text())
        envelope["payload"]["calls_reserved"] = 1
        path.write_text(json.dumps(envelope))
        with self.assertRaisesRegex(ValueError, "checksum"):
            load_state(self.directory)
        write_checked(path, envelope["payload"])
        with self.assertRaisesRegex(ValueError, "ledger"):
            load_state(self.directory)

    def test_atomic_replace_failure_preserves_old_file(self):
        path = self.root / "atomic.json"
        write_atomic(path, {"value": 1})
        with patch("doclens.storage.os.replace", side_effect=OSError("replace failed")), self.assertRaises(OSError):
            write_atomic(path, {"value": 2})
        self.assertEqual(json.loads(path.read_text()), {"value": 1})

    def test_exclusive_lock_and_no_implicit_overwrite(self):
        self.directory.mkdir()
        with run_lock(self.directory):
            with self.assertRaisesRegex(ValueError, "already in use"):
                self.run_batch(budget=0)
        self.run_batch(budget=0)
        with self.assertRaisesRegex(ValueError, "not empty"):
            self.run_batch(budget=0)

    def test_score_only_selected_ids_without_images_or_model(self):
        self.manifest = freeze_manifest(self.annotations, self.images, ["1"], self.root / "one.json")
        with patch("doclens.runner.answer_question", return_value=self.answer):
            self.run_batch(budget=1)
        shutil.rmtree(self.images)
        with patch("doclens.runner.load_config", side_effect=AssertionError("config read")), \
             patch("doclens.runner.answer_question", side_effect=AssertionError("model call")):
            report = score_run(self.directory, self.annotations)
        self.assertEqual(report["sample_count"], 1)
        self.assertEqual(report["anls"], 1)
        self.assertTrue((self.directory / "predictions.json").exists())
        self.assertTrue((self.directory / "report.json").exists())

    def test_real_adapter_classifies_mocked_sdk_connection_error(self):
        from openai import APIConnectionError
        from unittest.mock import Mock
        with patch("doclens.models.client.OpenAI") as factory:
            create = factory.return_value.__enter__.return_value.chat.completions.create
            create.side_effect = APIConnectionError(request=Mock())
            summary = self.run_batch()
        create.assert_called_once()
        self.assertEqual(summary["status_counts"]["needs_review"], 1)

    def test_incomplete_valid_checksum_state_rejected_before_resume(self):
        self.run_batch(budget=0)
        state = load_state(self.directory)
        del state["records"]["1"]["response"]
        write_checked(self.directory / "state.json", state)
        with patch("doclens.runner.answer_question") as model, self.assertRaisesRegex(ValueError, "Incomplete"):
            self.run_batch(budget=0, resume=True)
        model.assert_not_called()
