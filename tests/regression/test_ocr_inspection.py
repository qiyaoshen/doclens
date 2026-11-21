"""OCR selection integration: synthetic artifacts and mocked requests only."""
from contextlib import redirect_stdout
from dataclasses import replace,asdict
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from doclens.data.manifest import freeze_manifest
from doclens.inspection import run_batch,load_state,main,_save
from doclens.evaluation.inspection import score_run
from doclens.config import ModelConfig
from doclens.types import QAResult
from doclens.storage import content_hash,write_checked
from doclens.tools.ocr import FIELDS,parse_tsv
from doclens.ocr_selection import load_ocr_bundle,parse_selection,selection_payload
from doclens.models.client import select_ocr_candidates,ModelRequestError

ROOT=Path(__file__).resolve().parents[2]

class OCRInspectionTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.images=self.root/'images';self.images.mkdir();shutil.copy(ROOT/'examples/sample_document.png',self.images/'sample_document.png')
        self.ann=self.root/'ann.json';shutil.copy(ROOT/'tests/fixtures/docvqa_synthetic.json',self.ann)
        self.manifest_path=self.root/'manifest.json'
        self.m=freeze_manifest(self.ann,self.images,['1'],self.manifest_path)
        self.ocr=self.root/'ocr';self.ocr.mkdir();self.run=self.root/'run';self.config=ModelConfig('fake')
        item=self.m['samples'][0];w,h=item['size'];self.artifact=self.ocr/(content_hash(item)+'.json')
        self.tsv='\t'.join(FIELDS)+'\n'+f'1\t1\t0\t0\t0\t0\t0\t0\t{w}\t{h}\t-1\t\n'
        self.tsv+='5\t1\t1\t1\t1\t1\t10\t20\t100\t30\t90\tSAFE_OCR\n'
        words,cs=parse_tsv(self.tsv,(w,h))
        self.data={'schema_version':'ocr-candidates-v1','sample_id':'1','input_hash':item['input_hash'],
            'image_sha256':item['image_sha256'],'source_size':item['size'],'words':words,
            'candidates':[asdict(c) for c in cs],'raw_tsv':self.tsv,'status':'completed',
            'backend_version':'test','settings':{},'elapsed_seconds':.25}
        self.save_artifact()
        (self.ocr/'summary.json').write_text(json.dumps({'manifest_hash':content_hash(self.m),'samples':[{'sample_id':'1','file':'ignored'}]}))
        self.answer=QAResult('model','model','2026-11-20','stop',.1,{'prompt_tokens':10,'completion_tokens':2,'total_tokens':12},{})
        self.initial=patch('doclens.inspection.answer_question',return_value=self.answer).start()
        self.selector=patch('doclens.inspection.select_ocr_candidates',return_value=replace(self.answer,answer='{"selected_ids":["line-0001"]}')).start()
        self.reread=patch('doclens.inspection.reread_region',return_value=self.answer).start()
        self.bbox=patch('doclens.inspection.locate_region',side_effect=AssertionError('bbox request')).start()
        self.addCleanup(patch.stopall)

    def save_artifact(self):self.artifact.write_text(json.dumps(self.data))
    def run_b(self,budget=3,resume=False):return run_batch(self.m,self.images,self.run,self.config,budget,resume=resume,ocr_directory=self.ocr)
    def entry(self):return load_ocr_bundle(self.ocr,self.m)['1']

    def test_normal_snapshot_selection_crop_and_usage(self):
        result=self.run_b();state=load_state(self.run);tool=state['records']['1']['tools'][0]
        self.assertEqual(result['calls_reserved'],3);self.assertEqual(result['known_token_subtotal']['total_tokens'],36)
        self.assertEqual(result['ocr_preparation_seconds'],.25)
        self.assertEqual(tool['selected_ids'],['line-0001'])
        self.assertEqual(tool['bbox'],[10/self.m['samples'][0]['size'][0],20/self.m['samples'][0]['size'][1],110/self.m['samples'][0]['size'][0],50/self.m['samples'][0]['size'][1]])
        self.assertTrue((self.run/'ocr-inputs.json').exists())
        payload=json.loads(self.selector.call_args.args[1]);self.assertIn('SAFE_OCR',str(payload))
        self.assertNotIn('2026-11-20',str(payload));self.assertEqual(self.initial.call_args.args[0].question,self.m['samples'][0]['question'])
        self.assertEqual(self.reread.call_args.args[0].question,self.m['samples'][0]['question'])
        self.run_b(resume=True);self.selector.assert_called_once();self.bbox.assert_not_called()

    def test_decline_preserves_initial_and_scores(self):
        self.selector.return_value=replace(self.answer,answer='{"selected_ids":[]}')
        result=self.run_b();r=load_state(self.run)['records']['1']
        self.assertEqual((r['reason'],r['answer']),('no_suitable_candidates',self.answer.answer))
        self.assertEqual(result['calls_reserved'],2);self.reread.assert_not_called()
        self.assertEqual(score_run(self.run,self.ann)['exact_match'],1)

    def test_invalid_ids_json_or_truncation_never_reach_crop(self):
        for i,text in enumerate(['{"selected_ids":["unknown"]}','{"selected_ids":["line-0001","line-0001"]}',
            '{"selected_ids":null}','{"selected_ids":[],"bbox":[0,0,1,1]}','{"selected_ids":[],"selected_ids":[]}',
            '```json\n{"selected_ids":[]}\n```',json.dumps({'selected_ids':['line-0001']*9})]):
            self.run=self.root/f'bad{i}';self.selector.return_value=replace(self.answer,answer=text)
            self.run_b();self.assertEqual(load_state(self.run)['records']['1']['reason'],'invalid_selection')
        self.reread.assert_not_called()

    def test_empty_ocr_skips_selection_after_initial(self):
        self.data.update(raw_tsv='\n'.join(self.tsv.splitlines()[:2])+'\n',words=[],candidates=[],status='no_text');self.save_artifact()
        result=self.run_b();self.assertEqual(result['calls_reserved'],1)
        self.assertEqual(load_state(self.run)['records']['1']['reason'],'ocr_no_candidates');self.selector.assert_not_called()

    def test_payload_limits_are_explicit_no_truncation(self):
        entry=self.entry()
        with patch.dict('doclens.ocr_selection.SELECTION_SETTINGS',max_candidates=1),self.assertRaisesRegex(ValueError,'candidate_limit'):selection_payload('q',entry)
        with patch.dict('doclens.ocr_selection.SELECTION_SETTINGS',max_payload_chars=1),self.assertRaisesRegex(ValueError,'payload_limit'):selection_payload('q',entry)
        with patch.dict('doclens.ocr_selection.SELECTION_SETTINGS',max_payload_chars=1):self.run_b()
        self.selector.assert_not_called();self.assertEqual(load_state(self.run)['records']['1']['reason'],'ocr_payload_limit')

    def test_ocr_corruption_stops_before_any_request(self):
        self.data['candidates'][0]['text']='altered';self.save_artifact()
        with self.assertRaisesRegex(ValueError,'raw TSV'):self.run_b()
        self.initial.assert_not_called();self.assertFalse(self.run.exists())

    def test_ocr_input_and_incomplete_manifest_rejected(self):
        self.data['image_sha256']='wrong';self.save_artifact()
        with self.assertRaisesRegex(ValueError,'frozen image'):self.run_b()
        (self.ocr/'summary.json').write_text(json.dumps({'manifest_hash':content_hash(self.m),'samples':[]}))
        with self.assertRaisesRegex(ValueError,'complete manifest'):self.run_b()
        self.initial.assert_not_called()

    def test_budget_and_snapshot_changes_block_resume(self):
        self.run_b(2);self.selector.assert_not_called()
        self.data['elapsed_seconds']=2;self.save_artifact()
        with self.assertRaisesRegex(ValueError,'changed'):self.run_b(2,resume=True)
        self.initial.assert_called_once()

    def test_interrupted_selection_not_resent(self):
        self.selector.side_effect=KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):self.run_b()
        self.selector.side_effect=None
        r=self.run_b(resume=True);self.assertEqual(r['unresolved_calls'],1)
        self.selector.assert_called_once();self.reread.assert_not_called()

    def test_connection_unknown_preserves_initial_stops(self):
        self.selector.side_effect=ModelRequestError('safe',outcome_unknown=True)
        r=self.run_b();self.assertEqual(r['stop_reason'],'connection_unknown');self.assertEqual(r['unresolved_calls'],1)
        self.assertEqual(load_state(self.run)['records']['1']['answer'],self.answer.answer)

    def test_snapshot_and_selected_ids_cannot_be_silently_changed(self):
        self.run_b();state=load_state(self.run)
        state['records']['1']['tools'][0]['selected_ids']=['paragraph-0001']
        write_checked(self.run/'state.json',state)
        with self.assertRaisesRegex(ValueError,'selection'):load_state(self.run)

    def test_scoring_uses_snapshot_not_live_ocr_or_images(self):
        self.run_b();shutil.rmtree(self.ocr);shutil.rmtree(self.images)
        self.assertEqual(score_run(self.run,self.ann)['exact_match'],1)
        (self.run/'ocr-inputs.json').write_text('{}')
        with self.assertRaises(ValueError):score_run(self.run,self.ann)

    def test_preflight_no_model_no_state_and_no_account(self):
        with patch('doclens.inspection.load_config',side_effect=AssertionError('account')),redirect_stdout(StringIO()) as out:
            main(['run','--manifest',str(self.manifest_path),'--image-root',str(self.images),'--run-dir',str(self.run),'--max-calls','3','--ocr-dir',str(self.ocr)])
        self.assertEqual(json.loads(out.getvalue())['api_calls'],0);self.assertFalse(self.run.exists());self.initial.assert_not_called()

    def test_request_selection_image_and_data_not_initial_answer(self):
        from doclens.data.manifest import prepare_sample
        prepared=prepare_sample(self.m['samples'][0],self.images);payload=selection_payload(prepared.question,self.entry())
        response=SimpleNamespace(model='model',usage=None,choices=[SimpleNamespace(message=SimpleNamespace(content='{"selected_ids":[]}'),finish_reason='stop')])
        with patch('doclens.models.client.OpenAI') as factory:
            create=factory.return_value.__enter__.return_value.chat.completions.create;create.return_value=response
            select_ocr_candidates(prepared,payload,self.config)
            req=create.call_args.kwargs;self.assertEqual(req['messages'][1]['content'][0]['text'],payload)
            self.assertEqual(req['messages'][1]['content'][1]['image_url']['url'],prepared.image_url)
            self.assertEqual(req['max_tokens'],256)

    def test_multi_candidate_union_and_snapshot_tampering(self):
        self.selector.return_value=replace(self.answer,answer='{"selected_ids":["line-0001","paragraph-0001"]}')
        self.run_b();state=load_state(self.run)
        self.assertEqual(state['records']['1']['tools'][0]['selected_ids'],['line-0001','paragraph-0001'])
        from doclens.storage import read_checked
        snapshot=read_checked(self.run/'ocr-inputs.json');snapshot['1']['candidates'][0]['text']='changed'
        write_checked(self.run/'ocr-inputs.json',snapshot)
        with self.assertRaisesRegex(ValueError,'snapshot'):load_state(self.run)

    def test_selection_truncation_retains_initial(self):
        self.selector.return_value=replace(self.selector.return_value,finish_reason='length')
        self.run_b();r=load_state(self.run)['records']['1']
        self.assertEqual(r['reason'],'invalid_localization_response')
        self.assertEqual(r['answer'],self.answer.answer);self.reread.assert_not_called()

    def test_failed_selection_persistence_blocks_reread(self):
        def fail(directory,state):
            calls=state['records']['1']['calls']
            if len(calls)==2 and calls[-1]['status']=='returned':raise OSError('disk full')
            _save(directory,state)
        with patch('doclens.inspection._save',side_effect=fail),self.assertRaises(OSError):self.run_b()
        self.reread.assert_not_called()
        self.run_b(resume=True);self.selector.assert_called_once()
