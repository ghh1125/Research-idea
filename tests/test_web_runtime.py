"""HTTP and process-boundary tests; synthetic workers never call a model."""
import http.client
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from research_idea.config import load_config, write_config
from research_idea.locking import project_lock
from research_idea.store import Store
from research_idea.web import make_server


WORKER = r'''
import json, sys, time
from pathlib import Path
from research_idea.conversation import append_message
from research_idea.locking import project_lock
from research_idea.store import Store
request = json.load(sys.stdin)
with project_lock(Path(request['project'])):
    store = Store(Path(request['project']))
    mode = request['mode']
    if mode == 'chat':
        append_message(store, 'user', request['message'])
        print(json.dumps({'tag':'thinking','text':'fixture ready'}), flush=True)
        if request['message'] == 'slow':
            store.begin_task('fixture', 'chat')
            time.sleep(30)
        append_message(store, 'assistant', 'synthetic test response')
        print(json.dumps({'tag':'assistant','text':'synthetic test response'}), flush=True)
    elif mode == 'run':
        store.set_many({'status':'awaiting_direction_discussion', 'question_cycle':{'stage':'direction'},
                        'problem_checkpoint':{'kind':'direction','state':'discussing'}})
        print(json.dumps({'tag':'direction','text':'synthetic directions'}), flush=True)
    else:
        store.set_many({'status':'completed', 'problem_checkpoint':{'kind':'problem','state':'confirmed'}})
        print(json.dumps({'tag':'idea','text':'synthetic conclusion'}), flush=True)
    store.close()
'''


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.worker = self.root / 'worker.py'
        self.worker.write_text(WORKER, encoding='utf-8')
        self.start_server()

    def start_server(self):
        self.server = make_server(0, projects=self.root / 'projects', output=self.root / 'results')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.token = self.request('GET', '/api/session')[1]['token']

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=15)
        merged = {'Content-Type':'application/json', 'X-Research-Token':getattr(self, 'token', '')}
        merged.update(headers or {})
        try:
            connection.request(method, path, body=json.dumps(body) if body is not None else None, headers=merged)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def create(self, **kwargs):
        status, project = self.request('POST', '/api/projects', kwargs)
        self.assertEqual(status, 201, project)
        return project

    def get(self, ident):
        status, data = self.request('GET', '/api/projects/' + ident)
        self.assertEqual(status, 200)
        return data

    def action(self, ident, action, **kwargs):
        return self.request('POST', '/api/projects/'+ident+'/actions', {'action':action, **kwargs})

    def wait(self, ident, predicate=lambda p: not p['busy']):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            result = self.get(ident)
            if predicate(result):
                return result
            time.sleep(.05)
        self.fail('worker did not reach expected state')

    def fake_processes(self):
        original = subprocess.Popen
        def launch(args, **kwargs):
            if args[:4] == [sys.executable, '-u', '-m', 'research_idea.chat_worker']:
                args = [sys.executable, '-u', str(self.worker)]
            return original(args, **kwargs)
        return patch('research_idea.web_runtime.subprocess.Popen', side_effect=launch)

    def test_create_persist_and_settings_do_not_expose_credentials(self):
        p = self.create(title='自演化智能体')
        self.assertEqual(p['model'], 'gpt-6-astra')
        self.assertEqual(p['stage'], 0)
        self.assertNotIn('api_key_env', p['config'])
        self.assertTrue(p['config']['multi_agent'])
        self.assertEqual(p['config']['team_mode'], 'single')
        endpoint = '/api/projects/'+p['id']+'/settings'
        for key, value in [('group_parallelism', 2), ('group_max_calls', 0), ('group_max_seconds', 0)]:
            self.assertNotIn(key, p['config'])
            self.assertEqual(self.request('POST', endpoint, {key: value})[0], 400)
        for patch_values in ({'team_mode': 'groups'}, {'agent_limits': {'g1-lead': {'max_calls': 8}}},
                             {'agent_models': {'g1-lead': {'backend': 'codex', 'model': 'hidden'}}}):
            self.assertEqual(self.request('POST', endpoint, patch_values)[0], 400)
        self.assertEqual(load_config(Path(p['path']))['team_mode'], 'single')
        status, changed = self.request('POST', '/api/projects/'+p['id']+'/settings',
                                       {'reasoning_effort':'high', 'max_calls':90, 'multi_agent': True,
                                        'codex_fast': True})
        self.assertTrue(changed['config']['codex_fast'])
        self.assertEqual(self.request('POST', endpoint, {'codex_fast':'false'})[0], 400)
        self.assertEqual(status, 200)
        self.assertTrue(changed['config']['multi_agent'])
        self.assertEqual(self.request('POST', '/api/projects/'+p['id']+'/settings', {'multi_agent':'false'})[0], 400)
        self.assertEqual(changed['config']['reasoning_effort'], 'high')
        self.assertEqual(load_config(Path(p['path']))['max_calls'], 90)
        self.assertEqual(self.request('POST', '/api/projects/'+p['id']+'/settings', {'output_dir':'/escape'})[0], 400)
        self.assertEqual(self.request('POST', '/api/projects/'+p['id']+'/settings', {'max_calls':-1})[0], 400)
        self.assertEqual(load_config(Path(p['path']))['max_calls'], 90)
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.start_server()
        self.assertEqual(self.get(p['id'])['title'], '自演化智能体')
        self.assertEqual(self.get(p['id'])['config']['reasoning_effort'], 'high')
        self.assertTrue(self.get(p['id'])['config']['multi_agent'])

    def test_seminar_sender_and_per_role_limits_survive_reload_without_running_a_worker(self):
        from research_idea.store import now
        p = self.create(title='跨领域问题讨论')
        api = '/api/projects/' + p['id']
        cfg = {'agent_limits': {'main': {'max_calls': 13, 'max_seconds': 1290}}}
        status, changed = self.request('POST', api+'/settings', cfg)
        self.assertEqual(status, 200, changed)
        self.assertEqual(changed['config']['agent_limits'], cfg['agent_limits'])
        self.assertEqual(self.request('POST', api+'/settings', {'agent_limits': {'g6-lead': {'max_calls': -1}}})[0], 400)
        self.assertEqual(self.action(p['id'], 'intervene', message='还没分组', recipient='g1')[0], 409)
        pool = {'background_logic': '领域背景', 'approach_landscape': [],
                'problem_seeds': [{'id': 'one', 'question': '哪条规则更可信？', 'entry_reason': '来源不同'}]}
        checkpoint = {'kind': 'direction', 'state': 'discussing', 'current': pool}
        store = Store(Path(p['path']))
        try:
            store.set_many({'problem_checkpoint': checkpoint, 'question_cycle': {'stage': 'direction', 'created_at': now()},
                            'status': 'awaiting_direction_discussion'})
        finally:
            store.close()
        before = self.get(p['id'])
        box = before['classroom']['mailbox']
        self.assertEqual(['main'], box['targets'])
        args = dict(recipient='main', channel=box['channel'], message='请重点看来源是否独立。')
        self.assertEqual(self.request('POST', api+'/actions', dict(args, action='intervene'),
                                      {'X-Research-Token': 'wrong'})[0], 403)
        for change, code in (({'channel': 'past'}, 409), ({'recipient': 'g5'}, 409), ({'message': 'a'*2001}, 400)):
            self.assertEqual(self.action(p['id'], 'intervene', **{**args, **change})[0], code)
        status, answer = self.action(p['id'], 'intervene', **args)
        self.assertEqual(status, 202, answer)
        after = self.get(p['id'])
        self.assertFalse(after['busy'])
        self.assertTrue(after['can_continue'])
        self.assertEqual(after['messages'], before['messages'])
        self.assertEqual(after['config']['agent_limits'], cfg['agent_limits'])
        notes = after['classroom']['log']
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]['id'], answer['note_id'])
        self.assertEqual(notes[0]['text'], args['message'])
        self.assertTrue(notes[0]['pending'])
        self.assertEqual(notes[0]['delivered'], [])

    def test_model_picker_and_agent_commands_project_bound_no_research(self):
        p = self.create(title='模型分工')
        project = '/api/projects/'+p['id']
        session = self.request('GET', '/api/session')[1]
        self.assertNotIn('group_roles', session)
        self.assertEqual([item['id'] for item in session['roles']],
                         ['main', 'brainstorm', 'prior', 'evidence', 'value', 'alternative', 'score'])
        self.assertIn('deepseek', [item['id'] for item in session['providers']])
        with patch.object(self.server.workspace, 'work') as worker:
            status, reply = self.action(p['id'], 'chat', message='/agent')
            self.assertEqual((status,reply['ui'],reply['panel']), (202,'settings','agents'))
            for command in ('/agent g2-critic', '/agents groups', '/agent g1-lead claude foo'):
                status, reply = self.action(p['id'], 'chat', message=command)
                self.assertEqual(status, 400, reply)
                self.assertIn('多课题组模式已暂停', reply['error'])
            worker.assert_not_called()
            self.assertEqual(self.request('POST', project+'/models', {'backend':'claude'},
                                          {'X-Research-Token':''})[0], 403)
            status, info = self.request('POST', project+'/models', {'backend':'claude'})
            self.assertEqual(status, 200)
            self.assertEqual([item['id'] for item in info['models']], ['sonnet','opus','haiku'])
            with patch.dict(os.environ, {'OPENAI_API_KEY':'not-for-browser'}), \
                    patch('research_idea.backends.api.APIBackend.list_models', return_value=[{'id':'reader'},{'id':'author'}]):
                code, data = self.request('POST', project+'/models', {'backend':'openai'})
                self.assertEqual(code, 200)
                self.assertEqual([item['id'] for item in data['models']], ['author','reader'])
                self.assertNotIn('not-for-browser', json.dumps(data))
            changes = dict(backend='claude',model='opus',multi_agent=True,
                           agent_models={'score': {'backend':'codex','model':'r','reasoning_effort':'high'},
                                         'prior': {'backend':'openai','model':'reader'}})
            status, saved = self.request('POST', project+'/settings', changes)
            self.assertEqual(status, 200, saved)
            self.assertEqual(saved['config']['reasoning_effort'], '')
            self.assertEqual(saved['config']['agent_models']['score'], changes['agent_models']['score'])
            inherited = self.create(inherit=p['id'])
            self.assertEqual(inherited['config'], saved['config'])
            for bad in ({'backend':'demo'}, {'backend':'openai'}, {'agent_models':[]},
                        {'agent_models':{'score':{'backend':'api','model':'m','api_key_env':'OTHER_ENV'}}}):
                self.assertEqual(self.request('POST', project+'/settings', bad)[0], 400)
            for k in ('base_url','api_key_env','codex_bin','model'):
                self.assertEqual(self.request('POST', project+'/models', {'backend':'api',k:'unsafe'})[0], 400)
            self.assertEqual(self.get(p['id'])['config'],saved['config'])
            self.action(p['id'],'chat',message='/agent score inherit')
            self.assertNotIn('score',self.get(p['id'])['config']['agent_models'])
            self.assertIn('score',self.get(inherited['id'])['config']['agent_models'])
            worker.assert_not_called()

    def test_old_groups_are_inactive_and_do_not_transfer_to_a_new_project(self):
        p = self.create(title='旧研究')
        path = Path(p['path'])
        old = dict(load_config(path), team_mode='groups', group_max_calls=24, group_max_seconds=540,
                   agent_models={'g1-lead': {'backend': 'claude', 'model': 'old'}},
                   agent_limits={'g1-lead': {'max_calls': 9}})
        write_config(path, old)
        before = (path / 'research.toml').read_bytes()
        view = self.get(p['id'])
        self.assertEqual((view['config']['team_mode'], view['max_calls'], view['max_seconds']), ('single', 24, 540))
        self.assertEqual(view['config']['agent_models'], {})
        self.assertEqual(view['config']['agent_limits'], {})
        self.assertEqual((path / 'research.toml').read_bytes(), before)
        status, child = self.request('POST', '/api/projects', {'inherit': p['id']})
        self.assertEqual(status, 201, child)
        child_config = load_config(Path(child['path']))
        self.assertEqual(child_config['team_mode'], 'single')
        self.assertEqual(child_config['agent_models'], {})
        self.assertEqual(child_config['agent_limits'], {})
        self.assertEqual(child_config['max_calls'], 24)
        self.assertEqual(self.action(p['id'], 'chat', message='/agent score claude new')[0], 202)
        current = load_config(path)
        self.assertEqual(current['agent_models']['score']['model'], 'new')
        self.assertEqual(current['agent_models']['g1-lead']['model'], 'old')
        self.assertEqual(current['agent_limits'], old['agent_limits'])
        self.assertEqual(current['team_mode'], 'single')

    def test_new_project_inherits_model_assignments_and_review_switch_independently(self):
        p = self.create()
        with patch.object(self.server.workspace, 'work') as worker:
            for change, enabled, model in [
                ({'agent_models': {'score': {'backend':'claude','model':'sonnet'}}}, True, 'sonnet'),
                ({'multi_agent': True}, True, 'sonnet'),
                ({'multi_agent': False, 'agent_models': {'score': {'backend':'claude','model':'opus'}}}, False, 'opus'),
            ]:
                code, saved = self.request('POST', '/api/projects/'+p['id']+'/settings', change)
                self.assertEqual(code, 200, saved)
                p = self.create(inherit=p['id'])
                self.assertEqual(p['config'], saved['config'])
                self.assertEqual(p['config']['multi_agent'], enabled)
                self.assertEqual(p['config']['agent_models']['score']['model'], model)
                self.assertEqual(p['calls'], 0)
            worker.assert_not_called()

    def test_write_requires_same_origin_and_session_token(self):
        self.assertEqual(self.request('POST', '/api/projects', {}, {'X-Research-Token':''})[0], 403)
        self.assertEqual(self.request('POST', '/api/projects', {}, {'Origin':'https://evil.example'})[0], 403)
        self.assertEqual(self.request('POST', '/api/projects', {}, {'Host':'evil.example'})[0], 403)
        self.assertEqual(self.request('POST', '/api/projects', {}, {'Content-Type':'text/plain'})[0], 415)
        self.assertEqual(self.request('GET', '/api/projects/..')[0], 404)
        self.assertEqual(self.request('POST', '/api/projects', {'model':[]})[0], 400)
        self.assertEqual(self.request('POST', '/api/projects', {'effort':'invented'})[0], 400)

    def test_confirm_from_empty_project_and_start_method_through_web(self):
        p = self.create()
        ident = p['id']
        self.assertFalse(p['can_design'])
        with patch.object(self.server.workspace, 'work') as worker:
            self.assertEqual(self.action(ident, 'method')[0], 400)
            code, result = self.action(ident, 'chat', message='/confirm new 一个已经明确的研究问题')
            self.assertEqual(code, 202, result)
            worker.assert_not_called()
            saved = self.get(ident)
            self.assertIn('已经明确', saved['saved_idea'])
            self.assertTrue(saved['can_design'])
            self.assertEqual(saved['confirmed_version'], 1)
            self.assertEqual(saved['calls'], 0)
            self.assertFalse(saved['method'])
            self.assertEqual(self.action(ident, 'method', message='new 不应替换')[0], 400)
        with self.fake_processes():
            self.assertEqual(self.action(ident, 'method')[0], 202)
            self.assertEqual(self.wait(ident)['last_job']['mode'], 'method')

    def test_web_commands_use_shared_settings_without_model_or_conversation(self):
        p = self.create()
        with patch.object(self.server.workspace, 'work') as worker:
            for command in ('/budget max_calls 230', '/date rolling 18 9', '/venues ACL COLM',
                            '/agents on', '/reasoning inherit', '/model inherit', '/topic 我的研究问题'):
                code, result = self.action(p['id'], 'chat', message=command)
                self.assertEqual(code, 202, result)
                self.assertTrue(result['command'].startswith('/'))
                if command == '/agents on':
                    self.assertIn('已开启', result['messages'][0]['text'])
                    self.assertNotIn('multi_agent', result['messages'][0]['text'])
            worker.assert_not_called()
        changed = self.get(p['id'])
        self.assertEqual(changed['title'], '我的研究问题')
        self.assertEqual(changed['config']['max_calls'], 230)
        self.assertTrue(changed['config']['multi_agent'])
        self.assertEqual(changed['config']['strategy_months'], 18)
        self.assertEqual(changed['config']['novelty_months'], 9)
        self.assertEqual(changed['config']['search_venues'], ['ACL', 'COLM'])
        self.assertEqual(changed['config']['model'], '')
        self.assertEqual(changed['calls'], 0)
        self.assertEqual(changed['messages'], [])
        self.assertTrue(any(e['tag'] == 'system' for e in changed['events']))

    def test_invalid_and_path_commands_never_fall_through_to_model(self):
        p = self.create()
        with patch.object(self.server.workspace, 'work') as worker:
            for command in ('/budegt max_calls 7', '/budget max_calls -1', '/date rolling 6 12',
                            '/papers /etc/passwd', '/input /etc/passwd', '/output /outside',
                            '/open ../escape', '/continue wrong', '/venues NOT-A-VENUE'):
                code, result = self.action(p['id'], 'chat', message=command)
                self.assertEqual(code, 400, (command, result))
            worker.assert_not_called()
        changed = self.get(p['id'])
        self.assertEqual(changed['title'], '新的研究')
        self.assertEqual(changed['messages'], [])
        self.assertEqual(changed['config']['max_calls'], 200)

    def test_web_help_navigation_and_new_project_inherit_all_settings(self):
        p = self.create(title='原主题')
        self.action(p['id'], 'chat', message='/budget max_calls 241')
        self.action(p['id'], 'chat', message='/date rolling 20 10')
        self.action(p['id'], 'chat', message='/constraints 只能用 API')
        for command, ui in (('/help', 'help'), ('/intro', 'help'), ('/model', 'model'),
                            ('/papers', 'papers'), ('/report', 'report'), ('/memory', 'memory')):
            code, result = self.action(p['id'], 'chat', message=command)
            self.assertEqual(code, 202, result)
            self.assertEqual(result['ui'], ui)
        self.assertIn('研究设置', self.request('GET', '/api/help')[1]['text'])
        code, result = self.action(p['id'], 'chat', message='/new 新主题')
        self.assertEqual(code, 202, result)
        new = self.get(result['project_id'])
        self.assertEqual(new['title'], '新主题')
        self.assertEqual(new['config']['max_calls'], 241)
        self.assertEqual(new['config']['strategy_months'], 20)
        self.assertEqual(new['config']['constraints'], '只能用 API')
        self.assertEqual(new['calls'], 0)
        self.assertEqual(new['messages'], [])
        self.assertEqual(self.get(p['id'])['title'], '原主题')
        code, opened = self.action(new['id'], 'chat', message='/open ' + p['id'])
        self.assertEqual(code, 202, opened)
        self.assertEqual(opened['project_id'], p['id'])

    def test_slash_run_stop_and_status_use_the_existing_worker(self):
        p = self.create(title='agent learning')
        with self.fake_processes():
            code, result = self.action(p['id'], 'chat', message='/run')
            self.assertEqual(code, 202, result)
            self.assertTrue(result['accepted'])
            self.wait(p['id'], lambda data: data['can_continue'] and not data['busy'])
            self.assertEqual(self.action(p['id'], 'chat', message='slow')[0], 202)
            self.assertEqual(self.action(p['id'], 'chat', message='/status')[0], 202)
            # Mutations remain blocked while the worker owns the project.
            self.assertEqual(self.action(p['id'], 'chat', message='/budget max_calls 1')[0], 409)
            self.assertEqual(self.action(p['id'], 'chat', message='/stop')[0], 202)
            self.wait(p['id'])

    def test_selected_files_import_atomically_without_running_a_model(self):
        p = self.create()
        route = '/api/projects/'+p['id']+'/attachments'
        encoded = base64.b64encode('论文正文内容'.encode()).decode()
        with patch.object(self.server.workspace, 'work') as worker:
            code, result = self.request('POST', route, {'files':[{'name':'论文.md','data':encoded}]})
            self.assertEqual(code, 200, result)
            self.assertEqual(result['imported'], 1)
            worker.assert_not_called()
        snapshot = self.get(p['id'])
        self.assertEqual(snapshot['papers'][0]['title'], '论文')
        self.assertEqual(snapshot['calls'], 0)
        self.assertEqual(snapshot['messages'], [])
        original = snapshot['papers']
        for files in ([{'name':'../outside.txt','data':encoded}], [{'name':'x.txt','data':'not base64'}],
                      [{'name':'a.md','data':encoded}, {'name':'bad.json','data':encoded}],
                      [{'name':'run.py','data':encoded}]):
            code, result = self.request('POST', route, {'files':files})
            self.assertEqual(code, 400, result)
            self.assertEqual(self.get(p['id'])['papers'], original)
        self.assertEqual(self.request('POST', route, {'files':[]}, {'X-Research-Token':''})[0], 403)

    def test_web_exposes_skimmed_papers_without_claiming_body_reading(self):
        p = self.create(title='A focused research question')
        store = Store(Path(p['path']))
        try:
            store.set('literature_landscape', {'key': 'skim-v1', 'sources': [
                {'id': 'skim-only', 'title': 'An adjacent approach', 'abstract': 'A source abstract.',
                 'content_kind': 'abstract', 'url': 'https://example.org/paper'}],
                'notes': [{'paper_id': 'skim-only', 'claimed_progress': 'An author claim.'}], 'overview': {}})
        finally:
            store.close()
        snapshot = self.get(p['id'])
        self.assertEqual(snapshot['paper_count'], 1)
        self.assertEqual(snapshot['papers'][0]['content_kind'], 'abstract')
        self.assertEqual(snapshot['papers'][0]['url'], 'https://example.org/paper')
        self.assertEqual(snapshot['evidence'], [])
        self.assertEqual(snapshot['literature_landscape']['notes'][0]['claimed_progress'], 'An author claim.')
        _, result = self.action(p['id'], 'chat', message='/status')
        self.assertIn('论文：1', result['messages'][0]['text'])

    def test_project_list_counts_abstracts_and_full_papers_once_without_loading_bodies(self):
        project = self.create(title='对话中的证据')
        store = Store(Path(project['path']))
        try:
            store.set('literature_landscape', {'sources': [{'id': 'p0'}, {'id': 'p1'}]})
            store.put('papers', {'id': 'p1', 'title': 'Original', 'url': 'https://example.org/p1'})
            store.put('papers', {'id': 'p2', 'title': 'Other paper'})
            store.replace_evidence('p1', [{'id': 'ev_abcdef123456', 'paper_id': 'p1', 'quote': 'Evidence'}])
            store.set('chat_messages', [{'role': role, 'content': 'ev_abcdef123456'}
                                        for role in ('user', 'assistant')])
        finally:
            store.close()
        with patch.object(Store, 'rows', side_effect=AssertionError('loaded papers on the sidebar')):
            summaries = self.server.workspace.list_projects()
        self.assertEqual(summaries[0]['paper_count'], 3)
        p = self.get(project['id'])
        self.assertEqual(p['paper_count'], 3)
        self.assertEqual(p['messages'][0]['content'], 'ev_abcdef123456')
        self.assertNotIn('display_text', p['messages'][0])
        self.assertEqual(p['messages'][1]['display_text'], '[Original](https://example.org/p1)')

    def test_web_reads_questions_sources_and_saved_reviews_without_running_a_worker(self):
        p = self.create(title='新的研究')
        self.assertTrue(p['has_topic'])
        self.assertEqual(p['review_notes'], [])
        review = {'cross_case_insight': '需要另一种观察', 'findings': [{
            'opportunity_id': 'seed_1', 'question': '问题甲', 'upside': '收益',
            'challenge': '机会成本', 'implication': '保留原问题', 'reading_question': '哪些条件',
            'sources': [{'paper_id': 'a', 'relation': 'lead', 'evidence_ids': []}]
        }]}
        pool = {'background_logic': '领域背景',
                'approach_landscape': [{'name': '路径一', 'principle': '原理',
                                        'achieved_progress': '进展', 'paper_ids': ['a']}],
                'problem_seeds': [{'id': 'seed_1', 'question': '问题甲', 'entry_reason': '缘由'}]}
        checkpoint = {'kind': 'direction', 'state': 'discussing', 'current': pool,
                      'research_intent': {'mode': 'refine'}}
        store = Store(Path(p['path']))
        try:
            store.set_many({'literature_landscape': {'sources': [{
                'id': 'a', 'title': 'Paper A', 'venue': 'ACL', 'doi': '10.1234/abc',
                'content_kind': 'abstract'}]},
                'problem_checkpoint': checkpoint, 'status': 'awaiting_direction_discussion',
                'calls_used': 7, 'problem_reviews': {'review_prior_work': review},
                'research_brief': {'title': '上次主张', 'research_claim': '不能提前显示'}})
        finally:
            store.close()
        with patch.object(self.server.workspace, 'work') as worker:
            p = self.get(p['id'])
            worker.assert_not_called()
        self.assertIsNone(p['brief'])
        self.assertEqual(p['calls'], 7)
        self.assertTrue(p['discussion']['focused'])
        self.assertEqual(p['discussion']['questions'][0]['reason'], '缘由')
        self.assertEqual(p['papers'][0]['venue'], 'ACL')
        self.assertEqual(p['discussion']['approaches'][0]['sources'], [p['papers'][0]['citation']])
        self.assertEqual(len(p['review_notes']), 1)
        self.assertIn('https://doi.org/10.1234/abc', p['review_notes'][0]['text'])
        self.assertIn('机会成本', p['review_notes'][0]['text'])
        self.assertNotIn('seed_1', p['review_notes'][0]['text'])
        store = Store(Path(p['path']))
        try:
            checkpoint['state'] = 'confirmed'
            store.set_many({'problem_checkpoint': checkpoint, 'status': 'completed',
                            'research_brief': {'title': '当前主张', 'research_claim': '最终内容',
                                               'closest_work_ids': ['a'], 'not_public': 'omit'},
                            'problem_reviews': {'review_tractability': review, 'review_prior_work': review}})
        finally:
            store.close()
        p = self.get(p['id'])
        self.assertEqual([r['stage'] for r in p['review_notes']], ['review_prior_work', 'review_tractability'])
        self.assertEqual(p['brief']['research_claim'], '最终内容')
        self.assertEqual(p['brief']['idea_card']['idea'], '最终内容')
        self.assertEqual(p['brief']['sources'], [p['papers'][0]['citation']])
        self.assertNotIn('not_public', p['brief'])
        self.assertNotIn('brief', self.request('GET', '/api/projects')[1]['projects'][0])

    def test_discussion_run_continue_and_reload_use_real_project_state(self):
        p = self.create()
        ident = p['id']
        self.assertEqual(self.action(ident, 'run')[0], 400)
        self.assertEqual(self.action(ident, 'continue')[0], 400)
        with self.fake_processes():
            self.assertEqual(self.action(ident, 'chat', message='self evolving agents')[0], 202)
            p = self.wait(ident)
            self.assertEqual(p['title'], 'self evolving agents')
            self.assertEqual([m['role'] for m in p['messages']], ['user','assistant'])
            self.assertEqual(self.action(ident, 'run')[0], 202)
            p = self.wait(ident)
            self.assertEqual(p['stage'], 2)
            self.assertTrue(p['can_continue'])
            self.assertEqual(p['steps'][1]['state'], 'complete')
            self.assertEqual(self.action(ident, 'run')[0], 400)
            self.assertEqual(self.action(ident, 'continue')[0], 202)
            p = self.wait(ident)
            self.assertEqual(p['status'], 'completed')
            self.assertTrue(all(s['state']=='complete' for s in p['steps']))
            self.assertTrue(any(e['tag']=='idea' for e in p['events']))

    def test_regrade_across_real_process_and_http_boundaries(self):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from research_idea.config import write_config
        from research_idea.controller import Controller
        from research_idea.demo import DemoBackend
        from research_idea.idea_score import assess_idea
        p = self.create(title='Can we distinguish these explanations?')
        ident, path = p['id'], Path(p['path'])
        store = Store(path)
        try:
            cfg = dict(load_config(path), auto_search=False)
            controller = Controller(store, DemoBackend(), cfg)
            controller.run_questions()
            assess_idea(controller)
            # Replay the original on-wire schema, before the UI turns the score into an integer.
            answer = json.loads(store.db.execute("SELECT output FROM tasks WHERE stage='score_idea'").fetchone()[0])
            original = store.get('research_brief')
            calls = store.get('calls_used')
        finally:
            store.close()
        answer['rationale'] = 'This assessment came from the local API.'
        received = []
        class LocalScorer(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                received.append((self.path, self.headers.get('Authorization'), body))
                result = {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(answer)}}]}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())

        with HTTPServer(('127.0.0.1', 0), LocalScorer) as local:
            write_config(path, {**cfg, 'api_key_env': '', 'base_url': f'http://127.0.0.1:{local.server_port}/v1'})
            thread = threading.Thread(target=local.serve_forever, daemon=True)
            thread.start()
            try:
                self.assertEqual(self.action(ident, 'chat', message='/agent score api reviewer-v2')[0], 202)
                before = self.get(ident)['brief']['score']
                self.assertIn('Codex', before['model'])
                self.assertTrue(before['can_regrade'])
                for command, text in [('/why', original['assessment']['judgment']),
                                      ('/why score', answer['assessment']['assumption'])]:
                    code, reply = self.action(ident, 'chat', message=command)
                    self.assertEqual(code, 202)
                    self.assertIn(text, reply['messages'][0]['text'])
                self.assertEqual(self.get(ident)['calls'], calls)
                self.assertEqual(self.action(ident, 'chat', message='/score')[0], 202)
                self.assertEqual(received, [])
                self.assertEqual(self.action(ident, 'chat', message='/score run')[0], 202)
                after = self.wait(ident)
                self.assertEqual(after['last_job']['state'], 'done', after['events'][-2:])
                self.assertEqual(after['brief']['research_claim'], original['research_claim'])
                self.assertEqual(after['calls'], calls+1)
                self.assertIn('reviewer-v2', after['brief']['score']['model'])
                self.assertFalse(after['brief']['score']['can_regrade'])
                self.assertIn(answer['rationale'], after['report'])
                route = '/api/projects/' + ident
                compact = self.request('GET', route + '?compact=1')[1]
                self.assertEqual(compact['report'], '')
                self.assertEqual(compact['brief']['idea_card'], after['brief']['idea_card'])
                self.assertEqual(self.request('GET', route + '/report')[1]['report'], after['report'])
                self.assertEqual(self.action(ident, 'chat', message='/score run')[0], 202)
                self.assertEqual(self.wait(ident)['calls'], calls+1)
                self.assertEqual(len(received), 1)
                endpoint, auth, body = received[0]
                self.assertEqual((endpoint, auth, body['model']), ('/v1/chat/completions', None, 'reviewer-v2'))
                self.assertTrue(body['response_format']['json_schema']['strict'])
                self.assertNotIn('review_decision', body['messages'][-1]['content'])
            finally:
                local.shutdown()
                thread.join()

    def test_score_action_and_slash_command_use_real_worker_without_rerunning_selection(self):
        from research_idea.controller import Controller
        from research_idea.demo import DemoBackend
        p = self.create(title='Which explanation is plausible?')
        ident, path = p['id'], Path(p['path'])
        self.assertEqual(self.action(ident, 'score')[0], 400)
        store = Store(path)
        try:
            cfg = dict(load_config(path), auto_search=False, multi_agent=False)
            Controller(store, DemoBackend(), cfg).run_questions()
            original = store.get('research_brief')
            calls = store.get('calls_used')
        finally:
            store.close()
        # Use the real JSON protocol, project lock, report export and score worker.
        # Replace only the external model client in the subprocess.
        self.worker.write_text("""
from research_idea import chat_worker
from research_idea.demo import DemoBackend
chat_worker.make_backend = lambda *args: DemoBackend()
raise SystemExit(chat_worker.main())
""", encoding='utf-8')
        with self.fake_processes():
            self.assertEqual(self.action(ident, 'score')[0], 202)
            p = self.wait(ident)
            self.assertEqual(p['last_job']['state'], 'done', p['events'][-1:])
            self.assertEqual(p['calls'], calls + 1)
            self.assertEqual(p['brief']['research_claim'], original['research_claim'])
            self.assertEqual(len(p['brief']['score']['dimensions']), 4)
            self.assertIn('Idea 评分', p['report'])
            for command in ('/score', '/score run'):
                status, reply = self.action(ident, 'chat', message=command)
                self.assertEqual(status, 202)
                self.assertIn('最强异议', reply['messages'][0]['text'])
            self.assertEqual(self.get(ident)['calls'], calls + 1)
            self.assertEqual(self.action(ident, 'chat', message='为什么给了这个分数？')[0], 202)
            reopened = self.wait(ident)
            self.assertEqual(reopened['last_job']['state'], 'done', reopened['events'][-1:])
            self.assertTrue(reopened['can_continue'])
            self.assertIsNone(reopened['brief'])
            self.assertNotIn('Idea 评分 ·', reopened['report'])
            self.assertEqual(self.action(ident, 'score')[0], 400)

    def test_stop_rejects_duplicate_run_and_preserves_messages_and_time(self):
        ident = self.create()['id']
        with self.fake_processes():
            self.assertEqual(self.action(ident, 'chat', message='slow')[0], 202)
            self.wait(ident, lambda p: any(e['tag']=='thinking' for e in p['events']))
            self.assertEqual(self.action(ident, 'chat', message='duplicate')[0], 409)
            self.assertEqual(self.request('POST', '/api/projects/'+ident+'/settings', {'model':'gpt-6-astra'})[0], 409)
            self.assertEqual(self.action(ident, 'stop')[0], 200)
            p = self.wait(ident)
            self.assertEqual(p['last_job']['state'], 'stopped')
            self.assertEqual(p['messages'][0]['content'], 'slow')
            self.assertGreater(p['elapsed'], 0)
            self.assertTrue(any(e['tag']=='stopped' for e in p['events']))
            with project_lock(Path(p['path'])):
                pass

    def test_existing_cli_checkpoint_is_read_without_advancing(self):
        p = self.create(title='existing CLI research')
        store = Store(Path(p['path']))
        store.set_many({'status':'awaiting_problem_discussion', 'calls_used':12,
                        'problem_checkpoint':{'kind':'problem','state':'discussing','created_at':'2026-11-02T00:00:00Z'}})
        store.close()
        p = self.get(p['id'])
        self.assertEqual(p['stage'], 4)
        self.assertEqual(p['calls'], 12)
        self.assertEqual(p['checkpoint_time'], '2026-11-02T00:00:00Z')
        self.assertTrue(p['can_continue'])
        with project_lock(Path(p['path'])):
            p = self.get(p['id'])
            self.assertTrue(p['external'])
            self.assertEqual(self.action(p['id'], 'chat', message='busy')[0], 409)

    def test_workspace_root_is_owned_by_only_one_server(self):
        with self.assertRaises(RuntimeError):
            make_server(0, projects=self.root / 'projects')

    def test_concurrent_readers_do_not_report_each_other_as_external_workers(self):
        p = self.create()
        with ThreadPoolExecutor(max_workers=6) as pool:
            snapshots = list(pool.map(lambda _: self.server.workspace.snapshot(p['id']), range(36)))
        self.assertFalse(any(p['busy'] for p in snapshots))

    def test_pin_trash_restore_keep_original_records_and_order(self):
        first = self.create(title='keep my research')
        second = self.create(title='newer research')
        self.assertEqual(self.request('POST', '/api/projects/'+first['id']+'/actions', {'action':'pin','pinned':True})[0], 200)
        projects = self.request('GET', '/api/projects')[1]['projects']
        self.assertEqual(projects[0]['id'], first['id'])
        self.assertTrue(projects[0]['pinned'])
        self.assertEqual(self.action(first['id'], 'archive')[0], 200)
        self.assertFalse(Path(first['path']).exists())
        self.assertEqual(self.request('GET', '/api/trash')[1]['projects'][0]['title'], 'keep my research')
        self.assertEqual(self.request('GET', '/api/projects/'+first['id'])[0], 404)
        status, restored = self.request('POST', '/api/trash/'+first['id']+'/restore', {})
        self.assertEqual(status, 200)
        self.assertEqual(restored['title'], 'keep my research')
        self.assertTrue(restored['pinned'])
        self.assertEqual(self.request('GET', '/api/trash')[1]['projects'], [])
        self.assertTrue(Path(second['path']).is_dir())
        with project_lock(Path(first['path'])):
            self.assertEqual(self.action(first['id'], 'archive')[0], 409)


if __name__ == '__main__':
    unittest.main()
