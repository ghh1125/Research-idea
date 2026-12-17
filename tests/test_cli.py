"""End-to-end offline CLI and interrupted-project recovery tests."""
from __future__ import annotations

import json
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir, redirect_stdout, redirect_stderr
from unittest.mock import patch

from research_idea.cli import collect_paper_files, import_papers, main
from research_idea.config import DEFAULTS, load_config, write_config
from research_idea.controller import Controller, BudgetExhausted, select_excerpt, make_evidence
from research_idea.demo import DEMO_PAPERS, DEMO_TOPIC, DemoBackend
from research_idea.literature import LiteratureError
from research_idea.locking import project_lock
from research_idea.store import Store

ROOT = Path(__file__).resolve().parents[1]


class CLIIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "project"

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, *args):
        if args[0] in {'demo', 'run', 'resume', 'start', 'init', 'export'} and '--output' not in args:
            args = (*args, '--output', self.project.parent / 'results')
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        return subprocess.run([sys.executable, "-m", "research_idea", *map(str, args)], env=env,
                              capture_output=True, text=True, timeout=20)

    def test_demo_and_resume_are_explicit_and_do_not_repeat_calls(self):
        first = self.call("demo", "--project", self.project)
        self.assertEqual(first.returncode, 0, first.stderr)
        report = json.loads(Path(json.loads(first.stdout)["json"]).read_text())
        self.assertTrue(report["demo"])
        self.assertEqual(report['workflow'], 'question')
        self.assertEqual(report['status'], 'completed')
        self.assertEqual(report['candidates'], [])
        brief = report['research_brief']
        self.assertTrue(all(brief[field] for field in ('background', 'existing_methods', 'problem',
            'motivation', 'research_claim', 'why_priority')))
        choices = report['problem_model']['selected_problems']
        self.assertTrue(choices)
        self.assertEqual(report['question_brief_provenance']['selected_problems'], choices)
        self.assertTrue(brief['evidence_ids'])
        self.assertLessEqual(set(brief['evidence_ids']), {e['id'] for e in report['evidence']})
        self.assertLessEqual(set(brief['closest_work_ids']), {p['id'] for p in report['papers']})
        self.assertIn("合成演示", Path(json.loads(first.stdout)["report"]).read_text())
        second = self.call("resume", "--project", self.project)
        self.assertEqual(second.returncode, 0, second.stderr)
        resumed = json.loads(Path(json.loads(second.stdout)["json"]).read_text())
        self.assertEqual(json.loads(first.stdout)["report"], json.loads(second.stdout)["report"])
        self.assertEqual(resumed["calls_used"], report["calls_used"])
        self.assertEqual(resumed['research_brief'], brief)
        self.assertEqual(resumed['question_brief_provenance'], report['question_brief_provenance'])

    def test_group_launch_is_rejected_before_setup_or_model_access(self):
        for name in ('start', 'run', 'resume', 'chat', 'demo'):
            with self.subTest(name=name):
                result = self.call(name, '--project', self.project, '--team-mode', 'groups')
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('多课题组模式已暂停', result.stderr)
                self.assertFalse(self.project.exists())
                help_page = self.call(name, '--help')
                self.assertEqual(help_page.returncode, 0)
                self.assertNotIn('--team-mode', help_page.stdout)
                self.assertNotIn('--group-parallelism', help_page.stdout)
        answer = self.call('demo', '--project', self.project, '--team-mode', 'single')
        self.assertEqual(answer.returncode, 0, answer.stderr)
        single = json.loads(Path(json.loads(answer.stdout)['json']).read_text())
        self.assertTrue(single['demo'])
        self.assertFalse(single['group_session'])
        self.assertTrue(single['brainstorm'])

    def test_legacy_group_resume_uses_one_team_and_finite_budgets_without_editing_settings(self):
        self.project.mkdir()
        write_config(self.project, dict(DEFAULTS, backend='demo', team_mode='groups', auto_search=False,
                                        group_max_calls=90, group_max_seconds=0))
        store = Store(self.project)
        try:
            store.set_many({'topic': DEMO_TOPIC, 'demo': True})
            import_papers(store, DEMO_PAPERS)
        finally:
            store.close()
        config_path = self.project / 'research.toml'
        original = config_path.read_bytes()
        cfg = load_config(self.project)
        self.assertEqual((cfg['team_mode'], cfg['max_calls'], cfg['max_seconds']), ('single', 90, 18000))
        self.assertEqual(config_path.read_bytes(), original)
        answer = self.call('resume', '--project', self.project)
        self.assertEqual(answer.returncode, 0, answer.stderr)
        report = json.loads(Path(json.loads(answer.stdout)['json']).read_text())
        self.assertTrue(report['brainstorm'])
        self.assertTrue(report['idea_score'])
        self.assertFalse(report['group_session'])
        store = Store(self.project, readonly=True)
        try:
            self.assertFalse(any(task['stage'].startswith(('group_', 'opening_', 'panel_'))
                                 for task in store.db.execute('SELECT stage FROM tasks')))
        finally:
            store.close()

    def test_new_source_rebuilds_question_cycle_without_losing_archive(self):
        self.assertEqual(self.call("demo", "--project", self.project).returncode, 0)
        store = Store(self.project)
        try:
            original_cycle = store.get('question_cycle')
            original_brief = store.get('research_brief')
            original_score = store.get('idea_score')
            original_provenance = store.get('question_brief_provenance')
            original_calls = store.get('calls_used')
        finally:
            store.close()
        notes = self.project.parent / "new.txt"
        notes.write_text("This additional synthetic note describes a new diagnostic control.\nNo real experiment has been performed.")
        added = self.call("add", "--project", self.project, notes)
        self.assertEqual(added.returncode, 0, added.stderr)
        result = self.call("resume", "--project", self.project)
        self.assertEqual(result.returncode, 0, result.stderr)
        store = Store(self.project)
        try:
            self.assertEqual(len(store.rows("papers")), 3)
            cycle_archives = [json.loads(row[0]) for row in store.db.execute(
                "SELECT payload FROM events WHERE kind='question_cycle_archived'")]
            brief_archives = [json.loads(row[0]) for row in store.db.execute(
                "SELECT payload FROM events WHERE kind='research_brief_archived'")]
            self.assertEqual(cycle_archives, [original_cycle])
            self.assertEqual(brief_archives, [{'research_brief': original_brief,
                                              'provenance': original_provenance, 'idea_score': original_score}])
            self.assertNotEqual(store.get('question_cycle')['source_key'], original_cycle['source_key'])
            self.assertEqual(store.get('question_cycle')['stage'], 'completed')
            self.assertTrue(store.get('research_brief')['research_claim'])
            self.assertGreater(store.get('calls_used'), original_calls)
        finally:
            store.close()

    def test_unknown_project_and_topic_conflict_are_errors(self):
        self.assertNotEqual(self.call("status", "--project", self.project).returncode, 0)
        self.assertEqual(self.call("init", "topic A", "--project", self.project).returncode, 0)
        conflict = self.call("init", "topic B", "--project", self.project)
        self.assertNotEqual(conflict.returncode, 0)
        self.assertIn("different topic", conflict.stderr)

    def test_bad_config_fails_before_backend(self):
        self.call("init", "topic A", "--project", self.project)
        (self.project / "research.toml").write_text('unknown_key = "bad"\n')
        result = self.call("run", "--project", self.project, "--no-search")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unknown configuration", result.stderr)

    def test_batch_codex_allows_long_comparisons_but_keeps_saved_timeouts(self):
        for suffix, backend, expected in [('codex', 'codex', 1200), ('api', 'api', 180)]:
            project = self.project / suffix
            args = ('start', 'Topic', '--project', project, '--backend', backend, '--setup-only')
            result = self.call(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(load_config(project)['timeout_s'], expected)
            self.assertEqual(self.call(*args, '--timeout-s', '123').returncode, 0)
            self.assertEqual(self.call(*args).returncode, 0)
            self.assertEqual(load_config(project)['timeout_s'], 123)

    def test_topic_file_and_run_options_persist_without_model_call(self):
        topic = self.project.parent / 'brief.txt'
        topic.write_text('环境设计\n比较规则辨识与随机覆盖。', encoding='utf-8')
        result = self.call('start', '--topic-file', topic, '--project', self.project,
                           '--model', 'gpt-6.1-sol', '--reasoning-effort', 'high',
                           '--constraints', '资源未知；先做小规模验证', '--max-papers', '6',
                           '--max-candidates', '1', '--max-rounds', '2', '--max-calls', '60',
                           '--max-seconds', '6600', '--timeout-s', '600', '--multi-agent', '--setup-only')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)['model_invoked'])
        cfg = load_config(self.project)
        self.assertEqual((cfg['model'], cfg['reasoning_effort'], cfg['timeout_s']), ('gpt-6.1-sol', 'high', 600))
        self.assertEqual(cfg['max_calls'], 60)
        self.assertTrue(cfg['multi_agent'])
        store = Store(self.project)
        try:
            self.assertEqual(store.get('topic'), topic.read_text())
            self.assertEqual(store.get('calls_used', 0), 0)
        finally:
            store.close()
        reset = self.call('start', '--topic-file', topic, '--project', self.project,
                          '--reasoning-effort', 'inherit', '--setup-only')
        self.assertEqual(reset.returncode, 0, reset.stderr)
        self.assertEqual(load_config(self.project)['reasoning_effort'], '')

    def test_topic_file_conflict_and_noninteractive_launch_fail_without_project(self):
        topic = self.project.parent / 'brief.txt'
        topic.write_text('研究方向', encoding='utf-8')
        result = self.call('start', 'another topic', '--topic-file', topic, '--project', self.project, '--setup-only')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('not both', result.stderr)
        result = self.call('launch', '--project', self.project, '--setup-only')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('interactive terminal', result.stderr)
        self.assertFalse(self.project.exists())

    def test_interactive_launcher_saves_selected_inputs_and_budget(self):
        # Topic, model selection, custom ID, effort, end papers, source, constraints, budget.
        answers = ['环境如何促进 agent 学习', '3', 'account-model', 'high', '', '3', '两周', '1']
        output = io.StringIO()
        with patch('sys.stdin.isatty', return_value=True), patch('builtins.input', side_effect=answers), redirect_stdout(output), redirect_stderr(io.StringIO()):
            result = main(['launch', '--project', str(self.project), '--setup-only'])
        self.assertEqual(result, 0, output.getvalue())
        cfg = load_config(self.project)
        self.assertEqual(cfg['model'], 'account-model')
        self.assertEqual(cfg['reasoning_effort'], 'high')
        self.assertFalse(cfg['auto_search'])
        self.assertEqual((cfg['max_papers'], cfg['max_rounds'], cfg['timeout_s']), (6, 2, 1200))

    def test_interactive_eof_does_not_create_project(self):
        with patch('sys.stdin.isatty', return_value=True), patch('builtins.input', side_effect=EOFError), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(main(['launch', '--project', str(self.project)]), 1)
        self.assertFalse(self.project.exists())

    def test_interactive_search_defaults_to_rolling_and_explicit_dates_stay_fixed(self):
        for suffix, extra, answers, expected in [
            ('rolling', [], ['topic', '1', '4', '', '1', '1', '', '1'], 'rolling'),
            ('fixed', ['--since', '2026-01-01', '--until', '2026-10-01'],
             ['topic', '1', '4', '', '1', '', '1'], 'fixed'),
        ]:
            project = self.project / suffix
            with patch('sys.stdin.isatty', return_value=True), patch('builtins.input', side_effect=answers), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(main(['launch', '--project', str(project), '--setup-only', *extra]), 0)
            cfg = load_config(project)
            self.assertEqual(cfg['search_date_mode'], expected)
            self.assertEqual((cfg['strategy_months'], cfg['novelty_months']), (12, 6))
            if expected == 'fixed':
                self.assertEqual((cfg['search_since'], cfg['search_until']), ('2026-01-01', '2026-10-01'))
            self.assertEqual(cfg['conference_policy'], 'window' if expected == 'fixed' else 'latest')

    def test_launcher_binary_default_preserves_saved_and_explicit_selection(self):
        with patch.dict(os.environ, {'RESEARCH_IDEA_CODEX_BIN': '/tmp/local-codex-wrapper'}), redirect_stdout(io.StringIO()):
            self.assertEqual(main(['start', 'topic', '--project', str(self.project), '--setup-only']), 0)
            self.assertEqual(load_config(self.project)['codex_bin'], str(Path('/tmp/local-codex-wrapper').resolve()))
            cfg = load_config(self.project)
            cfg['codex_bin'] = '/tmp/saved-codex'
            write_config(self.project, cfg)
            self.assertEqual(main(['start', 'topic', '--project', str(self.project), '--setup-only']), 0)
            self.assertEqual(load_config(self.project)['codex_bin'], '/tmp/saved-codex')
            self.assertEqual(main(['start', 'topic', '--project', str(self.project), '--codex-bin', 'codex', '--setup-only']), 0)
            self.assertEqual(load_config(self.project)['codex_bin'], 'codex')

    def test_real_project_cannot_be_overwritten_by_demo(self):
        self.call("init", "real topic", "--project", self.project)
        result = self.call("demo", "--project", self.project)
        self.assertNotEqual(result.returncode, 0)
        store = Store(self.project)
        try:
            self.assertEqual(store.get("topic"), "real topic")
            self.assertEqual(store.rows("papers"), [])
        finally:
            store.close()

    def test_progress_can_be_inspected_while_controller_holds_writer_lock(self):
        self.assertEqual(self.call("init", "topic", "--project", self.project).returncode, 0)
        store = Store(self.project)
        try:
            store.set("status", "running")
            store.set("calls_used", 2)
        finally:
            store.close()
        with project_lock(self.project):
            status = self.call("status", "--project", self.project)
            self.assertEqual(status.returncode, 0, status.stderr)
            self.assertEqual(json.loads(status.stdout)["status"], "running")
            self.assertEqual(json.loads(status.stdout)["calls_used"], 2)
            for args in [("inspect",), ("inspect", "--events")]:
                inspected = self.call(*args, "--project", self.project)
                self.assertEqual(inspected.returncode, 0, inspected.stderr)
            resumed = self.call("resume", "--project", self.project)
            self.assertNotEqual(resumed.returncode, 0)
            self.assertIn("Another process is writing", resumed.stderr)


