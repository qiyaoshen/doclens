"""从虚构 DocVQA 到请求隔离/完整分母报告的离线回归。"""

from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from doclens.config import ModelConfig
from doclens.data.docvqa import ReferenceRecord, load_inputs, load_references
from doclens.evaluation.__main__ import main
from doclens.evaluation.report import Prediction, evaluate_run, from_baseline, load_predictions
from doclens.service import prepare_input, answer_question
from doclens.types import QAResult

ROOT = Path(__file__).resolve().parents[2]
ANNOTATIONS = ROOT / "tests/fixtures/docvqa_synthetic.json"
PREDICTIONS = ROOT / "tests/fixtures/predictions_synthetic.json"


class EvaluationTests(unittest.TestCase):
    def test_complete_denominator_and_stable_order(self):
        result = evaluate_run(load_references(ANNOTATIONS), load_predictions(PREDICTIONS))
        self.assertEqual(result["sample_count"], 3)
        self.assertEqual(result["prediction_count"], 2)
        self.assertAlmostEqual(result["anls"], 1 / 3)
        self.assertAlmostEqual(result["exact_match"], 1 / 3)
        self.assertEqual([row["status"] for row in result["samples"]], ["completed", "abstained", "not_run"])
        self.assertEqual([row["sample_id"] for row in result["samples"]], ["1", "2", "3"])

    def test_empty_predictions_keep_all_samples(self):
        result = evaluate_run(load_references(ANNOTATIONS), [])
        self.assertEqual(result["anls"], 0)
        self.assertEqual(result["status_counts"]["not_run"], 3)

    def test_duplicate_unknown_and_empty_reference_set_rejected(self):
        refs = load_references(ANNOTATIONS)
        prediction = Prediction("1", "2026-11-20", "stop")
        for references, predictions in [([], []), ([refs[0], refs[0]], []),
                                        (refs, [prediction, prediction]), (refs, [Prediction("extra", "x", "stop")])]:
            with self.assertRaises(ValueError):
                evaluate_run(references, predictions)

    def test_invalid_response_and_explicit_failure_never_score(self):
        ref = [ReferenceRecord("1", ("correct",))]
        cases = [(Prediction("1", "correct", "length"), "failed"),
                 (Prediction("1", "correct", None), "failed"),
                 (Prediction("1", " ", "stop"), "failed"),
                 (Prediction("1", None, "stop"), "failed"),
                 (Prediction("1", "correct", "stop", "failed"), "failed"),
                 (Prediction("1", "correct", "stop", "needs_review"), "needs_review"),
                 (Prediction("1", " unknown ", "stop"), "abstained")]
        for prediction, state in cases:
            with self.subTest(prediction=prediction):
                result = evaluate_run(ref, [prediction])
                self.assertEqual(result["anls"], 0)
                self.assertEqual(result["exact_match"], 0)
                self.assertEqual(result["samples"][0]["status"], state)

    def test_baseline_adapter_preserves_incomplete_result(self):
        result = QAResult("model", "model", "correct", "length", 0.1, None, {})
        prediction = from_baseline("1", result)
        self.assertEqual(prediction.answer, "correct")
        self.assertEqual(evaluate_run([ReferenceRecord("1", ("correct",))], [prediction])["anls"], 0)

    def test_inference_message_independent_of_reference_answers(self):
        raw = json.loads(ANNOTATIONS.read_text())
        with TemporaryDirectory() as temp, patch("doclens.models.client.OpenAI") as factory:
            path = Path(temp) / "annotations.json"
            client = factory.return_value.__enter__.return_value
            client.chat.completions.create.return_value.choices = []
            # 空 choices 触发预期错误，但仍可检查已构造的请求消息。
            from doclens.models.client import ModelRequestError
            for sentinel in ["SECRET_A", "SECRET_B"]:
                raw["data"][0]["answers"] = [sentinel]
                path.write_text(json.dumps(raw))
                sample = load_inputs(path, ROOT / "examples")[0]
                prepared = prepare_input(sample.qa_input)
                with self.assertRaises(ModelRequestError):
                    answer_question(prepared, ModelConfig("fake-key"))
            requests = client.chat.completions.create.call_args_list
            self.assertEqual(requests[0], requests[1])
            self.assertNotIn("SECRET_", repr(requests))

    def test_cli_never_reads_config_or_calls_model(self):
        stdout = io.StringIO()
        with patch("doclens.config.load_dotenv", side_effect=AssertionError("read env")), \
             patch("doclens.models.client.OpenAI", side_effect=AssertionError("API call")), redirect_stdout(stdout):
            code = main(["--annotations", str(ANNOTATIONS), "--predictions", str(PREDICTIONS)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue())["sample_count"], 3)

    def test_malformed_predictions_and_cli_error(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "predictions.json"
            for value in [{}, [{"sample_id": "1", "answer": "correct"}],
                          [{"sample_id": "1", "answer": 1, "finish_reason": "stop", "status": "completed"}],
                          [{"sample_id": "1", "answer": "correct", "finish_reason": "stop", "status": []}]]:
                path.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    load_predictions(path)
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr), self.assertRaises(SystemExit) as error:
                main(["--annotations", str(ANNOTATIONS), "--predictions", str(path)])
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("error:", stderr.getvalue())
