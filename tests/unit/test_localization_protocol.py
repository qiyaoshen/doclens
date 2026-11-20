"""定位协议 v2：声明、单位、边界与历史兼容；仅使用合成输入。"""

import json
import unittest

from doclens.tools.crop import parse_localization, parse_region


class LocalizationProtocolTests(unittest.TestCase):
    def payload(self, bbox, **changes):
        return json.dumps(dict(coordinate_space="normalized_1000", bbox=bbox, **changes))

    def test_explicit_scale_and_boundaries(self):
        self.assertEqual(parse_localization(self.payload([0,0,1000,1000])).as_list(),[0,0,1,1])
        self.assertEqual(parse_localization(self.payload([233,345,480,369])).as_list(),[.233,.345,.480,.369])

    def test_integer_only_bounds_and_order(self):
        for box in [[-1,0,1000,1000],[0,0,1001,1000],[0,0,0,1000],
                    [800,0,200,1000],[0,800,1000,200],[True,0,1000,1000],
                    [0.1,0.1,.8,.8],[0,0,1000.0,1000],[0,0,float('nan'),1000],
                    [0,0,float('inf'),1000],['0',0,1000,1000],[0,0,1000]]:
            with self.subTest(box=box),self.assertRaises(ValueError):
                parse_localization(self.payload(box))

    def test_no_implicit_units_or_additional_fields(self):
        cases=[{'bbox':[233,345,480,369]},
               {'coordinate_space':'pixels','bbox':[233,345,480,369]},
               {'coordinate_space':'normalized_1','bbox':[.1,.1,.8,.8]},
               {'coordinate_space':None,'bbox':[0,0,1000,1000]},
               {'coordinate_space':'normalized_1000','bbox':[0,0,1000,1000],'action':'shell'}]
        for value in cases:
            with self.subTest(value=value),self.assertRaises(ValueError):
                parse_localization(json.dumps(value))

    def test_strict_json_duplicate_keys_and_fences(self):
        for text in ['null','[]','```json\n'+self.payload([0,0,1000,1000])+'\n```',
                     '{"coordinate_space":"pixels","coordinate_space":"normalized_1000","bbox":[0,0,1000,1000]}',
                     '{"coordinate_space":"normalized_1000","bbox":[0,0,1000,1000],"bbox":[0,0,1000,1000]}']:
            with self.subTest(text=text),self.assertRaises(ValueError):
                parse_localization(text)

    def test_legacy_parser_keeps_original_contract(self):
        self.assertEqual(parse_region('{"bbox":[0.1,0.1,0.8,0.8]}').as_list(),[.1,.1,.8,.8])
        for text in ['{"bbox":[233,345,480,369]}',self.payload([100,100,800,800])]:
            with self.subTest(text=text),self.assertRaises(ValueError):parse_region(text)
