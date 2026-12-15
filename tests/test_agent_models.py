"""Project-level model routing, credential boundaries and live local catalogue protocol."""
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from research_idea.agent_models import (ROLE_STAGES, api_settings, connection_checks, for_stage, model_key,
                                        parse_assignment, role_update)
from research_idea.backend_types import TaskSpec
from research_idea.backends import make_backend
from research_idea.cli import build_parser, execution_config
from research_idea.config import DEFAULTS, load_config, write_config
from research_idea.model_discovery import provider_catalog


def response(data):
    body = base64.b64encode(json.dumps(data).encode()).decode()
    return {'kind': 'response', 'body_base64': body}


class AgentModelsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.cfg = dict(DEFAULTS, model='writer', reasoning_effort='high', multi_agent=True)

    def test_repeated_flags_round_trip_and_live_inheritance(self):
        write_config(self.path, self.cfg)
        args = build_parser().parse_args(['chat', '--project', str(self.path),
            '--agent-model', 'prior=codex:reader@low', '--agent-model', 'score=claude:sonnet',
            '--agent-model', 'alternative=api:org/model:latest', '--agent-model', 'value=deepseek:test@max'])
        cfg, changed = execution_config(args, self.path)
        self.assertTrue(changed)
        write_config(self.path, cfg)
        loaded = load_config(self.path)
        self.assertEqual(loaded['agent_models'], cfg['agent_models'])
        self.assertEqual(for_stage(loaded, 'review_alternatives')['model'], 'org/model:latest')
        self.assertEqual(for_stage(loaded, 'review_significance')['reasoning_effort'], 'max')
        self.assertEqual(for_stage(loaded, 'review_prior_work')['reasoning_effort'], 'low')
        self.assertEqual(for_stage(loaded, 'score_idea')['reasoning_effort'], '')
        self.assertIs(for_stage(loaded, 'review_tractability'), loaded)
        self.assertIs(for_stage(loaded, 'read_section'), loaded)
        self.assertEqual(loaded['reasoning_effort'], 'high')
        loaded.update(role_update(loaded, 'score', None))
        loaded['model'] = 'new-writer'
        write_config(self.path, loaded)
        self.assertEqual(for_stage(load_config(self.path), 'score_idea')['model'], 'new-writer')
        self.assertEqual(for_stage(loaded, 'review_prior_work')['model'], 'reader')
        self.assertNotIn('[agent_models.score]', (self.path / 'research.toml').read_text())
        args = build_parser().parse_args(['chat', '--project', str(self.path), '--backend', 'claude'])
        other, _ = execution_config(args, self.path)
        self.assertEqual((other['backend'], other['model'], other['reasoning_effort']), ('claude', '', ''))
        self.assertEqual(other['agent_models'], loaded['agent_models'])

    def test_model_ids_do_not_cross_providers_and_demo_stays_offline(self):
        a = dict(self.cfg, backend='openai', reasoning_effort='')
        b = dict(a, backend='deepseek')
        self.assertNotEqual(model_key(a), model_key(b))
        self.assertNotEqual(model_key(self.cfg), model_key({**self.cfg, 'reasoning_effort': 'max'}))
        demo = dict(self.cfg, backend='demo', agent_models={'score': dict(backend='claude')})
        for stage in ROLE_STAGES.values():
            self.assertIs(for_stage(demo, stage), demo)
        self.assertEqual(model_key(a), model_key({**a, 'base_url':'https://other.example'}))

    def test_reject_invalid_roles_credential_fields_and_incompatible_efforts(self):
        write_config(self.path, self.cfg)
        for choices in ([], {'invalid': {}}, {'main': {'backend':'codex'}}, {'prior': None},
                        {'value': {'backend':'api','model':'m','base_url':'https://evil.example'}},
                        {'score': {'backend':'api','model':'m','api_key_env':'OTHER_KEY'}},
                        {'score': {'backend':'codex','model':'bad\nname'}},
                        {'evidence': {'backend':'deepseek','model':'m','reasoning_effort':'ultra'}},
                        {'alternative': {'backend':'claude','reasoning_effort':'high'}}):
            with self.subTest(choices=choices), self.assertRaises(ValueError):
                write_config(self.path, {'agent_models': choices})
        self.assertEqual(load_config(self.path)['model'], 'writer')
        for spec in ('main=inherit', 'prior=openai:default', 'value=api:', 'score=demo:a', 'bad=codex:b'):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                parse_assignment(self.cfg, spec)

    def test_connection_checks_only_allow_empty_credentials_on_loopback(self):
        config = dict(self.cfg, agent_models={'prior': {'backend':'api','model':'r'}}, api_key_env='')
        with patch('research_idea.backends.api._request_once') as request:
            self.assertFalse(connection_checks(config)['prior']['ready'])
            config['base_url'] = 'http://127.0.0.1:8080/v1'
            self.assertTrue(connection_checks(config)['prior']['ready'])
            config['api_key_env'] = 'not-a-valid-variable'
            checks = connection_checks(config)
            self.assertFalse(checks['prior']['ready'])
            self.assertNotIn('not-a-valid-variable', json.dumps(checks))
            request.assert_not_called()

    def test_selected_provider_catalog_only_and_safe_failures(self):
        with patch.dict(os.environ, {'DEEPSEEK_API_KEY':''}), \
                patch('research_idea.backends.api._request_once') as request:
            self.assertIn('DEEPSEEK_API_KEY', provider_catalog(self.cfg, 'deepseek')['error'])
            self.assertEqual([r['id'] for r in provider_catalog(self.cfg, 'claude')['models']],
                             ['sonnet', 'opus', 'haiku'])
            request.assert_not_called()
        with patch.dict(os.environ, {'ANTHROPIC_API_KEY':'fixture-secret'}), \
                patch('research_idea.backends.api._request_once') as request:
            request.side_effect = [
                response({'data':[{'id':'a'},{'id':'ignored id'}],'has_more':True,'last_id':'a/b'}),
                response({'data':[{'id':'b'}, {'id':'a'}, {'id':True}], 'has_more':True, 'last_id':'a/b'})]
            result = provider_catalog(self.cfg, 'anthropic')
            self.assertEqual([item['id'] for item in result['models']], ['a', 'b'])
            url, body, headers, _ = request.call_args.args
            self.assertEqual(url, 'https://api.anthropic.com/v1/models?after_id=a%2Fb')
            self.assertIsNone(body)
            self.assertEqual(headers['x-api-key'], 'fixture-secret')
            self.assertNotIn('Authorization', headers)
            request.side_effect = OSError('fixture-secret')
            failure = provider_catalog(self.cfg, 'anthropic')
            self.assertTrue(failure['error'])
            self.assertNotIn('fixture-secret', json.dumps([failure, result]))

    def test_presets_pair_credentials_with_endpoint_and_preserve_native_formats(self):
        custom = dict(self.cfg, backend='api', base_url='https://custom.example/proxy',
                      api_key_env='OTHER_KEY', model='r', reasoning_effort='')
        task = TaskSpec('t', 'score_idea', 'read', {'type':'object'}, self.path)
        self.assertIs(api_settings(custom), custom)
        for backend, target, env in [('deepseek', 'https://api.deepseek.com', 'DEEPSEEK_API_KEY'),
                                     ('openai', 'https://api.openai.com/v1', 'OPENAI_API_KEY'),
                                     ('anthropic', 'https://api.anthropic.com/v1', 'ANTHROPIC_API_KEY')]:
            routed = dict(custom, backend=backend, reasoning_effort='max' if backend=='deepseek' else '')
            client = make_backend(routed,self.path)
            anthropic = backend == 'anthropic'
            answer = ({'stop_reason':'end_turn', 'content':[{'type':'text','text':'{}'}]} if anthropic
                      else {'choices':[{'finish_reason':'stop','message':{'content':'{}'}}]})
            with self.subTest(backend=backend), patch.dict(os.environ, {env:'expected','OTHER_KEY':'wrong'}), \
                    patch('research_idea.backends.api._request_once') as request:
                item = {'id': 'r', 'effort': {'supported_levels': ['high','low','hidden'], 'default_level':'low'},
                        'private_metadata':'hidden'}
                request.side_effect=[response({'data':[item]}), response(answer)]
                choice = provider_catalog(custom,backend)['models'][0]
                self.assertEqual(choice['id'], 'r')
                self.assertNotIn('hidden', str(choice))
                self.assertEqual(choice['levels'], ['none','high','low'] if backend=='deepseek' else [])
                self.assertEqual(choice['default_effort'], 'low' if backend=='deepseek' else '')
                self.assertEqual(client.generate(task).output, {})
                self.assertEqual(request.call_args_list[0].args[:2], (target+'/models',None))
                url, body, headers, _ = request.call_args.args
                self.assertEqual(url,target+('/messages' if anthropic else '/chat/completions'))
                self.assertEqual(headers, request.call_args_list[0].args[2])
                self.assertIn('expected',str(headers))
                self.assertNotIn('wrong',str(headers))
                if backend == 'deepseek':
                    self.assertEqual(body['response_format']['type'], 'json_object')
                    self.assertIn('JSON Schema', body['messages'][0]['content'])
                    self.assertEqual(body['reasoning_effort'], 'max')
                    self.assertIn('max_tokens', body)
                elif anthropic:
                    self.assertEqual(body['output_config']['format']['schema'], task.output_schema)
                else:
                    self.assertTrue(body['response_format']['json_schema']['strict'])
        self.assertEqual(custom['base_url'], 'https://custom.example/proxy')

    def test_project_api_catalog_uses_real_get_and_does_not_follow_redirects(self):
        paths = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                paths.append((self.path,self.headers.get('Authorization')))
                if self.path=='/proxy/models':
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"data":[{"id":"org/test:latest"}]}')
                else:
                    self.send_response(302)
                    self.send_header('Location','/proxy/models')
                    self.end_headers()

        with HTTPServer(('127.0.0.1',0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                url=f'http://127.0.0.1:{server.server_port}'
                config=dict(self.cfg,api_key_env='',base_url=url+'/proxy/chat/completions')
                self.assertEqual(provider_catalog(config,'api')['models'][0]['id'],'org/test:latest')
                config['base_url']=url+'/redirect'
                self.assertTrue(provider_catalog(config,'api')['error'])
                self.assertEqual(paths,[('/proxy/models',None),('/redirect/models',None)])
            finally:
                server.shutdown()
                thread.join()
