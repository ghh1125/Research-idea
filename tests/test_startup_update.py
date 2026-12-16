"""Exercise launch updates against a real local Git remote, without using the network."""
from __future__ import annotations

from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from research_idea import cli, startup_update as update


class EntrypointTests(unittest.TestCase):
    def test_only_interactive_launchers_and_web_check(self):
        with patch.object(update, 'on_start') as startup, patch.object(cli, 'execute', return_value=0), \
                patch('sys.stdin.isatty', return_value=True):
            for args in ([], ['web', '--port', '0'], ['chat'], ['launch']):
                with self.subTest(args=args), patch.object(sys, 'argv', ['research-idea', *args]):
                    self.assertEqual(cli.main(), 0)
                    startup.assert_called_once_with(args or ['chat'])
                    startup.reset_mock()
            for args in (['--no-update'], ['chat', '--no-update'], ['--no-update', 'web'],
                         ['web', '--no-update'], ['launch', '--no-update'], ['doctor'],
                         ['resume', '--project', 'old'], ['demo', '--project', 'scratch']):
                with self.subTest(args=args), patch.object(sys, 'argv', ['research-idea', *args]):
                    self.assertEqual(cli.main(), 0)
            cli.main(['web'])
            startup.assert_not_called()

    def test_offline_opt_out_and_arguments_preserved_on_process_replacement(self):
        with patch.object(update, 'check_checkout', return_value=True) as check, \
                patch.dict(os.environ, RESEARCH_IDEA_AUTO_UPDATE='0'):
            update.on_start(['web'])
            check.assert_not_called()
            os.environ['RESEARCH_IDEA_AUTO_UPDATE'] = '1'
            args = ['web', '--projects', 'a path/带 空格', '--no-browser']
            with patch.object(os, 'execve') as replace, patch.object(subprocess, 'call', return_value=0) as call:
                if os.name == 'nt':
                    with self.assertRaises(SystemExit):
                        update.on_start(args)
                    cmd = call.call_args.args[0]
                else:
                    update.on_start(args)
                    cmd = replace.call_args.args[1]
                self.assertEqual(cmd[0], sys.executable)
                self.assertEqual(cmd[-len(args)-1:], ['--no-update', *args])

    def test_official_repo_only(self):
        for url in ('https://github.com/ghh1125/Research-idea.git', 'git@github.com:ghh1125/research-idea',
                    'ssh://git@ssh.github.com:443/ghh1125/Research-idea.git'):
            self.assertTrue(update.OFFICIAL.fullmatch(url))
        for url in ('https://github.com/fork/Research-idea', 'https://github.com/ghh1125/Research-idea.evil',
                    'https://github.com.example/ghh1125/Research-idea.git', 'file:///tmp/repository'):
            self.assertFalse(update.OFFICIAL.fullmatch(url))

    def test_remote_ref_rejects_wrong_branch_wrong_type_and_invalid_sha(self):
        for ref, kind, sha in (('refs/heads/dev', 'commit', 'a'*40), (update.MAIN, 'tag', 'a'*40),
                               (update.MAIN, 'commit', '--force'), (update.MAIN, 'commit', None)):
            raw = json.dumps({'ref': ref, 'object': {'type': kind, 'sha': sha}}).encode()
            with self.subTest(ref=ref, kind=kind, sha=sha), \
                    patch.object(update, '_git', side_effect=subprocess.TimeoutExpired('git', 2)), \
                    patch.object(update, 'urlopen', return_value=BytesIO(raw)), self.assertRaises(ValueError):
                update._remote_commit(Path.cwd())


