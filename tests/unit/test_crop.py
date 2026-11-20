"""裁剪边界和像素测试；只使用临时合成图片。"""

import base64
from io import BytesIO
import unittest
from PIL import Image
from doclens.tools.crop import Region, parse_region, crop_region
from doclens.types import PreparedInput


class CropTests(unittest.TestCase):
    def prepared(self, size=(100, 100)):
        image = Image.new("RGB", size, "white")
        image.putpixel((10, 10), (255, 0, 0))
        output = BytesIO(); image.save(output, format="PNG")
        return PreparedInput("question", "data:image/png;base64," + base64.b64encode(output.getvalue()).decode(), size)

    def test_normalized_bounds_and_pixel_margin(self):
        source = self.prepared()
        crop, trace = crop_region(source, parse_region('{"bbox":[0.1,0.1,0.4,0.3]}'))
        self.assertEqual(trace["pixel_box"], [8, 8, 42, 32])
        self.assertEqual(crop.size, (68, 48))
        self.assertEqual(crop.question, source.question)
        self.assertNotIn("data:image", str(trace))
        with Image.open(BytesIO(base64.b64decode(crop.image_url.split(",")[1]))) as im:
            self.assertEqual(im.size, crop.size)
            self.assertLess(im.getpixel((5, 5))[1], 255)

    def test_full_image_edge_and_repeatability_preserve_source(self):
        source = self.prepared(); before = source.image_url
        a, ta = crop_region(source, Region(0, 0, 1, 1))
        b, tb = crop_region(source, Region(0, 0, 1, 1))
        self.assertEqual(ta["pixel_box"], [0, 0, 100, 100])
        self.assertEqual(a.size, (200, 200))
        self.assertEqual(ta["image_sha256"], tb["image_sha256"])
        self.assertEqual(a.image_url, b.image_url)
        self.assertEqual(source.image_url, before)

    def test_strict_coordinates(self):
        for bbox in [(-.1,0,1,1),(0,0,1.1,1),(0,0,0,1),(.7,0,.2,1),
                     (0,.8,1,.2),(True,0,1,1),(0,0,float('nan'),1),(0,0,float('inf'),1),("0",0,1,1)]:
            with self.subTest(bbox=bbox), self.assertRaises(ValueError): Region(*bbox)

    def test_json_only_no_extra_actions_or_duplicate_keys(self):
        for value in ['```json\n{"bbox":[0,0,1,1]}\n```','[]','null','{"bbox":[0,0,1]}',
                      '{"bbox":[0,0,1,1],"action":"shell"}',
                      '{"bbox":[0,0,1,1],"bbox":[0,0,1,1]}','{"bbox":[0,0,NaN,1]}']:
            with self.subTest(value=value), self.assertRaises(ValueError): parse_region(value)

    def test_minimum_region_checked_before_padding(self):
        with self.assertRaisesRegex(ValueError, "too small"):
            crop_region(self.prepared(), Region(.1,.1,.11,.5))

    def test_prepared_dimensions_must_match_bytes(self):
        source = self.prepared()
        with self.assertRaisesRegex(ValueError, "dimensions"):
            crop_region(PreparedInput(source.question,source.image_url,(200,200)),Region(0,0,1,1))

    def test_byte_and_dimension_limits(self):
        from unittest.mock import patch
        with patch.dict("doclens.tools.crop.CROP_SETTINGS", max_bytes=1), self.assertRaisesRegex(ValueError,"byte limit"):
            crop_region(self.prepared(),Region(0,0,1,1))
        with patch.dict("doclens.tools.crop.CROP_SETTINGS", max_side=150):
            crop,_=crop_region(self.prepared(),Region(0,0,1,1))
        self.assertEqual(crop.size,(150,150))

    def test_exif_rotation_is_rejected_instead_of_silent_coordinate_mismatch(self):
        image=Image.new('RGB',(100,100),'white');exif=image.getexif();exif[274]=6
        output=BytesIO();image.save(output,format='JPEG',exif=exif)
        source=PreparedInput('q','data:image/jpeg;base64,'+base64.b64encode(output.getvalue()).decode(),(100,100))
        with self.assertRaisesRegex(ValueError,'EXIF'):
            crop_region(source,Region(0,0,1,1))