class RecoveryTests(unittest.TestCase):
    def test_completed_brief_is_rebuilt_when_reasoning_effort_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(Path(temp))
            try:
                store.set('topic', DEMO_TOPIC)
                import_papers(store, DEMO_PAPERS)
                config = {**DEFAULTS, 'backend': 'codex', 'auto_search': False,
                          'deep_reading': False, 'builtin_skills': False, 'max_rounds': 1}
                Controller(store, DemoBackend(), {**config, 'reasoning_effort': 'medium'}).run_questions()
                calls = store.get('calls_used')
                brief_key = store.get('question_brief_provenance')['key']
                confirmed = store.get('problem_checkpoint')['confirmed_revision']
                Controller(store, DemoBackend(), {**config, 'reasoning_effort': 'medium'}).run_questions()
                self.assertEqual(store.get('calls_used'), calls)
                Controller(store, DemoBackend(), {**config, 'reasoning_effort': 'high'}).run_questions()
                self.assertGreater(store.get('calls_used'), calls)
                self.assertNotEqual(store.get('question_brief_provenance')['key'], brief_key)
                self.assertEqual(store.get('problem_checkpoint')['confirmed_revision'], confirmed)
                self.assertEqual(store.get('status'), 'completed')
                self.assertTrue(store.get('research_brief')['research_claim'])
                self.assertEqual(store.rows('candidates'), [])
            finally:
                store.close()

    def test_explicit_shorter_full_text_revision_replaces_source_without_abstract_downgrade(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(Path(temp))
            try:
                original = {"id": "p", "title": "Synthetic source", "content_kind": "full_text",
                            "text": "Longer extraction with interleaved unrelated column text."}
                import_papers(store, [original])
                store.replace_evidence("p", [{"id": "old-evidence", "paper_id": "p"}])
                store.set("cohort", {"old_source": True})
                revised = dict(original, text="Clean reading order.", text_order="reading_order")
                self.assertEqual(import_papers(store, [revised]), 0)
                self.assertEqual(store.rows("papers")[0]["text"], revised["text"])
                self.assertEqual(store.rows("evidence"), [])
                self.assertIsNone(store.get("cohort"))
                import_papers(store, [{"id": "p", "title": "Synthetic source", "abstract": "New metadata"}])
                self.assertEqual(store.rows("papers")[0]["text"], revised["text"])
                self.assertEqual(store.rows("papers")[0]["content_kind"], "full_text")
            finally:
                store.close()

    def test_budget_resume_keeps_confirmed_direction_when_internal_sources_grow(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(Path(temp))
            try:
                store.set("topic", DEMO_TOPIC)
                import_papers(store, DEMO_PAPERS)
                cfg = dict(DEFAULTS, backend="demo", auto_search=False, max_calls=80, max_seconds=120)
                Controller(store, DemoBackend(), cfg).run_questions(interactive=True)
                original_pool = store.get('problem_checkpoint')['current']
                controller = Controller(store, DemoBackend(), dict(cfg, max_calls=store.get('calls_used')))
                discover = controller.discover_problems

                def discover_with_new_source(pool=None):
                    # Retrieval occurs inside the active stage, before its
                    # model call hits the already-consumed budget.
                    store.put("papers", {"id": "internal-new", "title": "Synthetic added evidence", "content_kind": "notes", "text": "This is synthetic material only.\nAn additional diagnostic can be tested under matched computation budgets."})
                    return discover(pool=pool)

                with patch.object(controller, 'discover_problems', side_effect=discover_with_new_source):
                    with self.assertRaises(BudgetExhausted):
                        controller.run_questions(interactive=True, continue_problem=True)
                self.assertEqual(store.get('problem_checkpoint')['state'], 'confirmed')
                self.assertEqual(store.get('problem_checkpoint')['current'], original_pool)
                Controller(store, DemoBackend(), cfg).run_questions()
                self.assertEqual(store.get('status'), 'awaiting_problem_discussion')
                self.assertEqual(store.get('question_cycle')['confirmations']['direction']['current'], original_pool)
                self.assertEqual(store.db.execute("SELECT COUNT(*) FROM tasks WHERE stage='explore_problems'").fetchone()[0], 1)
                Controller(store, DemoBackend(), cfg).run_questions(continue_problem=True)
                self.assertEqual(store.get("status"), "completed")
                self.assertTrue(store.get('research_brief')['research_claim'])
            finally:
                store.close()

    def test_failed_discovery_has_bounded_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(Path(temp))
            try:
                cfg = dict(DEFAULTS, backend="api", auto_search=True, max_seconds=60)
                controller = Controller(store, DemoBackend(), cfg)
                with patch("research_idea.literature.discover", side_effect=[OSError("temporary"), [dict(DEMO_PAPERS[0])]]) as lookup:
                    self.assertFalse(controller.search_once("query", "test"))
                    self.assertTrue(controller.search_once("query", "retry"))
                    self.assertFalse(controller.search_once("query", "cached"))
                    self.assertEqual(lookup.call_count, 2)
            finally:
                store.close()

    def test_section_selection_reaches_results_and_uses_original_offsets(self):
        text = "Introduction\n" + "a " * 2000 + "\nMethods\n" + "b " * 2000 + "\nResults\nThe signal fails when evaluation conditions change.\n" + "c " * 2000
        excerpt = select_excerpt(text, 1800)
        quote = "The signal fails when evaluation conditions change."
        self.assertIn(quote, excerpt)
        paper = {"id": "p", "text": text, "content_kind": "full_text"}
        observation = {"statement": "Conditional failure", "quote": quote, "kind": "reported_result", "conditions": "evaluation changed", "source_section": "Results"}
        evidence = make_evidence(paper, [observation], excerpt)[0]
        self.assertEqual(evidence["start"], text.index(quote))
        self.assertEqual(evidence["reading_coverage"], "partial")


class SetupAndSkillsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.project = self.base / "project"
        self.skills_root = self.base / "skills"
        self.first_skill = self.make_skill("test-research-a", "Trace claims to evidence.")
        self.second_skill = self.make_skill("test-research-b", "Test the causal mechanism.")

    def tearDown(self):
        self.tmp.cleanup()

    def make_skill(self, name, content):
        path = self.skills_root / name / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\nname: {name}\ndescription: Local fixture\n---\n{content}\n", encoding="utf-8")
        return path

    def call(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr), patch('research_idea.output_paths.default_output_root', return_value=self.project.parent / 'results'):
            result = main([str(arg) for arg in args])
        return result, stdout.getvalue(), stderr.getvalue()

    def init(self, *extra):
        code, _, error = self.call("init", "主题", "--project", self.project, *extra)
        self.assertEqual(code, 0, error)

    def test_start_setup_only_imports_sources_without_invoking_backend(self):
        papers = self.base / "papers"
        (papers / "nested").mkdir(parents=True)
        (papers / "z.txt").write_text("Synthetic paper A. A method may fail in a shifted setting.")
        (papers / "nested/a.md").write_text("Synthetic paper B. Controlled observations are needed.")
        (papers / "records.json").write_text(json.dumps({"papers": [{"title": "Synthetic C", "abstract": "Some observation"}]}))
        (papers / "settings.json").write_text('{"api_key_env": "NOT_A_PAPER"}')
        (papers / "AGENTS.md").write_text("This is an instruction file, not a paper.")
        (papers / ".hidden.txt").write_text("Not a selected source.")
        with patch("research_idea.backends.make_backend") as backend, patch.object(Controller, "run_questions") as run:
            code, out, error = self.call("start", "研究主题", "--project", self.project,
                                         "--papers", papers, "--setup-only", "--no-search",
                                         "--codex-bin", self.base / "uninstalled-codex")
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(out)["papers"], 3)
        self.assertFalse(json.loads(out)["model_invoked"])
        self.assertIn("--no-search", json.loads(out)["next"])
        self.assertIn("Skipping non-paper JSON", error)
        backend.assert_not_called()
        run.assert_not_called()

    def test_start_noninteractive_missing_topic_is_actionable_and_does_not_initialize(self):
        with patch("sys.stdin.isatty", return_value=False), patch("builtins.input") as prompt:
            code, _, error = self.call("start", "--project", self.project, "--setup-only")
        self.assertEqual(code, 1)
        self.assertIn("requires TOPIC", error)
        self.assertFalse((self.project / "research.sqlite3").exists())
        prompt.assert_not_called()

    def test_start_interactive_topic_and_builtin_disable(self):
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", return_value="交互主题"):
            code, out, error = self.call("start", "--project", self.project, "--setup-only", "--no-builtin-skills")
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(out)["topic"], "交互主题")
        self.assertFalse(load_config(self.project)["builtin_skills"])

    def test_skills_list_show_use_and_clear(self):
        self.init()
        code, out, error = self.call("skills", "list", "--project", self.project, "--root", self.skills_root)
        self.assertEqual(code, 0, error)
        self.assertIn("test-research-a", [item["name"] for item in json.loads(out)["skills"]])
        code, out, error = self.call("skills", "show", self.first_skill)
        self.assertEqual(code, 0, error)
        self.assertIn("Trace claims", json.loads(out)["content"])
        code, out, error = self.call("skills", "use", "test-research-a", "test-research-b",
                                     "--project", self.project, "--root", self.skills_root)
        self.assertEqual(code, 0, error)
        cfg = load_config(self.project)
        self.assertEqual(cfg["skill_paths"], [str(self.first_skill.resolve()), str(self.second_skill.resolve())])
        self.assertEqual(cfg["skill_roots"], [str(self.skills_root.resolve())])
        self.assertNotIn("content", json.loads(out)["selected_skills"][0])
        code, out, error = self.call("skills", "clear", "--project", self.project)
        self.assertEqual(code, 0, error)
        self.assertEqual(load_config(self.project)["skill_paths"], [])
        self.assertTrue(load_config(self.project)["builtin_skills"])
        self.assertIn("remain enabled", json.loads(out)["note"])

    def test_invalid_skill_selection_does_not_mutate_config(self):
        self.init("--skill", self.first_skill)
        before = (self.project / "research.toml").read_bytes()
        code, _, error = self.call("skills", "use", self.base / "missing.md", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("does not exist", error)
        self.assertEqual((self.project / "research.toml").read_bytes(), before)

    def test_builtin_and_external_combined_budget_is_validated_before_saving(self):
        self.init()
        cfg = load_config(self.project)
        cfg["skill_max_chars"] = max(len(self.first_skill.read_text()), len(self.second_skill.read_text())) + 10
        write_config(self.project, cfg)
        before = (self.project / "research.toml").read_bytes()
        with patch("research_idea.cli.builtin_skill_paths", return_value=[str(self.first_skill)]):
            for command in [("skills", "use", self.second_skill), ("init", "主题", "--skill", self.second_skill)]:
                with self.subTest(command=command):
                    code, _, error = self.call(*command, "--project", self.project)
                    self.assertEqual(code, 1)
                    self.assertIn("max_chars", error)
                    self.assertEqual((self.project / "research.toml").read_bytes(), before)

    def test_cli_skill_paths_are_relative_to_working_directory(self):
        relative = self.first_skill.relative_to(self.base)
        with chdir(self.base):
            self.init("--skill", f"./{relative}")
            self.assertEqual(load_config(self.project)["skill_paths"], [str(self.first_skill)])
            code, out, error = self.call("skills", "show", f"./{relative}", "--project", self.project)
            self.assertEqual(code, 0, error)
            self.assertEqual(json.loads(out)["path"], str(self.first_skill))
            code, _, error = self.call("skills", "use", f"./{relative}", "--project", self.project)
            self.assertEqual(code, 0, error)
        cfg = load_config(self.project)
        cfg["skill_paths"] = ["../" + str(relative)]
        write_config(self.project, cfg)
        self.init()
        self.assertEqual(load_config(self.project)["skill_paths"], ["../" + str(relative)])

    def test_omitted_flags_preserve_settings_and_explicit_arrays_replace(self):
        self.init("--codex-bin", self.base / "local codex", "--codex-profile", "research",
                  "--skill", self.first_skill, "--skill-root", self.skills_root, "--no-builtin-skills")
        self.init()
        cfg = load_config(self.project)
        self.assertEqual(cfg["codex_bin"], str(self.base / "local codex"))
        self.assertEqual(cfg["codex_profile"], "research")
        self.assertEqual(cfg["skill_paths"], [str(self.first_skill)])
        self.assertFalse(cfg["builtin_skills"])
        self.init("--skill", self.second_skill, "--skill-root", self.second_skill.parent)
        cfg = load_config(self.project)
        self.assertEqual(cfg["skill_paths"], [str(self.second_skill)])
        self.assertEqual(cfg["skill_roots"], [str(self.second_skill.parent)])

    def test_recent_ai_preset_and_explicit_scope_overrides_persist(self):
        self.init("--literature-preset", "ai-recent", "--since", "2024-01-01",
                  "--until", "2026-10-23", "--arxiv-categories", "cs.AI", "cs.CL")
        self.init()
        cfg = load_config(self.project)
        self.assertEqual(cfg["search_source"], "hybrid")
        self.assertIn("ICLR", cfg["search_venues"])
        self.assertEqual(cfg["search_since"], "2024-01-01")
        self.assertEqual(cfg["search_until"], "2026-10-23")
        self.assertTrue(cfg["search_cs_only"])
        self.assertEqual(cfg["arxiv_categories"], ["cs.AI", "cs.CL"])
        self.assertEqual(cfg['conference_policy'], 'window')
        self.init('--conference-policy', 'latest')
        self.assertEqual(load_config(self.project)['conference_policy'], 'latest')
        self.init('--date-mode', 'fixed')
        self.assertEqual(load_config(self.project)['conference_policy'], 'window')
        self.init('--since', '2024-01-01', '--conference-policy', 'latest')
        self.assertEqual(load_config(self.project)['conference_policy'], 'latest')
        self.init("--source", "arxiv", "--venues")
        self.assertEqual(load_config(self.project)["search_venues"], [])

    def test_run_and_resume_apply_settings_before_backend(self):
        self.init()
        for command in ("run", "resume"):
            with self.subTest(command=command), patch("research_idea.backends.make_backend") as factory, patch.object(Controller, "run_questions"):
                code, _, error = self.call(command, "--project", self.project, "--no-search",
                                           "--codex-bin", "/custom/codex", "--codex-profile", "r",
                                           "--skill", self.first_skill, "--no-builtin-skills",
                                           "--conference-policy", "window")
                self.assertEqual(code, 0, error)
                cfg = factory.call_args.args[0]
                self.assertEqual(cfg["codex_bin"], "/custom/codex")
                self.assertEqual(cfg["codex_profile"], "r")
                self.assertEqual(cfg["skill_paths"], [str(self.first_skill)])
                self.assertFalse(cfg["builtin_skills"])
                self.assertEqual(cfg['conference_policy'], 'window')

    def test_doctor_reports_binary_and_skill_hashes_without_backend_calls(self):
        self.init("--codex-bin", "/custom/codex", "--skill", self.first_skill)
        with patch("research_idea.cli.shutil.which", side_effect=lambda name: "/custom/codex" if name == "/custom/codex" else None), patch("research_idea.backends.make_backend") as backend:
            code, out, error = self.call("doctor", "--project", self.project)
        self.assertEqual(code, 0, error)
        result = json.loads(out)
        self.assertEqual(result["codex_resolved_path"], "/custom/codex")
        selected = {item["name"]: item for item in result["selected_skills"]}
        self.assertEqual(len(selected["test-research-a"]["sha256"]), 64)
        self.assertNotIn("content", selected["test-research-a"])
        self.assertTrue(any(item.get("origin") == "builtin" for item in selected.values()))
        self.assertIn(str(self.project / ".codex/skills"), result["discovery_roots"])
        backend.assert_not_called()
        with patch("research_idea.cli.shutil.which", return_value=None):
            code, out, _ = self.call("doctor", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("--codex-bin", json.loads(out)["warnings"][0])

    def test_directory_import_is_sorted_deduplicated_and_bounded(self):
        papers = self.base / "paper-batch"
        papers.mkdir()
        for name in ("z.txt", "a.txt"):
            (papers / name).write_text("Source material")
        files = collect_paper_files([papers, papers / "a.txt"])
        self.assertEqual([path.name for path, _ in files], ["a.txt", "z.txt"])
        for index in range(99):
            (papers / f"{index:03}.txt").write_text("Source material")
        with self.assertRaisesRegex(ValueError, "100 paper files"):
            collect_paper_files([papers])


class SearchCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "project"
        code, _, error = self.call("init", "topic", "--project", self.project)
        self.assertEqual(code, 0, error)

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr), patch('research_idea.output_paths.default_output_root', return_value=self.project.parent / 'results'):
            result = main([str(arg) for arg in args])
        return result, stdout.getvalue(), stderr.getvalue()

    def test_venue_settings_persist_and_omitted_flags_preserve_them(self):
        code, _, error = self.call("start", "topic", "--project", self.project, "--setup-only",
                                  "--venues", "ACL", "EMNLP", "NAACL", "COLM", "--no-fetch-full-text")
        self.assertEqual(code, 0, error)
        code, _, error = self.call("init", "topic", "--project", self.project)
        self.assertEqual(code, 0, error)
        cfg = load_config(self.project)
        self.assertEqual(cfg["search_source"], "openalex")
        self.assertEqual(cfg["search_venues"], ["ACL", "EMNLP", "NAACL", "COLM"])
        self.assertFalse(cfg["fetch_full_text"])
        with patch("research_idea.backends.make_backend") as factory, patch.object(Controller, "run_questions"):
            code, _, error = self.call("run", "--project", self.project, "--no-search", "--venues", "ICML", "--fetch-full-text")
        self.assertEqual(code, 0, error)
        self.assertEqual(factory.call_args.args[0]["search_venues"], ["ICML"])
        self.assertTrue(load_config(self.project)["fetch_full_text"])

    def test_explicit_arxiv_with_venues_is_rejected_without_search_or_config_mutation(self):
        before = (self.project / "research.toml").read_bytes()
        for args in [("search", "query"), ("init", "topic")]:
            with self.subTest(command=args[0]), patch("research_idea.cli.discover") as search:
                code, _, error = self.call(*args, "--project", self.project,
                                          "--source", "arxiv", "--venues", "ACL")
            self.assertEqual(code, 1)
            self.assertIn("requires OpenAlex", error)
            search.assert_not_called()
            self.assertEqual((self.project / "research.toml").read_bytes(), before)

    def test_manual_venues_imply_openalex_and_full_text_is_opt_in(self):
        with patch("research_idea.cli.discover", return_value=[]) as search, patch("research_idea.literature.fetch_full_text") as fetch:
            code, out, error = self.call("search", "query", "--project", self.project, "--venues", "EMNLP", "NAACL")
        self.assertEqual(code, 0, error)
        self.assertEqual(search.call_args.kwargs["source"], "openalex")
        self.assertEqual(search.call_args.kwargs["venues"], ["EMNLP", "NAACL"])
        self.assertEqual(json.loads(out)["error_count"], 0)
        fetch.assert_not_called()

    def test_manual_search_transmits_conference_policy_without_changing_date_window(self):
        for policy in ('latest', 'window'):
            with self.subTest(policy=policy), patch('research_idea.cli.discover', return_value=[]) as search:
                code, _, error = self.call('search', 'query', '--project', self.project, '--venues', 'ACL',
                    '--since', '2025-01-01', '--until', '2026-10-23', '--conference-policy', policy)
            self.assertEqual(code, 0, error)
            self.assertEqual(search.call_args.kwargs['conference_policy'], policy)
            self.assertEqual(search.call_args.kwargs['since'], '2025-01-01')
            self.assertEqual(search.call_args.kwargs['until'], '2026-10-23')
            # A manual search is one-off; its effective policy is recorded in
            # the ledger without changing the saved project's settings.
            self.assertEqual(load_config(self.project)['conference_policy'], 'latest')
            store = Store(self.project)
            try:
                self.assertEqual(store.get('manual_search_ledger')[-1]['filters']['conference_policy'], policy)
            finally:
                store.close()

    def test_manual_full_text_failure_keeps_abstract_and_other_success(self):
        papers = [{"id": "p1", "title": "First paper", "abstract": "First abstract", "content_kind": "abstract"},
                  {"id": "p2", "title": "Second paper", "abstract": "Second abstract", "content_kind": "abstract"}]
        success = dict(papers[1], text="Full source text", content_kind="full_text")
        with patch("research_idea.cli.discover", return_value=papers), patch("research_idea.literature.fetch_full_text", side_effect=[LiteratureError("PDF unavailable"), success]) as fetch:
            code, out, error = self.call("search", "query", "--project", self.project, "--full-text", "--limit", "2")
        self.assertEqual(code, 0, error)
        result = json.loads(out)
        self.assertEqual(result["full_text_fetched"], 1)
        self.assertEqual(result["full_text_errors"], 1)
        self.assertEqual(result["source_coverage"], {"full_text": 1, "abstract_only": 1})
        self.assertTrue(all(0 < call.kwargs["timeout_s"] <= 30 for call in fetch.call_args_list))
        store = Store(self.project)
        try:
            records = {paper["id"]: paper for paper in store.rows("papers")}
            self.assertEqual(records["p1"]["content_kind"], "abstract")
            self.assertEqual(records["p1"]["abstract"], "First abstract")
            self.assertEqual(records["p1"]["full_text_error"], "PDF unavailable")
            self.assertEqual(records["p2"]["content_kind"], "full_text")
            self.assertEqual(store.get("manual_search_ledger")[-1]["full_text_errors"], 1)
            self.assertEqual(store.get("manual_full_text_errors"), 1)
        finally:
            store.close()

    def test_manual_search_failure_is_persisted_and_counted(self):
        with patch("research_idea.cli.discover", side_effect=LiteratureError("Search unavailable")):
            code, _, error = self.call("search", "query", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("Search unavailable", error)
        store = Store(self.project)
        try:
            latest = store.get("manual_search_ledger")[-1]
            self.assertEqual(latest["status"], "failed")
            self.assertEqual(latest["error_type"], "LiteratureError")
            self.assertEqual(store.get("manual_search_errors"), 1)
            self.assertEqual(store.rows("papers"), [])
            self.assertIn("manual_search_failed", [event["kind"] for event in store.recent_events()])
        finally:
            store.close()

    def test_returned_full_text_error_and_search_coverage_are_preserved(self):
        class Results(list):
            coverage = {"gaps": ["Some venue metadata is unresolved"]}
        paper = {"id": "p1", "title": "Paper", "abstract": "Original abstract", "content_kind": "abstract"}
        returned = dict(paper, full_text_error="No accessible PDF", full_text_retrieval={"status": "unavailable"})
        with patch("research_idea.cli.discover", return_value=Results([paper])), patch("research_idea.literature.fetch_full_text", return_value=returned):
            code, out, error = self.call("search", "query", "--project", self.project, "--full-text")
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(out)["search_coverage"], Results.coverage)
        self.assertEqual(json.loads(out)["full_text_errors"], 1)
        self.assertEqual(json.loads(out)["full_text_fetched"], 0)
        store = Store(self.project)
        try:
            self.assertEqual(store.rows("papers")[0]["full_text_retrieval"]["status"], "unavailable")
            self.assertEqual(store.get("manual_search_ledger")[-1]["coverage"], Results.coverage)
        finally:
            store.close()

    def test_empty_download_is_not_counted_as_full_text(self):
        paper = {"id": "p1", "title": "Paper", "abstract": "Original abstract", "content_kind": "abstract"}
        with patch("research_idea.cli.discover", return_value=[paper]), patch("research_idea.literature.fetch_full_text", return_value=dict(paper, content_kind="full_text", text=" ")):
            code, out, error = self.call("search", "query", "--project", self.project, "--full-text")
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(out)["full_text_fetched"], 0)
        self.assertEqual(json.loads(out)["full_text_errors"], 1)
        store = Store(self.project)
        try:
            self.assertEqual(store.rows("papers")[0]["content_kind"], "abstract")
        finally:
            store.close()

    def test_manual_search_history_is_bounded_and_venues_command_is_local(self):
        store = Store(self.project)
        try:
            store.set("manual_search_ledger", [{"query": str(i)} for i in range(100)])
        finally:
            store.close()
        with patch("research_idea.cli.discover", return_value=[]):
            code, _, error = self.call("search", "new query", "--project", self.project)
        self.assertEqual(code, 0, error)
        store = Store(self.project)
        try:
            history = store.get("manual_search_ledger")
            self.assertEqual(len(history), 100)
            self.assertEqual(history[0]["query"], "1")
            self.assertEqual(history[-1]["query"], "new query")
        finally:
            store.close()
        with patch("research_idea.cli.discover") as search:
            code, out, error = self.call("venues")
        self.assertEqual(code, 0, error)
        self.assertTrue(json.loads(out)["venues"])
        self.assertIn("not a complete or current CCF", json.loads(out)["note"])
        search.assert_not_called()


if __name__ == "__main__":
    unittest.main()
