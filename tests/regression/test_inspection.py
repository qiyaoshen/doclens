"""B 的顺序、逐请求预算、断点、离线评分与 A 兼容性；不访问真实账号。"""

from contextlib import redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from doclens.config import ModelConfig
from doclens.data.manifest import freeze_manifest
from doclens.evaluation.inspection import score_run
from doclens.inspection import main, run_batch, load_state, _save
from doclens.models.client import ModelRequestError, PROMPT, locate_region, reread_region
from doclens.runner import run_batch as run_baseline
from doclens.service import prepare_input
from doclens.storage import read_checked, run_lock, write_checked
from doclens.types import QAInput, QAResult

ROOT = Path(__file__).resolve().parents[2]


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name); self.images=self.root/'images'; self.images.mkdir()
        shutil.copy(ROOT/'examples/sample_document.png',self.images/'sample_document.png')
        self.annotations=self.root/'annotations.json'
        shutil.copy(ROOT/'tests/fixtures/docvqa_synthetic.json',self.annotations)
        self.path=self.root/'manifest.json'
        self.manifest=freeze_manifest(self.annotations,self.images,['1'],self.path)
        self.directory=self.root/'b';self.config=ModelConfig('fake-secret')
        self.answer=QAResult('deepseek-flash','deepseek-flash','2026-11-20','stop',.1,
                             {'prompt_tokens':10,'completion_tokens':2,'total_tokens':12},{})
        self.location=replace(self.answer,answer='{"coordinate_space":"normalized_1000","bbox":[100,100,800,800]}')
        self.initial=patch('doclens.inspection.answer_question',return_value=self.answer).start()
        self.localize=patch('doclens.inspection.locate_region',return_value=self.location).start()
        self.reread=patch('doclens.inspection.reread_region',return_value=self.answer).start()
        self.addCleanup(patch.stopall)

    def run_b(self,budget=3,resume=False):
        return run_batch(self.manifest,self.images,self.directory,self.config,budget,resume=resume)

    def test_quote_only_reread_retains_initial_without_retry(self):
        for adaptive in (False, True):
            self.directory = self.root / ("guard-c" if adaptive else "guard-b")
            self.reread.return_value = replace(self.answer, answer=" ‘ ’ ")
            decision = replace(self.answer, answer='{"action":"crop","coordinate_space":"normalized_1000","bbox":[100,100,800,800]}')
            with patch('doclens.inspection.decide_action', return_value=decision):
                run_batch(self.manifest,self.images,self.directory,self.config,3,adaptive=adaptive)
            state = load_state(self.directory); record = state['records']['1']
            self.assertEqual(record['answer'], self.answer.answer)
            self.assertEqual(record['status'], 'limited')
            self.assertEqual(record['reason'], 'quote_only_reread_response')
            self.assertEqual(record['calls'][-1]['response']['answer'], " ‘ ’ ")
            self.assertEqual(state['calls_reserved'], 3)
            self.assertEqual(score_run(self.directory,self.annotations)['exact_match'], 1)
            with patch('doclens.inspection.answer_question', side_effect=AssertionError('retry')):
                run_batch(self.manifest,self.images,self.directory,self.config,3,resume=True,adaptive=adaptive)

    def test_legacy_quote_answer_keeps_historical_score(self):
        from doclens.storage import content_hash
        self.reread.return_value = replace(self.answer, answer="'")
        self.run_b(); state = load_state(self.directory)
        state['config'].pop('reread_acceptance_policy')
        state['config_hash'] = content_hash(state['config'])
        state['records']['1'].update(answer="'", status='completed', reason=None)
        write_checked(self.directory/'state.json', state)
        self.assertEqual(load_state(self.directory)['records']['1']['answer'], "'")
        self.assertEqual(score_run(self.directory,self.annotations)['exact_match'], 0)
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.run_b(resume=True)

    def test_reread_guard_preserves_short_symbol_and_quoted_answers(self):
        from doclens.inspection import accepted_reread, REREAD_ACCEPTANCE_POLICY
        cfg = {'reread_acceptance_policy': REREAD_ACCEPTANCE_POLICY}
        for text in ['A', '0', '中', '%', '+', '.', 'UNKNOWN', "'Ozone bleaching'"]:
            self.assertTrue(accepted_reread(replace(self.answer, answer=text).to_dict(), cfg))
        for text in ["'", '"', '「」', '  “ ”  ', '']:
            self.assertFalse(accepted_reread(replace(self.answer, answer=text).to_dict(), cfg))
        self.assertFalse(accepted_reread(replace(self.answer, finish_reason='length').to_dict(), cfg))
        with self.assertRaises(ValueError):
            accepted_reread(self.answer.to_dict(), {'reread_acceptance_policy':'future'})

    def test_normal_three_calls_trace_and_no_secrets(self):
        result=self.run_b();self.assertEqual(result['calls_reserved'],3)
        self.assertEqual(result['known_token_subtotal']['total_tokens'],36)
        self.assertEqual(result['phase_call_counts'],{'initial':1,'localize':1,'reread':1})
        s=load_state(self.directory);r=s['records']['1']
        self.assertEqual(r['status'],'completed');self.assertEqual(len(r['tools']),1)
        self.assertEqual(r['tools'][0]['status'],'completed')
        self.assertEqual(self.initial.call_args.args[0],self.localize.call_args.args[0])
        self.assertEqual(self.initial.call_args.args[0],self.reread.call_args.args[0])
        self.assertNotEqual(self.reread.call_args.args[0].image_url,self.reread.call_args.args[1].image_url)
        raw=(self.directory/'state.json').read_text()
        for forbidden in ['fake-secret','data:image','"answers"']: self.assertNotIn(forbidden,raw)
        again=self.run_b(resume=True);self.assertEqual(again['calls_reserved'],3)
        self.initial.assert_called_once();self.localize.assert_called_once();self.reread.assert_called_once()

    def test_v2_protocol_saved_and_crop_uses_normalized_internal_coordinates(self):
        self.run_b()
        s=load_state(self.directory);tool=s['records']['1']['tools'][0]
        self.assertEqual(s['config']['localization_protocol'],'bbox_normalized_1000_v2')
        self.assertEqual(tool['bbox'],[.1,.1,.8,.8])
        from doclens.tools.crop import Region,crop_region
        source=self.initial.call_args.args[0]
        _,expected=crop_region(source,Region(.1,.1,.8,.8))
        self.assertEqual(tool['pixel_box'],expected['pixel_box'])
        self.assertEqual(tool['image_sha256'],expected['image_sha256'])

    def test_old_unlabelled_coordinates_are_not_repaired_or_retried(self):
        for index,text in enumerate(['{"bbox":[233,345,480,369]}','{"bbox":[0.1,0.1,0.8,0.8]}']):
            self.directory=self.root/f'legacy-{index}'
            self.localize.return_value=replace(self.location,answer=text)
            result=self.run_b();record=load_state(self.directory)['records']['1']
            self.assertEqual(result['calls_reserved'],2)
            self.assertEqual(record['reason'],'invalid_region')
            self.assertEqual(record['answer'],self.answer.answer)
            self.assertEqual(record['tools'],[])
        self.reread.assert_not_called()

    def test_legacy_protocol_state_can_score_but_not_resume(self):
        self.run_b()
        from doclens.storage import content_hash
        state=load_state(self.directory)
        state['config'].pop('localization_protocol')
        state['config_hash']=content_hash(state['config'])
        state['records']['1']['calls'][1]['response']['answer']='{"bbox":[0.1,0.1,0.8,0.8]}'
        write_checked(self.directory/'state.json',state)
        self.assertEqual(score_run(self.directory,self.annotations)['exact_match'],1)
        with self.assertRaisesRegex(ValueError,'changed'):
            self.run_b(resume=True)
        self.initial.assert_called_once()

    def test_budgets_never_spend_localization_without_reread_capacity(self):
        for budget,expected in [(0,0),(1,1),(2,1),(3,3)]:
            with self.subTest(budget=budget):
                self.directory=self.root/f'b{budget}'
                result=self.run_b(budget)
                self.assertEqual(result['calls_reserved'],expected)
                self.assertEqual(self.run_b(budget,resume=True)['calls_reserved'],expected)
                report=score_run(self.directory,self.annotations)
                self.assertEqual(report['sample_count'],1)
                self.assertEqual(report['exact_match'],0 if budget==0 else 1)
                if budget in (1,2): self.assertEqual(report['execution']['status_counts'],{'limited':1})

    def test_multi_sample_budget_no_reset_and_full_denominator(self):
        self.manifest=freeze_manifest(self.annotations,self.images,['1','2','3'],self.root/'many.json')
        report=self.run_b(4)
        self.assertEqual(report['calls_reserved'],4)
        self.assertEqual(report['status_counts'],{'completed':1,'limited':1,'not_run':1})
        self.run_b(4,resume=True)
        self.assertEqual(self.initial.call_count,2)
        self.assertEqual(score_run(self.directory,self.annotations)['sample_count'],3)

    def test_bad_region_preserves_answer_and_skips_tool(self):
        self.localize.return_value=replace(self.location,answer='{"coordinate_space":"normalized_1000","bbox":[-1,0,1000,1000]}')
        self.run_b();r=load_state(self.directory)['records']['1']
        self.assertEqual((r['status'],r['reason'],r['answer']),('limited','invalid_region',self.answer.answer))
        self.assertEqual(r['tools'],[]);self.reread.assert_not_called()
        self.assertEqual(score_run(self.directory,self.annotations)['exact_match'],1)

    def test_tiny_crop_records_tool_failure_no_reread(self):
        self.localize.return_value=replace(self.location,answer='{"coordinate_space":"normalized_1000","bbox":[0,0,1,1]}')
        result=self.run_b();r=load_state(self.directory)['records']['1']
        self.assertEqual(r['reason'],'crop_failed');self.assertEqual(result['tool_attempts'],1)
        self.assertEqual(result['tool_completed'],0);self.reread.assert_not_called()

    def test_initial_empty_or_truncated_stops(self):
        for answer,finish in [(None,'stop'),('x','length')]:
            self.directory=self.root/str(finish)
            self.initial.return_value=replace(self.answer,answer=answer,finish_reason=finish)
            self.run_b();self.assertEqual(load_state(self.directory)['records']['1']['status'],'failed')
        self.localize.assert_not_called();self.reread.assert_not_called()

    def test_localization_truncated_stops(self):
        self.localize.return_value=replace(self.location,finish_reason='length')
        self.run_b();self.reread.assert_not_called()
        self.assertEqual(load_state(self.directory)['records']['1']['reason'],'invalid_localization_response')

    def test_reread_empty_or_truncated_does_not_replace_initial(self):
        for answer,finish in [(None,'stop'),('wrong','length')]:
            self.directory=self.root/str(finish)
            self.reread.return_value=replace(self.answer,answer=answer,finish_reason=finish)
            self.run_b();r=load_state(self.directory)['records']['1']
            self.assertEqual(r['answer'],self.answer.answer);self.assertEqual(r['status'],'limited')

    def test_unknown_initial_can_be_corrected(self):
        self.initial.return_value=replace(self.answer,answer='UNKNOWN')
        self.run_b();report=score_run(self.directory,self.annotations)
        self.assertEqual(report['initial']['exact_match'],0)
        self.assertEqual(report['initial_to_final']['corrections']['rate'],1)
        self.assertIsNone(report['initial_to_final']['regressions']['rate'])

    def test_unknown_final_is_abstention_and_regression(self):
        self.reread.return_value=replace(self.answer,answer='UNKNOWN')
        self.run_b();report=score_run(self.directory,self.annotations)
        self.assertEqual(report['exact_match'],0)
        self.assertEqual(report['initial_to_final']['regressions']['rate'],1)
        self.assertEqual(report['execution']['status_counts'],{'abstained':1})

    def test_unknown_localization_stops_run_retains_known_answer(self):
        self.localize.side_effect=ModelRequestError('safe',outcome_unknown=True)
        result=self.run_b()
        self.assertEqual(result['unresolved_calls'],1)
        self.assertEqual(result['calls_with_unknown_usage'],1)
        self.assertEqual(result['known_token_subtotal']['total_tokens'],12)
        self.assertEqual(score_run(self.directory,self.annotations)['exact_match'],1)
        self.run_b(resume=True);self.localize.assert_called_once();self.reread.assert_not_called()

    def test_initial_auth_failure_stops_whole_batch(self):
        self.manifest=freeze_manifest(self.annotations,self.images,['1','2'],self.root/'many.json')
        self.initial.side_effect=ModelRequestError('safe',status_code=401)
        result=self.run_b(6)
        self.assertEqual(result['status_counts'],{'failed':1,'not_run':1});self.initial.assert_called_once()

    def test_interruptions_at_each_model_phase_never_resend(self):
        for phase,model in [('initial',self.initial),('localize',self.localize),('reread',self.reread)]:
            with self.subTest(phase=phase):
                self.directory=self.root/phase;model.side_effect=KeyboardInterrupt
                with self.assertRaises(KeyboardInterrupt):self.run_b()
                saved=load_state(self.directory);self.assertEqual(saved['records']['1']['status'],'in_progress')
                model.side_effect=None
                before=(self.initial.call_count,self.localize.call_count,self.reread.call_count)
                result=self.run_b(resume=True)
                self.assertEqual(before,(self.initial.call_count,self.localize.call_count,self.reread.call_count))
                self.assertEqual(result['unresolved_calls'],1)
                self.assertEqual(load_state(self.directory)['records']['1']['status'],'needs_review' if phase=='initial' else 'limited')

    def test_every_call_is_preceded_by_durable_reservation(self):
        def inspect(phase,result):
            s=load_state(self.directory);call=s['records']['1']['calls'][-1]
            self.assertEqual((call['phase'],call['status']),(phase,'in_progress'))
            self.assertEqual(s['calls_reserved'],len(s['records']['1']['calls']))
            return result
        self.initial.side_effect=lambda *a:inspect('initial',self.answer)
        self.localize.side_effect=lambda *a:inspect('localize',self.location)
        self.reread.side_effect=lambda *a:inspect('reread',self.answer)
        self.run_b()

    def test_save_failures_before_and_after_each_call_block_following_requests(self):
        for phase in ['initial','localize','reread']:
            for when in ['in_progress','returned']:
                with self.subTest(phase=phase,when=when):
                    self.directory=self.root/(phase+when)
                    for model in [self.initial,self.localize,self.reread]:model.reset_mock()
                    def failing(directory,state):
                        calls=state['records']['1']['calls']
                        if calls and calls[-1]['phase']==phase and calls[-1]['status']==when:
                            raise OSError('disk full')
                        _save(directory,state)
                    with patch('doclens.inspection._save',side_effect=failing),self.assertRaises(OSError):self.run_b()
                    count=self.initial.call_count+self.localize.call_count+self.reread.call_count
                    self.assertEqual(count,['initial','localize','reread'].index(phase)+(when=='returned'))
                    self.run_b(resume=True)
                    # 初答预留未保存时并未请求；恢复后可以安全执行该题。
                    expected = 3 if phase == 'initial' and when == 'in_progress' else count
                    self.assertEqual(expected,self.initial.call_count+self.localize.call_count+self.reread.call_count)

    def test_resume_rejects_changed_code_config_and_image(self):
        self.run_b(1)
        with self.assertRaisesRegex(ValueError,'changed'):self.run_b(2,resume=True)
        with patch('doclens.inspection.code_hash',return_value='changed'),self.assertRaisesRegex(ValueError,'changed'):
            self.run_b(1,resume=True)
        self.config=ModelConfig('fake',model='other')
        with self.assertRaisesRegex(ValueError,'changed'):self.run_b(1,resume=True)
        (self.images/'sample_document.png').write_bytes(b'broken')
        with self.assertRaises((ValueError,OSError)):self.run_b(1,resume=True)
        self.initial.assert_called_once()

    def test_corrupt_ledger_or_final_answer_is_rejected(self):
        self.run_b();original=load_state(self.directory)
        for change in ['ledger','answer','phase']:
            s=json.loads(json.dumps(original))
            if change=='ledger':s['calls_reserved']=1
            elif change=='answer':s['records']['1']['answer']='injected'
            else:s['records']['1']['calls'][1]['phase']='initial'
            write_checked(self.directory/'state.json',s)
            with self.assertRaises(ValueError):load_state(self.directory)

    def test_lock_and_no_overwrite(self):
        self.directory.mkdir()
        with run_lock(self.directory),self.assertRaisesRegex(ValueError,'already in use'):self.run_b()
        self.run_b()
        with self.assertRaisesRegex(ValueError,'not empty'):self.run_b()

    def test_preflight_no_account_no_client_no_state(self):
        with patch('doclens.inspection.load_config',side_effect=AssertionError('config')),redirect_stdout(io.StringIO()) as stream:
            main(['run','--manifest',str(self.path),'--image-root',str(self.images),'--run-dir',str(self.directory),'--max-calls','3'])
        self.assertEqual(json.loads(stream.getvalue())['api_calls'],0)
        self.assertFalse(self.directory.exists());self.initial.assert_not_called()

    def test_scoring_without_images_or_config_and_stale_report_rebuilt(self):
        self.run_b();shutil.rmtree(self.images)
        (self.directory/'report.json').write_text('{}')
        with patch('doclens.inspection.load_config',side_effect=AssertionError('config')):
            report=score_run(self.directory,self.annotations)
        self.assertEqual(report['exact_match'],1)
        self.assertEqual(json.loads((self.directory/'report.json').read_text()),report)
        self.assertEqual(self.initial.call_count,1)

    def test_reference_edits_do_not_change_requests_but_block_scoring(self):
        self.run_b();first=self.initial.call_args.args[0];second=self.reread.call_args.args[:2]
        data=json.loads(self.annotations.read_text())
        for row in data['data']:row['answers']=['NEVER SEND THIS']
        self.annotations.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'hash differs'):score_run(self.directory,self.annotations)
        self.manifest=freeze_manifest(self.annotations,self.images,['1'],self.root/'edited.json')
        self.directory=self.root/'edited-run';self.run_b()
        self.assertEqual(self.initial.call_args.args[0],first)
        self.assertEqual(self.reread.call_args.args[:2],second)

    def test_paired_comparison_distinguishes_a_and_b_initial(self):
        a=self.root/'a'
        with patch('doclens.runner.answer_question',return_value=self.answer):
            run_baseline(self.manifest,self.images,a,self.config,1)
        self.initial.return_value=replace(self.answer,answer='wrong')
        self.run_b();r=score_run(self.directory,self.annotations,a)
        self.assertEqual(r['initial_to_final']['corrections']['numerator'],1)
        self.assertEqual(r['paired_baseline']['corrections']['numerator'],0)
        self.assertEqual(r['paired_baseline']['exact_match_delta'],0)
        self.assertEqual(len(r['paired_baseline']['samples']),1)
        s=read_checked(a/'state.json');s['config']['model']='different'
        from doclens.storage import content_hash
        s['config_hash']=content_hash(s['config']);write_checked(a/'state.json',s)
        with self.assertRaisesRegex(ValueError,'configuration differs'):score_run(self.directory,self.annotations,a)

    def test_model_adapter_two_images_short_answers_and_strict_localization_prompt(self):
        prepared=prepare_input(QAInput(self.images/'sample_document.png','date?'))
        from doclens.tools.crop import crop_region,Region
        crop,_=crop_region(prepared,Region(.1,.1,.8,.8))
        response=SimpleNamespace(model='deepseek-flash',choices=[SimpleNamespace(message=SimpleNamespace(content='answer'),finish_reason='stop')],usage=None)
        with patch('doclens.models.client.OpenAI') as factory:
            create=factory.return_value.__enter__.return_value.chat.completions.create;create.return_value=response
            locate_region(prepared,self.config)
            loc=create.call_args.kwargs
            self.assertIn('"bbox"',loc['messages'][0]['content']);self.assertEqual(len(loc['messages'][1]['content']),2)
            reread_region(prepared,crop,self.config)
            req=create.call_args.kwargs
            self.assertTrue(req['messages'][0]['content'].startswith(PROMPT))
            self.assertEqual([c['image_url']['url'] for c in req['messages'][1]['content'][1:]],[prepared.image_url,crop.image_url])
            self.assertEqual(req['max_tokens'],256)
            self.assertEqual(factory.call_args.kwargs['max_retries'],0)

    def test_interrupted_local_tool_preserves_initial_and_never_restarts_sample(self):
        with patch('doclens.inspection.crop_region',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            self.run_b()
        self.assertEqual(load_state(self.directory)['records']['1']['tools'][0]['status'],'in_progress')
        self.run_b(resume=True)
        r=load_state(self.directory)['records']['1']
        self.assertEqual(r['status'],'limited');self.assertEqual(r['tools'][0]['status'],'interrupted')
        self.assertEqual(r['answer'],self.answer.answer);self.reread.assert_not_called()

    def test_completed_crop_is_saved_before_reread(self):
        def inspect(*args):
            r=load_state(self.directory)['records']['1']
            self.assertEqual(r['tools'][0]['status'],'completed')
            self.assertEqual(len(r['tools'][0]['image_sha256']),64)
            return self.answer
        self.reread.side_effect=inspect;self.run_b()

    def test_missing_usage_in_any_phase_is_separate_from_known_tokens(self):
        self.localize.return_value=replace(self.location,usage=None)
        r=self.run_b();self.assertEqual(r['calls_with_unknown_usage'],1)
        self.assertEqual(r['known_token_subtotal']['total_tokens'],24)
        self.assertIsNone(r['monetary_cost'])

    def test_paired_comparison_rejects_different_manifest_without_mutating_a(self):
        a=self.root/'a'
        alternate=freeze_manifest(self.annotations,self.images,['2'],self.root/'alternate.json')
        with patch('doclens.runner.answer_question',return_value=self.answer):
            run_baseline(alternate,self.images,a,self.config,1)
        original=(a/'state.json').read_bytes();self.run_b()
        with self.assertRaisesRegex(ValueError,'identical frozen'):score_run(self.directory,self.annotations,a)
        self.assertEqual((a/'state.json').read_bytes(),original)

    def test_score_pending_request_retains_only_durable_initial(self):
        self.reread.side_effect=KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):self.run_b()
        original=(self.directory/'state.json').read_bytes()
        report=score_run(self.directory,self.annotations)
        self.assertEqual(report['exact_match'],1)
        self.assertEqual(report['samples'][0]['execution_status'],'needs_review')
        self.assertEqual(report['execution']['unresolved_calls'],1)
        self.assertEqual((self.directory/'state.json').read_bytes(),original)
