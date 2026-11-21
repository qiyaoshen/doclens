"""Two policies share one paid initial response; verify the actual crop and final scoring."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from doclens.config import ModelConfig
from doclens.data.manifest import freeze_manifest
from doclens.paired_val import execute, score
from doclens.storage import read_checked
from doclens.types import QAResult

ROOT = Path(__file__).resolve().parents[2]


def response(answer):
    return QAResult("mock", "mock", answer, "stop", 0, {"total_tokens": 8}, {})


class PairedTests(unittest.TestCase):
    def test_shared_initial_crop_finish_and_scoring(self):
        images = ROOT / "examples"
        annotations = ROOT / "tests/fixtures/docvqa_synthetic.json"
        with TemporaryDirectory() as tmp:
            directory = Path(tmp) / "pair"
            manifest = freeze_manifest(annotations, images, ["1"], Path(tmp) / "manifest.json")
            with patch("doclens.paired_val.answer_question", return_value=response("wrong")) as initial, \
                 patch("doclens.paired_val.decide_action", side_effect=[
                     response('{"action":"crop","coordinate_space":"normalized_1000","bbox":[50,50,850,850]}'),
                     response('{"action":"finish"}')]) as decide, \
                 patch("doclens.paired_val.reread_region", return_value=response("2026-11-20")) as reread:
                execute(manifest, images, directory, ModelConfig("fake"))
                initial.assert_called_once()
                reread.assert_called_once()
                self.assertEqual(decide.call_args_list[0].args, decide.call_args_list[1].args)
                self.assertNotEqual(reread.call_args.args[0].image_url, reread.call_args.args[1].image_url)
                with self.assertRaises(FileExistsError):
                    execute(manifest, images, directory, ModelConfig("fake"))
            state = read_checked(directory / "state.json")
            self.assertEqual(len(state["calls"]), 4)
            self.assertEqual(state["cases"]["1"]["C2"]["answer"], "wrong")
            self.assertIn("image_sha256", state["cases"]["1"]["C1"]["trace"])
            scores = score(manifest, directory, annotations)
            self.assertEqual(scores["C1"]["exact_match"], 1)
            self.assertEqual(scores["C2"]["exact_match"], 0)
            self.assertEqual([scores[k]["calls"] for k in ("initial","C1","C2")], [1,2,1])
