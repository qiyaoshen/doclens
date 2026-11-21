"""The paired probe sends identical evidence and records the two decisions separately."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from doclens.config import ModelConfig
from doclens.decision_probe import run_probe
from doclens.models.client import C2_DECIDE_PROMPT, DECIDE_PROMPT
from doclens.types import PreparedInput, QAResult


class ProbeTests(unittest.TestCase):
    def test_identical_user_payload_and_distinct_system_prompts(self):
        page = PreparedInput("Which number?", "image-fixture", (16, 16))
        cases = [("1", page, "123", ("C1", "C2"), {})]
        outputs = ['{"action":"finish"}', '{"action":"crop","coordinate_space":"normalized_1000","bbox":[0,0,500,500]}']
        with TemporaryDirectory() as tmp, patch("doclens.models.client._request") as request:
            request.side_effect = [QAResult("mock", "mock", text, "stop", 0, {}, {}) for text in outputs]
            directory = Path(tmp) / "pair"
            report = run_probe(cases, directory, ModelConfig("mock"))
            first, second = [call.args for call in request.call_args_list]
            self.assertEqual((first[0], first[3]), (second[0], second[3]))
            self.assertEqual(json.loads(first[0].question), {"question": page.question, "initial_answer": "123"})
            self.assertEqual((first[2], second[2]), (DECIDE_PROMPT, C2_DECIDE_PROMPT))
            self.assertEqual([c["action"] for c in report["cases"]["1"]["calls"]], ["finish", "crop"])
            self.assertEqual(report, json.loads((directory / "report.json").read_text()))
            with self.assertRaises(FileExistsError):
                run_probe(cases, directory, ModelConfig("mock"))
            self.assertEqual(request.call_count, 2)