@unittest.skipUnless(shutil.which('git'), 'Git is optional for a packaged install')
class CheckoutTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.remote = Path(folder.name, 'upstream')
        self.remote.mkdir()
        self.clone = Path(folder.name, 'test checkout')
        self.git(self.remote, 'init', '-q', '-b', 'main')
        self.toml = '[project]\nname="research-idea"\nversion="2.0.0"\n'
        (self.remote / 'pyproject.toml').write_text(self.toml, encoding='utf-8')
        (self.remote / '.gitignore').write_text('research-projects/\n', encoding='utf-8')
        self.commit(self.remote, 'first')
        self.git(self.remote, 'clone', '-q', str(self.remote), str(self.clone))
        self.origin = self.git(self.clone, 'remote', 'get-url', 'origin')
        self.new = self.commit(self.remote, 'new')
        self.log = []

    def git(self, root, *args):
        return subprocess.check_output(
            ['git', '-c', 'commit.gpgsign=false', '-c', 'user.name=Test', '-c', 'user.email=test@example.org',
             *args], cwd=root, encoding='utf-8').strip()

    def commit(self, root, label):
        (root / 'code.txt').write_text(label, encoding='utf-8')
        self.git(root, 'add', '.')
        self.git(root, 'commit', '-q', '-m', label)
        return self.git(root, 'rev-parse', 'HEAD')

    def check(self):
        with patch.object(update, 'OFFICIAL', re.compile(re.escape(self.origin))):
            return update.check_checkout(self.clone, self.log.append)

    def test_same_version_new_commit_updates_once_and_preserves_research(self):
        data = self.clone / 'research-projects' / 'saved.txt'
        data.parent.mkdir()
        data.write_text('saved', encoding='utf-8')
        with patch.dict(os.environ, GIT_DIR=str(self.remote / '.git'), GIT_WORK_TREE=str(self.remote)):
            self.assertTrue(self.check(), self.log)
        self.assertEqual(self.git(self.clone, 'rev-parse', 'HEAD'), self.new)
        self.assertEqual(data.read_text(), 'saved')
        self.assertFalse(self.check())
        self.assertFalse(self.git(self.clone, 'status', '--porcelain'))

    def test_slow_git_probe_uses_api_but_code_still_must_match_origin(self):
        git = update._git

        def slow_probe(root, *args, **kw):
            if args[0] == 'ls-remote':
                raise subprocess.TimeoutExpired('git', 2)
            return git(root, *args, **kw)

        def response(sha):
            return BytesIO(json.dumps({'ref': update.MAIN, 'object': {'type': 'commit', 'sha': sha}}).encode())

        with patch.object(update, '_git', side_effect=slow_probe), \
                patch.object(update, 'urlopen', side_effect=[TimeoutError(), response('b'*40),
                                                              response(self.new), response(self.new)]) as api:
            self.assertFalse(self.check())
            self.assertFalse(self.check())
            self.assertEqual((self.clone / 'code.txt').read_text(), 'first')
            self.assertTrue(self.check())
            self.assertFalse(self.check())
            self.assertEqual(self.git(self.clone, 'rev-parse', 'HEAD'), self.new)
            request = api.call_args.args[0]
            self.assertEqual(request.full_url, update.PUBLIC_REF)
            self.assertNotIn('Authorization', request.headers)

    def test_successful_git_check_does_not_need_an_api_call(self):
        with patch.object(update, 'urlopen') as api:
            self.assertTrue(self.check())
            self.assertFalse(self.check())
            api.assert_not_called()

    def test_fork_dirty_diverged_and_offline_are_never_overwritten(self):
        self.assertFalse(update.check_checkout(self.clone, self.log.append))
        local = self.clone / 'code.txt'
        local.write_text('mine', encoding='utf-8')
        self.assertFalse(self.check())
        self.assertEqual(local.read_text(), 'mine')
        self.commit(self.clone, 'custom')
        self.assertFalse(self.check())
        self.assertEqual(local.read_text(), 'custom')
        with patch.object(update, '_git', side_effect=subprocess.TimeoutExpired('git', 5)):
            self.assertFalse(self.check())
            self.assertIn('超时', self.log[-1])

    def test_local_branch_and_new_installation_requirements(self):
        self.git(self.clone, 'checkout', '-q', '--detach')
        self.assertFalse(self.check())
        self.assertIn('不在 main', self.log[-1])
        self.git(self.clone, 'checkout', '-q', 'main')
        self.git(self.clone, 'checkout', '-q', '-b', 'development')
        self.assertFalse(self.check())
        self.git(self.clone, 'checkout', '-q', 'main')
        (self.remote / 'pyproject.toml').write_text(self.toml + 'dependencies=["new-dep"]\n', encoding='utf-8')
        self.commit(self.remote, 'next')
        self.assertFalse(self.check())
        self.assertIn('安装要求', self.log[-1])
        self.assertEqual((self.clone / 'code.txt').read_text(), 'first')

    def test_ignored_research_path_collision_is_preserved(self):
        for root in (self.remote, self.clone):
            path = root / 'research-projects' / 'saved.txt'
            path.parent.mkdir()
            path.write_text(root.name, encoding='utf-8')
        self.git(self.remote, 'add', '-f', 'research-projects/saved.txt')
        self.commit(self.remote, 'tracked')
        self.assertFalse(self.check())
        self.assertEqual(path.read_text(), self.clone.name)
