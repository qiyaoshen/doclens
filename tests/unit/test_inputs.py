"""在临时目录生成小图片，覆盖实际格式、文件损坏和尺寸边界。"""

import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from doclens.service import prepare_input
from doclens.tools.image import image_input
from doclens.types import QAInput


class ImageInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "document.bin"

    def test_supported_content_preserves_original_bytes(self):
        for fmt, mime in [("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")]:
            with self.subTest(format=fmt):
                Image.new("RGB", (30, 10), "white").save(self.path, format=fmt)
                url, size = image_input(self.path)
                header, payload = url.split(",", 1)
                self.assertEqual(header, f"data:{mime};base64")
                self.assertEqual(base64.b64decode(payload), self.path.read_bytes())
                self.assertEqual(size, (30, 10))

    def test_unsupported_format_rejected_despite_png_extension(self):
        path = self.path.with_suffix(".png")
        Image.new("RGB", (10, 10)).save(path, format="GIF")
        with self.assertRaisesRegex(ValueError, "JPEG, PNG, or WebP"):
            image_input(path)

    def test_corrupt_and_missing_file(self):
        with self.assertRaises(OSError):
            image_input(self.path)
        self.path.write_bytes(b"\x89PNG\r\n\x1a\ncorrupt")
        with self.assertRaises(OSError):
            image_input(self.path)

    def test_file_larger_than_limit(self):
        # 稀疏文件避免为边界测试分配完整图片内容。
        with self.path.open("wb") as handle:
            handle.truncate(20 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(ValueError, "20 MiB"):
            image_input(self.path)

    def test_dimension_limit_boundary(self):
        Image.new("RGB", (8192, 1)).save(self.path, format="PNG")
        self.assertEqual(image_input(self.path)[1], (8192, 1))
        Image.new("RGB", (8193, 1)).save(self.path, format="PNG")
        with self.assertRaisesRegex(ValueError, "8192"):
            image_input(self.path)

    def test_blank_question_rejected_before_file_read(self):
        with self.assertRaisesRegex(ValueError, "Question must not be blank"):
            prepare_input(QAInput(self.path, " \n "))

    def test_preparation_preserves_question_and_hides_image_in_repr(self):
        Image.new("RGB", (30, 10)).save(self.path, format="PNG")
        prepared = prepare_input(QAInput(self.path, " What date? "))
        self.assertEqual(prepared.question, " What date? ")
        self.assertEqual(prepared.size, (30, 10))
        self.assertNotIn(prepared.image_url, repr(prepared))
