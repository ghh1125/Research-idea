"""Provider contract checks. These tests never use local CLI credentials."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from research_idea.agent_models import (connection_checks, for_stage, model_key, parse_assignment,
                                         validate_choice)
from research_idea.backend_errors import ProviderError
from research_idea.backend_types import BackendError, TaskSpec
from research_idea.backends import AntigravityBackend, make_backend
from research_idea.backends.antigravity import _read_turn
from research_idea.config import DEFAULTS
from research_idea.model_discovery import antigravity_status, provider_catalog


class ProviderTests(unittest.TestCase):
    def test_catalog_returns_real_slugs_and_effort_without_a_model_turn(self):
        output = ('Model  Display name\n\033[1mgemini-4-carbon-high\033[0m\tGemini Carbon (High)\n'
                  'gemini-4-carbon-low   Gemini Carbon (Low)\n'
                  'other-model  Other\n<unsafe>  Ignored\n')
        with patch('research_idea.model_discovery.shutil.which', return_value='/local/agy'), \
                patch('research_idea.backends.common.run_cli', return_value=output) as run:
            reply = provider_catalog(DEFAULTS, 'antigravity')
        self.assertFalse(reply['error'])
        self.assertEqual(run.call_args.args[:2], (['agy', 'models'], ''))
        self.assertEqual([m['id'] for m in reply['models']],
                         ['gemini-4-carbon-high','gemini-4-carbon-low','other-model'])
        self.assertEqual(reply['models'][0]['levels'], ['high'])
        with patch('research_idea.model_discovery.shutil.which', return_value=None):
            reply = provider_catalog(DEFAULTS, 'antigravity')
        self.assertFalse(reply['models'])
        self.assertIn('agy', reply['error'])

    def test_sign_in_checks_discard_identity_and_use_only_exit_code(self):
        with patch('research_idea.model_discovery.shutil.which', return_value='/local/agy'), \
                patch('research_idea.model_discovery.subprocess.run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, stdout='private@example.org')
            self.assertEqual(antigravity_status(), '本机已登录')
            self.assertEqual(run.call_args.args[0], ['agy', 'login', '--status'])
            self.assertEqual(run.call_args.kwargs['stdout'], subprocess.DEVNULL)
            run.return_value = subprocess.CompletedProcess([], 1)
            self.assertIn('agy login', antigravity_status())

    def test_fast_only_changes_codex_service_tier_never_the_designer_or_effort(self):
        from research_idea.backends.cli import _codex_command
        from research_idea.cli import main
        from research_idea.config import load_config
        with tempfile.TemporaryDirectory() as tmp:
            args = ['method', '--project', tmp, '--save-only', '--backend', 'antigravity',
                    '--model', 'gemini-4-carbon-high', '--reasoning-effort', 'high',
                    '--agent-model', 'evidence=codex:gpt-6.3-astra@ultra']
            self.assertEqual(main(args + ['--idea', 'Estimate demand from past usage', '--codex-fast']), 0)
            config = load_config(Path(tmp))
            critique = for_stage(config, 'method_walk')
            self.assertIn('service_tier="fast"', _codex_command(critique))
            self.assertIn('model_reasoning_effort="ultra"', _codex_command(critique))
            self.assertEqual(critique['model'], 'gpt-6.3-astra')
            self.assertEqual(for_stage(config, 'method_minimal')['reasoning_effort'], 'high')
            self.assertEqual(main(args + ['--no-codex-fast']), 0)
            inherited = for_stage(load_config(Path(tmp)), 'method_walk')
            self.assertNotIn('service_tier=', str(_codex_command(inherited)))
            self.assertEqual(inherited['reasoning_effort'], 'ultra')

    def test_separate_reviewers_and_one_turn_structured_stdin(self):
        cfg = dict(DEFAULTS, backend='antigravity', model='gemini-4-carbon-high', reasoning_effort='high')
        cfg.update(parse_assignment(cfg, 'evidence=codex:gpt-6.3-astra@ultra'))
        self.assertEqual(for_stage(cfg, 'method_walk')['reasoning_effort'], 'ultra')
        self.assertEqual(for_stage(cfg, 'method_verify')['backend'], 'codex')
        self.assertEqual(for_stage(cfg, 'method_minimal')['backend'], 'antigravity')
        self.assertNotEqual(model_key(cfg), model_key(for_stage(cfg, 'method_walk')))
        self.assertIs(for_stage(dict_off := dict(cfg, multi_agent=False), 'method_walk'), dict_off)
        self.assertFalse(validate_choice({'backend':'antigravity'})['model'])
        with self.assertRaises(ValueError):
            validate_choice({'backend':'antigravity', 'reasoning_effort':'ultra'})
        with patch('research_idea.agent_models.shutil.which', return_value='/bin/agy'):
            self.assertEqual(connection_checks(cfg)['main']['requirement'], 'agy')
        workspaces = []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            backend = make_backend(cfg, root)
            self.assertIsInstance(backend, AntigravityBackend)
            task = TaskSpec('run','method_minimal','论文第一行\nsecond line',{'type':'object'},root,40)
            def run(argv, packet, cwd, timeout):
                self.assertEqual(argv[0], 'agy')
                self.assertNotIn('--dangerously-skip-permissions', argv)
                self.assertNotIn('-p', argv)
                self.assertEqual(argv[argv.index('--model')+1], cfg['model'])
                self.assertEqual(argv[argv.index('--effort')+1], 'high')
                self.assertNotIn(task.prompt, argv)
                content = json.loads(packet)['message']['content']
                self.assertTrue(content.startswith(task.prompt + '\n'))
                self.assertEqual(json.loads(content.rsplit('\nOUTPUT_SCHEMA:\n', 1)[1]), task.output_schema)
                self.assertEqual(len(packet.splitlines()), 1)
                self.assertNotIn('--json-schema', argv)
                self.assertNotEqual(root, cwd)
                self.assertIn('tools: []', (cwd/'.agents/agents/research-idea.md').read_text())
                workspaces.append(cwd)
                return '{"event":"init"}\n' + json.dumps({'event':'result','result':{
                    'status':'SUCCESS','structured_output':{'ok':1},'usage':{'input_tokens':12}}})
            with patch('research_idea.backends.antigravity.run_cli', side_effect=run):
                answer = backend.generate(task)
            self.assertEqual(answer.output, {'ok':1})
            self.assertEqual(answer.usage['input_tokens'], 12)
        self.assertFalse(workspaces[0].exists())

    def test_interrupted_success_never_commits_partial_output(self):
        for answer in ('', '{"ok":1}'):
            with self.assertRaises(ProviderError) as failure:
                _read_turn(json.dumps({'event': 'result', 'result': {
                    'status': 'SUCCESS', 'response': answer, 'finished_reason': 'print_timeout'}}))
            self.assertEqual(failure.exception.category, 'timeout')

    def test_malformed_extra_or_failed_results_are_not_read_as_success(self):
        envelope = json.dumps({'event':'result','result':{'status':'SUCCESS','response':'{"ok":1}'}})
        self.assertEqual(_read_turn(envelope).output, {'ok':1})
        repeated = json.dumps({'event':'result','result':{'status':'SUCCESS',
                              'response':'{"ok":1}\n{"ok":1}\n', 'num_turns':2}})
        for bad in ('invalid', '{}', repeated, envelope+'\n'+envelope,
                    '{"event":"result","result":{"status":"SUCCESS","structured_output":[]}}'):
            with self.assertRaises(BackendError):
                _read_turn(bad)
        with self.assertRaises(ProviderError) as failure:
            _read_turn('{"event":"result","result":{"status":"ERROR","error":"authentication required"}}')
        self.assertEqual(failure.exception.category, 'auth')
