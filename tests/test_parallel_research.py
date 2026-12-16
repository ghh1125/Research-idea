"""Exercise real task scheduling and SQLite with local synthetic model responses."""
from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from research_idea.agent_budget import begin_attempt, finish_attempt, usage
from research_idea.backend_errors import ProviderError
from research_idea.backend_types import BackendError, BackendResult
from research_idea.backends.common import run_cli
from research_idea.cli import build_parser, execution_config
from research_idea.config import DEFAULTS, load_config, write_config
from research_idea.controller import BudgetExhausted, Controller
from research_idea.demo import DemoBackend
from research_idea.model_jobs import cancellation, group_jobs
from research_idea.store import Store


class ParallelTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.store = self.project('primary')
        self.config = dict(DEFAULTS, backend='codex', auto_search=False, team_mode='groups', max_candidates=1)

    def project(self, name):
        store = Store(self.root / name)
        self.addCleanup(store.close)
        store.set('topic', 'When do agents resolve conflicting sources?')
        return store

    def controller(self, respond, **cfg):
        backend = DemoBackend()
        backend.generate = respond
        return Controller(self.store, backend, dict(self.config, **cfg))

    @staticmethod
    def extract(local, index):
        return (yield from local.task_steps('extract', {'paper_id': str(index), 'excerpt': 'Source text.'}))

    def test_independent_work_overlaps_but_delivers_identical_tasks_and_decisions(self):
        # Equal discussion timestamps keep checkpoint IDs equal across projects.
        for module in ('problem_dialogue', 'question_workflow'):
            self.enterContext(patch('research_idea.' + module + '.now', return_value='2026-02-03T11:03:55Z'))

        def run(store, width):
            requests, done = {}, set()
            mutex = threading.Lock()
            sync = {s: threading.Barrier(2, timeout=6) for s in
                    ('group_argument', 'group_exchange', 'group_defense', 'group_contribution')}
            opening = threading.Barrier(3, timeout=6)
            owner = threading.get_ident()

            def record(task):
                with mutex:
                    self.assertNotIn(task.task_id, requests)
                    requests[task.task_id] = task.prompt
                    if task.stage == 'group_defense':
                        self.assertEqual(sum(t.startswith('group_exchange_') for t in done), 2)
                    if task.stage == 'panel_brainstorm':
                        self.assertEqual(sum(t.startswith('group_defense_') for t in done), 2)
                if width > 1:
                    if task.stage in sync:
                        sync[task.stage].wait()
                    if task.stage in ('opening_evidence', 'opening_prior', 'opening_value'):
                        opening.wait()
                result = DemoBackend().generate(task)
                with mutex:
                    done.add(task.task_id)
                return result

            def owner_only(*args):
                self.assertEqual(threading.get_ident(), owner)
                store.get('calls_used')

            config = dict(self.config, group_parallelism=width)
            write_config(store.project, config)
            backend = DemoBackend()
            backend.generate = record
            for advance in (False, True, True):
                controller = Controller(store, backend, config, progress=owner_only, activity=owner_only)
                controller.run_questions(interactive=True, continue_problem=advance)
                self.assertEqual(controller.active_group, 0)
                self.assertIsNone(store.get('agent_running'))
            self.assertEqual(store.get('status'), 'completed')
            self.assertEqual(store.get('calls_used'), len(requests))
            self.assertEqual(sum(row['calls'] for row in usage(store).values()), len(requests))
            return (requests, store.get('group_session'), store.get('problem_reviews'),
                    store.get('research_brief'), store.get('idea_score')['result'])

        sequential = run(self.store, 1)
        parallel = run(self.project('parallel'), 3)
        self.assertEqual(set(sequential[0]), set(parallel[0]))
        self.assertEqual(sequential, parallel)

    def test_budget_reservations_then_resume_with_changed_parallelism(self):
        calls = []
        def respond(task):
            calls.append(task.task_id)
            return BackendResult({'observations': []})

        first = self.controller(respond, group_max_calls=2)
        with self.assertRaises(BudgetExhausted):
            group_jobs(first, range(6), self.extract)
        self.assertEqual(self.store.task_summary(), {'succeeded': 2})
        self.assertEqual(self.store.get('calls_used'), 2)
        self.assertIsNone(self.store.get('agent_running'))
        second = self.controller(respond, group_max_calls=6, group_parallelism=1)
        self.assertEqual(len(group_jobs(second, range(6), self.extract)), 6)
        self.assertEqual(len(calls), len(set(calls)))
        self.assertEqual(self.store.get('calls_used'), 6)

    def test_failure_drains_siblings_and_resume_reuses_their_results(self):
        both = threading.Barrier(2, timeout=6)
        def respond(task):
            both.wait()
            if '"paper_id": "0"' in task.prompt:
                raise BackendError('first failed')
            return BackendResult({'observations': []})

        # Wait for the controller to process the error before releasing its sibling.
        def work(local, index):
            if index == 1:
                release.append(local.stopping)
            return (yield from self.extract(local, index))

        def gated(task):
            result = respond(task)
            self.assertTrue(release[0].wait(6))
            return result

        release = []
        ctrl = self.controller(gated, group_parallelism=2)
        with self.assertRaisesRegex(BackendError, 'first failed'):
            group_jobs(ctrl, range(4), work)
        self.assertEqual(self.store.task_summary(), {'failed': 1, 'succeeded': 1})
        self.assertIsNone(self.store.get('agent_running'))
        ctrl = self.controller(lambda _: BackendResult({'observations': []}))
        group_jobs(ctrl, range(4), self.extract)
        self.assertEqual(self.store.task_summary(), {'succeeded': 4})
        self.assertEqual(self.store.get('calls_used'), 5)

    def test_parallel_retries_are_per_task_and_counted(self):
        counts = {}
        def respond(task):
            counts[task.task_id] = counts.get(task.task_id, 0) + 1
            if counts[task.task_id] == 1:
                raise ProviderError('rate_limit', status=429, transport_attempts=1)
            return BackendResult({'observations': []}, {'transport_attempts': 1})
        with patch('research_idea.retries.RETRY_DELAY_S', 0):
            group_jobs(self.controller(respond), range(3), self.extract)
        self.assertEqual(list(counts.values()), [2, 2, 2])
        self.assertEqual(self.store.get('known_http_attempts'), 6)
        self.assertEqual(usage(self.store)['main']['calls'], 6)
        self.assertIsNone(self.store.get('agent_running'))

    def test_elapsed_usage_live_finish_orphans_and_legacy_recovery(self):
        now = self.enterContext(patch('research_idea.agent_budget.time.time', return_value=10))
        begin_attempt(self.store, self.config, 'g1-lead', 90, task_id='one')
        now.return_value = 14
        begin_attempt(self.store, self.config, 'g3-lead', 9, task_id='two')
        now.return_value = 17
        self.assertEqual(usage(self.store)['g3-lead']['seconds'], 3)
        finish_attempt(self.store, 'one')
        now.return_value = 21
        self.assertEqual(usage(self.store)['g1-lead']['seconds'], 7)
        self.assertEqual(usage(self.store)['g3-lead']['seconds'], 7)
        now.return_value = 40
        self.store.interrupt_running_tasks()
        self.store.interrupt_running_tasks()
        self.assertEqual(usage(self.store)['g3-lead']['seconds'], 9)
        self.store.set('agent_running', {'role': 'g1-lead', 'start': 39, 'timeout': 10})
        self.store.interrupt_running_tasks()
        self.assertEqual(usage(self.store)['g1-lead']['seconds'], 8)
        self.assertIsNone(self.store.get('agent_running'))

    def test_seat_is_charged_until_reply_not_until_owner_drains_it(self):
        ctrl = self.controller(lambda spec: BackendResult({'observations': []}))
        clock = self.enterContext(patch('research_idea.agent_budget.time.time', return_value=10))
        steps = self.extract(ctrl, 0)
        request = next(steps)
        clock.return_value = 13
        reply = Future()
        reply.set_result(request())
        clock.return_value = 42  # Owner was handling a different group's feedback.
        with self.assertRaises(StopIteration):
            steps.send(reply)
        self.assertEqual(usage(self.store)['main']['seconds'], 3)
        self.assertIsNone(self.store.get('agent_running'))

    def test_interruption_before_dispatch_releases_seat_and_preserves_next_mailbox(self):
        ctrl = self.controller(lambda _: self.fail('model must not run'))
        def interrupt(message):
            if '(call ' in message:
                raise KeyboardInterrupt
        ctrl.progress = interrupt
        with self.assertRaises(KeyboardInterrupt):
            group_jobs(ctrl, range(2), self.extract)
        self.assertIsNone(self.store.get('agent_running'))
        ctrl.stopping = threading.Event()
        ctrl.stopping.set()
        with patch('research_idea.classroom_mail.with_messages') as mailbox:
            with self.assertRaisesRegex(BackendError, 'stopped'):
                ctrl.task('group_defense', {})
            mailbox.assert_not_called()
        self.assertEqual(self.store.get('calls_used'), 1)

    def test_cli_budget_setting_and_invalid_values(self):
        args = build_parser().parse_args(['resume', '--project', str(self.store.project),
                                          '--team-mode', 'groups', '--group-parallelism', '2'])
        updated, changed = execution_config(args, self.store.project)
        self.assertTrue(changed)
        write_config(self.store.project, updated)
        self.assertEqual(load_config(self.store.project)['group_parallelism'], 2)
        for bad in (0, 6, 2.5, True, '3'):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'group_parallelism'):
                write_config(self.store.project, {'group_parallelism': bad})
        self.assertEqual(load_config(self.store.project)['group_parallelism'], 2)

    def test_shared_personal_seconds_never_reserved_twice(self):
        ctrl = self.controller(lambda _: BackendResult({'observations': []}),
                               agent_limits={'main': {'max_seconds': 60}})
        def check(local, index):
            self.assertIsNone(local.stopping)
            return (yield from self.extract(local, index))
        group_jobs(ctrl, range(3), check, shared_role='main')
        self.assertEqual(usage(self.store)['main']['calls'], 3)

    def test_background_readings_keep_their_sources_and_survive_a_restart(self):
        together = threading.Barrier(3, timeout=6)
        ids = [f'p{i}' for i in range(3)]
        for key in ids:
            self.store.put('papers', {'id': key, 'title': 'Study ' + key, 'content_kind': 'full_text',
                                      'text': 'Introduction\nUnique observation for source ' + key + '.'})

        def read(task):
            self.assertEqual(task.stage, 'inspect_source')
            together.wait()
            return DemoBackend().generate(replace(task, stage='extract'))

        self.controller(read).orient_papers(ids)
        evidence = self.store.rows('evidence')
        self.assertEqual({e['paper_id'] for e in evidence}, set(ids))
        for e in evidence:
            self.assertIn(e['paper_id'], e['quote'])
        self.assertEqual(self.store.get('question_source_evidence'), sorted(e['id'] for e in evidence))
        self.assertEqual(len(self.store.get('focused_readings')), 3)
        self.controller(self.fail, group_parallelism=1).orient_papers(ids)
        self.assertEqual(self.store.rows('evidence'), evidence)
        self.assertEqual(self.store.get('calls_used'), 3)

    def test_keyboard_interrupt_cancels_siblings_and_leaves_no_background_work(self):
        both = threading.Barrier(2, timeout=6)
        closed = threading.Event()
        def work(local, index):
            def invoke():
                both.wait()
                if not index:
                    raise KeyboardInterrupt
                try:
                    return cancellation().wait(6)
                finally:
                    closed.set()
            return (yield invoke).result()
        ctrl = self.controller(None)
        with self.assertRaises(KeyboardInterrupt):
            group_jobs(ctrl, range(2), work)
        self.assertTrue(closed.is_set())
        self.assertIsNone(cancellation())

    def test_slow_cli_reads_entire_large_prompt_exactly_once(self):
        def work(local, index):
            prompt = '教学与研究' * 50000 + str(index)
            script = 'import sys,time; time.sleep(0.75); s=sys.stdin.buffer.read(); print(len(s))'
            result = (yield lambda: run_cli([sys.executable, '-c', script], prompt, self.root, 8)).result()
            return int(result.strip()), len(prompt.encode())
        for actual, expected in group_jobs(self.controller(None), range(2), work):
            self.assertEqual(actual, expected)

    def test_interruption_stops_a_real_cli_before_its_timeout(self):
        marker = self.root / 'ready'
        finished = threading.Event()

        def abort_after_start():
            deadline = time.monotonic() + 5
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(marker.exists())
            raise KeyboardInterrupt

        def block():
            try:
                script = "from pathlib import Path; import time; Path('ready').touch(); time.sleep(12)"
                return run_cli([sys.executable, '-c', script], 'a' * 500000, self.root, 12)
            finally:
                finished.set()

        def job(local, call):
            return (yield call).result()

        started = time.monotonic()
        with self.assertRaises(KeyboardInterrupt):
            group_jobs(self.controller(None), (block, abort_after_start), job)
        self.assertTrue(finished.is_set())
        self.assertLess(time.monotonic() - started, 9)

    def test_cli_live_progress_names_the_correct_group_and_unlimited_budget(self):
        from research_idea.chat_worker import progress
        with patch('research_idea.chat_worker.event') as event:
            progress('score_idea · 第 3 组 (call 62/∞)')
        self.assertEqual(event.call_args.args[1], '组内独立评分 · 第 3 组 · 模型调用 62/∞')
