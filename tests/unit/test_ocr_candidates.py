"""Synthetic OCR tests: hierarchy, pixel mapping, backend failures and offline CLI."""
import base64
from io import BytesIO,StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from contextlib import redirect_stdout
import unittest
from unittest.mock import patch
from PIL import Image
from doclens.tools.ocr import FIELDS,parse_tsv,region_for_candidates,extract_text
from doclens.types import PreparedInput

HEADER='\t'.join(FIELDS)+'\n'
PAGE='1\t1\t0\t0\t0\t0\t0\t0\t100\t100\t-1\t\n'
A='5\t1\t1\t1\t1\t1\t10\t20\t20\t10\t95\tName\n'
B='5\t1\t1\t1\t1\t2\t40\t20\t20\t10\t0\t34\n'
C='5\t1\t1\t1\t2\t1\t10\t50\t40\t10\t80\tOther\n'
TSV=HEADER+PAGE+A+B+C

class OCRTests(unittest.TestCase):
    def prepared(self):
        buf=BytesIO();Image.new('RGB',(100,100),'white').save(buf,format='PNG')
        return PreparedInput('ignored question','data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode(),(100,100))

    def test_grouping_confidence_and_pixel_union(self):
        words,c=parse_tsv(TSV,(100,100))
        self.assertEqual(len(words),3);self.assertEqual(words[1]['confidence'],0)
        self.assertEqual(c[0].text,'Name 34');self.assertEqual(c[0].pixel_box,(10,20,60,30))
        self.assertEqual(c[-1].text,'Name 34 Other')
        r=region_for_candidates(c,['line-0001','line-0002'],(100,100))
        self.assertEqual(r.as_list(),[.1,.2,.6,.6])

    def test_deterministic_ids_use_full_hierarchy(self):
        self.assertEqual(parse_tsv(TSV,(100,100)),parse_tsv(HEADER+PAGE+C+B+A,(100,100)))
        other=A.replace('\t1\t1\t1\t1\t10','\t2\t1\t1\t1\t10')
        _,c=parse_tsv(HEADER+PAGE+A+other,(100,100))
        self.assertEqual(len([x for x in c if x.kind=='line']),2)

    def test_empty_is_valid_not_error(self):
        self.assertEqual(parse_tsv(HEADER+PAGE,(100,100)),([],[]))

    def test_bad_page_dimensions_rows_and_coordinates(self):
        for text in [HEADER+A, TSV.replace('1\t1\t0','1\t2\t0',1),
                     TSV.replace('100\t100','99\t100',1),HEADER+PAGE+A+A,
                     TSV.replace('40\t20\t20','90\t20\t20',1),
                     TSV.replace('95\tName','NaN\tName'),TSV.replace('95\tName','101\tName'),
                     TSV.replace('10\t20\t20','-1\t20\t20',1),'bad\n']:
            with self.subTest(text=text),self.assertRaises(ValueError):parse_tsv(text,(100,100))

    def test_invalid_selection_does_not_guess(self):
        _,c=parse_tsv(TSV,(100,100))
        for ids in [[],['missing'],['line-0001','line-0001'],[None],['line-0001']*9]:
            with self.subTest(ids=ids),self.assertRaises(ValueError):region_for_candidates(c,ids,(100,100))

    def test_backend_frozen_input_and_provenance(self):
        source=self.prepared()
        with patch('doclens.tools.ocr.shutil.which',return_value='/fake/tesseract'),patch('doclens.tools.ocr.subprocess.run') as run:
            run.side_effect=[SimpleNamespace(stdout=b'tesseract test\n'),SimpleNamespace(stdout=TSV.encode())]
            result=extract_text(source)
            self.assertEqual(result['status'],'completed');self.assertEqual(len(result['candidates']),3)
            self.assertEqual(run.call_args.kwargs['input'],base64.b64decode(source.image_url.split(',')[1]))
            self.assertNotIn('shell',run.call_args.kwargs)
            self.assertEqual(result['backend_version'],'tesseract test')
            self.assertEqual(result['raw_tsv'],TSV)

    def test_missing_backend_and_sanitized_failures(self):
        with patch('doclens.tools.ocr.shutil.which',return_value=None),self.assertRaisesRegex(RuntimeError,'not installed'):
            extract_text(self.prepared())
        for error in [subprocess.TimeoutExpired('secret',60),subprocess.CalledProcessError(1,'secret',stderr=b'secret')]:
            with patch('doclens.tools.ocr.shutil.which',return_value='/fake/tesseract'),patch('doclens.tools.ocr.subprocess.run',side_effect=error),self.assertRaises(RuntimeError) as caught:
                extract_text(self.prepared())
            self.assertNotIn('secret',str(caught.exception))

    def test_orientation_rejected_before_backend(self):
        from dataclasses import replace
        with patch('doclens.tools.ocr.shutil.which',return_value='/fake/tesseract'),patch('doclens.tools.ocr.subprocess.run') as run,self.assertRaises(ValueError):
            extract_text(replace(self.prepared(),size=(200,100)))
        run.assert_not_called()

    def test_cli_preflight_never_executes_and_output_cannot_overwrite(self):
        from doclens.ocr_candidates import main
        from doclens.data.manifest import freeze_manifest
        root=Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as temp:
            folder=Path(temp);manifest=folder/'manifest.json';out=folder/'out'
            freeze_manifest(root/'tests/fixtures/docvqa_synthetic.json',root/'examples',['1'],manifest)
            args=['--manifest',str(manifest),'--image-root',str(root/'examples'),'--output-dir',str(out)]
            with patch('doclens.ocr_candidates.extract_text',side_effect=AssertionError('must not run')),redirect_stdout(StringIO()):main(args)
            self.assertFalse(out.exists())
            fake={'status':'no_text','words':[],'candidates':[],'elapsed_seconds':0}
            with patch('doclens.ocr_candidates.extract_text',return_value=fake),redirect_stdout(StringIO()):main(args+['--execute'])
            self.assertEqual(json.loads((out/'summary.json').read_text())['api_calls'],0)
            with self.assertRaisesRegex(ValueError,'not empty'):main(args+['--execute'])
            failed=folder/'failed';failure_args=args[:-1]+[str(failed),'--execute']
            with patch('doclens.ocr_candidates.extract_text',side_effect=RuntimeError('safe')),self.assertRaises(RuntimeError):
                main(failure_args)
            summary=json.loads((failed/'summary.json').read_text())
            self.assertEqual(summary['status'],'failed')
            self.assertEqual(summary['expected_samples'],1)
            self.assertEqual(summary['samples'],[])
            self.assertEqual(summary['failed_sample_id'],'1')
