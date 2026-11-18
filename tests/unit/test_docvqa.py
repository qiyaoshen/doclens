"""数据适配边界：答案隔离、编号、路径、缺失图片与无标签 split。"""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from doclens.data.docvqa import load_inputs, load_references


class DocVQATests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "documents").mkdir()
        (self.root / "documents/page.png").write_bytes(b"not decoded by adapter")
        self.path = self.root / "annotations.json"
        self.row = {"questionId": 42, "question": "What date?", "image": "documents/page.png",
                    "answers": ["REFERENCE_SENTINEL"]}

    def save(self, rows=None):
        self.path.write_text(json.dumps({"data": [self.row] if rows is None else rows}))

    def test_inputs_ignore_changed_or_removed_answers(self):
        self.save()
        first = load_inputs(self.path, self.root)
        self.row["answers"] = ["OTHER_SECRET"]
        self.save()
        self.assertEqual(first, load_inputs(self.path, self.root))
        del self.row["answers"]
        self.save()
        self.assertEqual(first, load_inputs(self.path, self.root))
        self.assertEqual(first[0].sample_id, "42")
        self.assertEqual(set(asdict(first[0].qa_input)), {"image_path", "question"})
        self.assertNotIn("REFERENCE_SENTINEL", repr(first))
        with self.assertRaisesRegex(ValueError, "reference answers"):
            load_references(self.path)

    def test_references_need_no_image_or_question(self):
        self.save([{"questionId": 42, "answers": ["first", "second"]}])
        refs = load_references(self.path)
        self.assertEqual(refs[0].answers, ("first", "second"))
        self.assertEqual(set(asdict(refs[0])), {"sample_id", "answers"})

    def test_duplicate_ids_after_normalization(self):
        self.save([self.row, dict(self.row, questionId="42")])
        for loader in [lambda: load_inputs(self.path, self.root), lambda: load_references(self.path)]:
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                loader()

    def test_invalid_ids(self):
        for value in [True, None, -1, 1.5, "", " 42 "]:
            with self.subTest(value=value):
                self.save([dict(self.row, questionId=value)])
                with self.assertRaises(ValueError):
                    load_inputs(self.path, self.root)

    def test_bad_container_and_empty_data(self):
        for value in [[], {}, {"data": []}, {"data": [1]}, {"dataset_name": [], "data": [self.row]}]:
            with self.subTest(value=value):
                self.path.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    load_inputs(self.path, self.root)

    def test_path_escape_and_missing_file(self):
        for image in ["../outside.png", str(self.root / "documents/page.png"), "missing.png", ""]:
            with self.subTest(image=image):
                self.save([dict(self.row, image=image)])
                with self.assertRaises(ValueError):
                    load_inputs(self.path, self.root)

    def test_symlink_escape(self):
        with TemporaryDirectory() as outside:
            target = Path(outside) / "outside.png"
            target.write_bytes(b"image")
            (self.root / "escape.png").symlink_to(target)
            self.save([dict(self.row, image="escape.png")])
            with self.assertRaisesRegex(ValueError, "symlink"):
                load_inputs(self.path, self.root)

    def test_invalid_question_and_reference_values(self):
        for question in [None, " ", 3]:
            self.save([dict(self.row, question=question)])
            with self.assertRaises(ValueError):
                load_inputs(self.path, self.root)
        for answers in [None, [], [" "], [5], "answer"]:
            self.save([dict(self.row, answers=answers)])
            with self.assertRaises(ValueError):
                load_references(self.path)
