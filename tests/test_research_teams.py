"""Exercise the public research workflow with synthetic vendor responses only."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from research_idea.agent_models import GROUP_ROSTER, OPENING_ROLES, for_stage, parse_assignment, stage_role, model_info
from research_idea.citations import Citations
from research_idea.cli import build_parser, execution_config
from research_idea.config import DEFAULTS, limit, load_config, write_config
from research_idea.controller import BudgetExhausted, Controller
from research_idea.conversation import append_message, finish_turn, memory_context
from research_idea.demo import DemoBackend
from research_idea.judgments import why_text
from research_idea.presentation import idea_card
from research_idea.problem_dialogue import discuss
from research_idea.problem_reviews import REVIEW_STAGES
from research_idea.report import export_report
from research_idea.research_context import expand_task_payload
from research_idea.research_teams import (
    _assigned, _check_argument, evidence_first, reading_record, seed_insights, slots)
from research_idea.store import Store
from research_idea.team_memory import decision_sources, discussion_lookup, discussion_view, team_sources
from research_idea.team_view import classroom, exchanges, team_notes
from research_idea.web_runtime import WebWorkspace


def payload(task):
    raw = task.prompt.split('BEGIN_RESEARCH_DATA\n', 1)[1].split('\nEND_RESEARCH_DATA', 1)[0]
    return expand_task_payload(json.loads(raw))


class Backend(DemoBackend):
    def __init__(self):
        self.tasks = []
        self.hook = None

    def generate(self, task):
        self.tasks.append(task)
        result = super().generate(task)
        if self.hook:
            self.hook(task, result.output)
        return result

    def inputs(self, stage):
        return [payload(t) for t in self.tasks if t.stage == stage]

    def stages(self):
        return [t.stage for t in self.tasks]


class TeamTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.project = Path(root.name) / 'projects' / 'research'
        self.project.mkdir(parents=True)
        self.store = Store(self.project)
        self.addCleanup(self.store.close)
        self.store.set('topic', 'Do conflicting sources change decisions?')
        self.cfg = dict(DEFAULTS, backend='demo', auto_search=False, max_candidates=1,
                        output_dir=str(Path(root.name) / 'out'))
        write_config(self.project, self.cfg)
        self.backend = Backend()

    def controller(self, **changes):
        return Controller(self.store, self.backend, dict(self.cfg, **changes))

    def run_stage(self, advance=False):
        self.controller().run_questions(interactive=True, continue_problem=advance)

    def test_resume_archives_interrupted_group_work_and_uses_one_team(self):
        self.run_stage()
        checkpoint = self.store.get('problem_checkpoint')
        self.assertTrue(checkpoint['current']['problem_seeds'])
        self.assertEqual(classroom(self.store, checkpoint, Citations.from_store(self.store),
                                   False, self.cfg)['teams'], [])
        session = {'phase': 'drafts', 'teams': {'first': {'number': 1, 'question': 'Earlier question'}}}
        self.store.set('group_session', session)
        write_config(self.project, dict(self.cfg, team_mode='groups'))
        self.cfg = load_config(self.project)
        self.run_stage(True)
        self.assertFalse(self.store.get('group_session'))
        self.assertNotIn('group_draft', self.backend.stages())
        history = discussion_lookup(self.store, self.store.get('problem_checkpoint'), '上一轮第 1 组的课题是什么？')
        self.assertEqual(history['archived_roundtable']['groups'][0]['question'], 'Earlier question')

    def test_single_default_independent_author_has_no_draft_and_no_extra_checkpoint(self):
        self.assertTrue(self.cfg['multi_agent'])
        self.assertEqual(self.cfg['team_mode'], 'single')
        sentinel = 'The private invitation to support my favourite result'
        def hook(task, result):
            if task.stage == 'explore_problems':
                result['background_logic'] = sentinel
            elif task.stage == 'brainstorm_ideas':
                # Colliding local IDs from two authors should be harmless.
                result['problem_seeds'][0]['id'] = 'order'
        self.backend.hook = hook
        self.run_stage()
        self.assertEqual(self.store.get('status'), 'awaiting_direction_discussion')
        first = self.backend.inputs('brainstorm_ideas')[0]
        self.assertEqual(first['topic'], self.store.get('topic'))
        self.assertIn('constraints', first)
        self.assertNotIn('literature_landscape', first)
        self.assertNotIn(sentinel, json.dumps(first))
        merge = self.backend.inputs('merge_directions')[0]
        self.assertNotIn(sentinel, json.dumps(merge))
        self.assertEqual(len(set(s['id'] for s in merge['proposals'])), 3)
        self.assertFalse(any('author' in s for s in merge['proposals']))
        record = self.store.get('brainstorm')
        self.assertEqual(len(record['proposals']), 3)
        self.assertEqual({a for p in record['directions'] for a in p['authors']}, {'main', 'brainstorm'})
        self.run_stage(True)
        self.assertEqual(self.store.get('status'), 'awaiting_problem_discussion')
        self.assertEqual(sum('hypotheses_to_check' in p for p in self.backend.inputs('deepen_problem')), 1)
        self.run_stage(True)
        self.assertEqual(self.store.get('status'), 'completed')
        self.assertEqual(self.backend.stages()[-2:], ['frame_question', 'score_idea'])
        self.assertFalse(any(s.startswith('group_') for s in self.backend.stages()))
        self.assertEqual(self.store.get('group_session'), {})
        self.assertEqual(Counter(self.backend.stages()), Counter([
            'interpret_research', 'explore_problems', 'brainstorm_ideas', 'merge_directions',
            'deepen_problem', 'deepen_problem', *REVIEW_STAGES, 'map', 'frame_question', 'score_idea']))
        self.assertNotIn('independent_reviews', self.backend.inputs('score_idea')[0])

    def test_complementary_evidence_without_title_veto_or_copying_first_conclusion(self):
        shared = {'topic': 'user topic', 'user_notes': ['a correction'],
            'reasoning_notes': [{'kind': 'user_objection', 'judgment': 'keep scope'}],
            'evidence': [
                dict(id='e1', paper_id='a', kind='reported_result', quote='exact'),
                dict(id='e2', paper_id='a', kind='author_claim'),
                dict(id='e3', paper_id='b', kind='limitation')],
            'papers': [dict(id='a', title='Same words'), dict(id='b', title='Same words')],
            'literature_landscape': {'paper_notes': [dict(paper_id='b', basis='abstract',
                connection='leading opinion', reading_question='leading question')], 'routes': ['another opinion']}}
        view = evidence_first(shared, [dict(paper_ids=['a'], evidence_ids=['e1'], shared_premise='private')])
        self.assertEqual(view['starting_papers'], ['b'])
        self.assertEqual(view['starting_points'], ['e3'])
        self.assertEqual(view['user_notes'], shared['user_notes'])
        self.assertEqual(view['papers'], shared['papers'])
        self.assertEqual(view['evidence'][0]['quote'], 'exact')
        self.assertEqual({e['id'] for e in view['evidence']}, {'e1', 'e2', 'e3'})
        self.assertNotIn('private', json.dumps(view))
        self.assertNotIn('leading', json.dumps(view))
        self.assertEqual(evidence_first(dict(shared, evidence=[]))['starting_papers'], ['b'])

    def test_unselected_ideas_have_reasons_and_a_changed_question_does_not_inherit_old_hypotheses(self):
        def hook(task, result):
            if task.stage == 'brainstorm_ideas':
                result['problem_seeds'].append({**result['problem_seeds'][0],
                    'id': 'new', 'question': 'What if the label changes?'})
        self.backend.hook = hook
        self.run_stage()
        record = self.store.get('brainstorm')
        self.assertEqual(record['deferred'][0]['question'], 'What if the label changes?')
        self.assertIn(record['deferred'][0]['reason'], why_text(self.store, 'brainstorm'))
        self.assertIn('What if the label changes?', why_text(self.store, 'brainstorm'))
        seeds = self.store.get('problem_checkpoint')['current']['problem_seeds']
        source = next(s for s in seeds if seed_insights(self.store, s))
        self.assertEqual(seed_insights(self.store, dict(source, entry_reason='corrected by the user')), {})

    def test_group_questions_reviews_and_only_selected_defense_flow_forward(self):
        self.cfg.update(team_mode='groups')
        self.run_stage()
        self.assertEqual(self.store.get('status'), 'awaiting_direction_discussion')
        self.assertFalse(self.backend.inputs('group_argument'))
        self.run_stage(True)
        self.assertEqual(self.store.get('status'), 'awaiting_problem_discussion')
        stages = self.backend.stages()
        opening = ['opening_'+role for role in OPENING_ROLES]
        self.assertEqual(stages[1:9], ['explore_problems', 'brainstorm_ideas', *opening, 'merge_directions'])
        one_group = ['group_argument', 'group_brainstorm', *REVIEW_STAGES]
        self.assertEqual(stages[9:], [*one_group, *one_group,
            'group_revision', 'score_idea', 'group_revision', 'score_idea',
            'group_exchange', 'group_exchange', 'group_defense', 'group_defense',
            'panel_brainstorm', 'group_contribution', 'group_contribution', 'panel_synthesis', *REVIEW_STAGES, 'map'])
        self.assertEqual(self.store.get('calls_used'), len(stages))
        session = self.store.get('group_session')
        self.assertEqual(session['phase'], 'complete')
        self.assertEqual(len(session['teams']), 2)
        for stage in opening:
            view = self.backend.inputs(stage)[0]
            self.assertTrue(all('author' not in r for r in view['proposals']))
            self.assertNotIn('opening_reviews', view)
        choice = self.backend.inputs('merge_directions')[0]['synthesis']
        self.assertEqual(choice['max_groups'], 5)
        self.assertEqual(set(choice['opening_reviews']), set(OPENING_ROLES))
        self.assertNotIn('score', choice['opening_reviews']['score'][0])
        for draft in self.backend.inputs('group_argument'):
            self.assertEqual(draft['related_problem_seeds'], [draft['problem_seed']])
            self.assertFalse({'statements', 'defenses', 'peer', 'critique', 'independent_reviews'} & draft.keys())
        for idea in self.backend.inputs('group_brainstorm'):
            self.assertFalse({'assigned','claim','comparison_cards','peer_findings','problem_seed'} & idea.keys())
        for pid, team in session['teams'].items():
            self.assertEqual(team['reading']['status'], 'not_needed')
            self.assertEqual(team['models'].keys(), GROUP_ROSTER.keys())
            self.assertEqual(len(team['models']), 7)
            self.assertEqual(set(team['reviews']), set(REVIEW_STAGES))
            self.assertTrue(team['score']['objection'])
            self.assertTrue(team['score']['learning']['if_refuted'])
            self.assertIn(team['score']['learning']['decisive_signal'], why_text(self.store, f"g{team['number']}"))
            self.assertEqual(len(team['questions']), 1)
            self.assertNotEqual(team['questions'][0]['from_id'], pid)
            self.assertEqual(team['questions'][0]['from_id'],team['defense']['replies'][0]['from_id'])
        for stage in REVIEW_STAGES:
            first, second, panel = self.backend.inputs(stage)
            for internal in (first, second):
                self.assertNotIn('defenses', internal)
                self.assertEqual(len(internal['comparison_cards']), 1)
                self.assertEqual(internal['local_hypothesis']['opportunity_id'],internal['comparison_cards'][0]['id'])
            self.assertEqual(len(panel['defenses']), 2)
            self.assertEqual('peer_findings' in panel,stage=='review_alternatives')
            self.assertEqual('panel_insight' in panel,stage=='review_alternatives')
        for data in self.backend.inputs('score_idea'):
            revision = next(t['revision'] for t in session['teams'].values()
                            if t['revision']['claim'] == data['idea']['research_claim'])
            self.assertEqual(set(data['local_claim']), {'grounding', 'comparison', 'alternative',
                                                        'distinction', 'what_changes'})
            for key in ('alternative', 'distinction', 'what_changes'):
                self.assertEqual(data['local_claim'][key], revision['contrast'][key])
            self.assertFalse({'reviews', 'assigned', 'independent_reviews', 'defense', 'selection_reason'} & data.keys())
        for reply in self.backend.inputs('group_defense'):
            self.assertNotIn('defenses', reply)
            self.assertNotIn('overall', json.dumps(reply))
            self.assertNotIn('if_refuted', json.dumps(reply))
            self.assertEqual(len(reply['questions']), 1)
            self.assertTrue(reply['objection'])
        for stage in ('group_exchange','panel_brainstorm',*REVIEW_STAGES,'map','group_defense'):
            data = self.backend.inputs(stage)[-1]
            self.assertNotIn('overall', json.dumps(data))
            self.assertNotIn('agent_models', data)
        self.assertEqual(self.backend.inputs('map')[0]['panel_insight'], session['panel_insight'])
        for reply in self.backend.inputs('map')[0]['defenses']:
            self.assertEqual(reply['questions'], session['teams'][reply['opportunity_id']]['questions'])
        for pid, change in self.backend.inputs('map')[0]['argument_revisions'].items():
            team = session['teams'][pid]
            self.assertEqual(change['reply'], team['revision']['reply'])
            self.assertEqual(change['initial_basis'], team['draft']['grounding'])
            self.assertNotIn('initial_analysis', change)
            self.assertIn('initial_analysis', self.store.get('problem_argument_revisions')[pid])
        self.run_stage(True)
        writer = self.backend.inputs('frame_question')[0]
        self.assertNotIn('defenses', writer['problem_model'])
        self.assertEqual(len(self.store.get('problem_model')['defenses']), 2)
        handoff = writer['argument_handoff']
        self.assertEqual(len(handoff), 1)
        chosen = handoff[0]['opportunity_id']
        self.assertEqual(chosen, 'joint')
        self.assertEqual([x['opportunity_id'] for x in handoff[0]['defended_claims']], ['order', 'conflict'])
        self.assertEqual(handoff[0]['joint_idea']['prediction'], session['joint']['candidate']['prediction'])
        grader = self.backend.inputs('score_idea')[-1]
        self.assertNotIn('defenses', grader)
        self.assertEqual(grader['idea']['idea_card'], idea_card(self.store.get('research_brief')))
        self.assertNotIn('assessment', grader['idea'])
        self.assertNotIn('why_priority', grader['idea'])
        self.assertEqual(self.store.get('status'), 'completed')
        self.assertTrue(self.store.get('idea_score'))
        self.assertNotIn('develop', self.backend.stages())
        citations = Citations.from_store(self.store)
        view = classroom(self.store, self.store.get('problem_checkpoint'), citations, False)
        self.assertIsNone(view['active'])
        self.assertEqual(set(view['drafts']), {'main', 'brainstorm'})
        self.assertNotEqual(view['drafts']['main'], view['drafts']['brainstorm'])
        self.assertEqual(len(view['teams']), 2)
        self.assertIn('第 2 组提问', why_text(self.store, 'g1'))
        self.assertIn('联合答辩', why_text(self.store, 'g1'))
        self.assertIn('还没有', why_text(self.store, 'g3'))
        md, report = export_report(self.store)
        result = json.loads(report.read_text(encoding='utf-8'))
        self.assertEqual(result['group_session'], session)
        self.assertEqual(result['schema_version'], 22)
        self.assertIn('小课题组与联合答辩', md.read_text(encoding='utf-8'))
        self.assertIn('第 1 组提问', md.read_text(encoding='utf-8'))
        self.assertEqual(self.store.get('calls_used'), len(self.backend.tasks))

    def test_optional_comparison_uses_blind_originals_and_never_changes_the_winner(self):
        from research_idea.score_comparison import compare_groups, current_comparison, score_cases, comparison_input
        from research_idea.web_runtime import reading_views
        self.cfg.update(team_mode='groups')
        self.run_stage()
        self.run_stage(True)
        self.assertFalse(score_cases(self.store))
        self.run_stage(True)
        self.assertNotIn('compare_ideas', self.backend.stages())
        session = self.store.get('group_session')
        for team in session['teams'].values():
            team['score']['rationale'] = 'PRIVATE GRADE'
            team['defense']['final_claim'] = 'PRIVATE DEFENSE'
            team['revision']['reply'] = 'PRIVATE DEBATE'
        self.store.set('group_session', session)
        before = {key: self.store.get(key) for key in ('group_session', 'research_brief',
                  'problem_model', 'idea_score', 'conversation_memory')}
        cases = score_cases(self.store)
        context = self.store.get('problem_development')['context']
        first, numbers = comparison_input(cases, context)
        second, new_numbers = comparison_input(dict(zip(cases, reversed(list(cases.values())))), context)
        self.assertEqual(first, second)
        self.assertNotEqual(numbers, new_numbers)
        used = self.store.get('calls_used')
        original = compare_groups(self.controller())
        self.assertEqual(compare_groups(self.controller()), original)
        self.assertEqual(self.store.get('calls_used'), used + 1)
        self.assertEqual(original['numbers'], numbers)
        data = self.backend.inputs('compare_ideas')[0]
        self.assertNotIn('PRIVATE', json.dumps(data))
        for field in ['overall', 'score', 'author', 'number', 'selection_reason', 'opportunity_id']:
            self.assertNotIn('"' + field + '":', json.dumps(data))
        self.assertEqual({r['claim'] for r in data['cases']},
                         {t['revision']['claim'] for t in session['teams'].values()})
        self.assertEqual({key: self.store.get(key) for key in before}, before)
        self.assertEqual(len(original['result']['priority_ids']), 2)  # real ties are allowed
        views = reading_views(self.store, self.store.get('problem_checkpoint'), Citations.from_store(self.store),
                              True, self.cfg)
        self.assertEqual('第 1 组、第 2 组', views['brief']['group_comparison']['priority'])
        for row in views['brief']['group_comparison']['findings']:
            self.assertEqual(row['question'], cases[row['number']]['question'])
        self.assertFalse(views['brief']['can_recompare'])
        md, js = export_report(self.store, self.project)
        self.assertIn('什么会改变选择', md.read_text(encoding='utf8'))
        self.assertEqual(json.loads(js.read_text(encoding='utf8'))['group_comparison'], original)
        self.assertIsNone(current_comparison(self.store, {**self.cfg, 'model': 'other'}))
        next(iter(session['teams'].values()))['revision']['claim'] = 'New claim'
        self.store.set('group_session', session)
        self.assertIsNone(current_comparison(self.store))

    def test_incomplete_archive_keeps_the_brief_without_a_partial_comparison(self):
        from research_idea.web_runtime import reading_views
        self.cfg.update(team_mode='groups')
        self.run_stage()
        self.run_stage(True)
        self.run_stage(True)
        session = self.store.get('group_session')
        del next(iter(session['teams'].values()))['revision']['opportunity']['research_need']
        self.store.set('group_session', session)
        views = reading_views(self.store, self.store.get('problem_checkpoint'), Citations.from_store(self.store),
                              True, self.cfg)
        self.assertTrue(views['brief']['research_claim'])
        self.assertNotIn('group_count', views['brief'])
        self.assertNotIn('compare_ideas', self.backend.stages())

    def test_comparison_rejects_invented_cases_and_dangling_evidence(self):
        from research_idea.score_comparison import compare_groups
        from research_idea.controller import OutputValidationError
        self.cfg.update(team_mode='groups')
        self.run_stage()
        self.run_stage(True)
        self.run_stage(True)
        for field, replacement in [('priority_ids', ['unknown']), ('upside_id', 'unknown'),
                                   ('priority_ids', ['c1', 'c1']), ('findings', []), ('switch_if', ' ')]:
            self.backend.hook = lambda task, out: out.update({field: replacement})
            with self.subTest(field=field), self.assertRaises(OutputValidationError):
                compare_groups(self.controller())
        self.backend.hook = lambda task, out: out['findings'][0].update(evidence_ids=['no-such-ref'])
        with self.assertRaisesRegex(OutputValidationError, 'Unknown evidence'):
            compare_groups(self.controller())
        self.assertIsNone(self.store.get('group_comparison'))
        self.assertEqual(self.store.get('status'), 'completed')

    def test_joint_review_uses_an_actual_exchange_and_independent_parent_edits(self):
        from research_idea.roundtable import exchange_for
        self.cfg.update(team_mode='groups')
        self.run_stage()
        self.run_stage(True)
        session = self.store.get('group_session')
        joint = session['joint']
        self.assertEqual(joint['state'], 'adopted')
        a, b = self.backend.inputs('group_contribution')
        self.assertEqual({a['opportunity_id'], b['opportunity_id']}, {'order', 'conflict'})
        for part in (a, b):
            self.assertNotIn('contributions', part)
            self.assertNotIn('overall', json.dumps(part))
            self.assertEqual(part['exchange'], joint['exchange'])
            self.assertEqual(len(part['parent_cards']), 2)
        sync = self.backend.inputs('panel_synthesis')[0]
        self.assertEqual(len(sync['contributions']), 2)
        self.assertTrue(all(v['counterexample'] and v['signal'] for v in sync['contributions']))
        for stage in REVIEW_STAGES:
            panel = self.backend.inputs(stage)[-1]
            self.assertEqual({c['id'] for c in panel['comparison_cards']}, {'order', 'conflict', 'joint'})
            self.assertEqual(panel['joint_idea']['prediction'], joint['candidate']['prediction'])
        with self.assertRaisesRegex(ValueError, 'real roundtable'):
            exchange_for(panel['defenses'], dict(joint['seed'], target_id='order'))
        with self.assertRaisesRegex(ValueError, 'real roundtable'):
            exchange_for(panel['defenses'], dict(joint['seed'], from_id='imaginary'))
        view = classroom(self.store, self.store.get('problem_checkpoint'), Citations.from_store(self.store), False)
        for value in (joint['seed']['interaction'], joint['candidate']['prediction'], joint['comparison']['limitation']):
            self.assertIn(value, view['joint'])

    def test_no_shared_insight_costs_no_extra_calls(self):
        self.cfg.update(team_mode='groups')
        def skip_joint(task, result):
            if task.stage == 'panel_brainstorm':
                result.update(joint_seed=[], connecting_insight='Different research questions.')
        self.backend.hook = skip_joint
        self.run_stage()
        self.run_stage(True)
        self.assertEqual(self.store.get('group_session')['joint']['state'], 'separate')
        self.assertFalse(self.backend.inputs('group_contribution'))
        self.assertFalse(self.backend.inputs('panel_synthesis'))
        self.assertNotIn('joint_idea', self.backend.inputs('map')[-1])
        self.assertEqual(len(self.backend.inputs('map')[-1]['problem_cases']), 2)

    def test_disconfirming_edits_can_withdraw_the_joint_question(self):
        self.cfg.update(team_mode='groups')
        def withdraw(task, result):
            if task.stage == 'panel_synthesis':
                result.update(candidates=[], reason='Each question has the same prediction on its own.')
        self.backend.hook = withdraw
        self.run_stage()
        self.run_stage(True)
        self.assertEqual(self.store.get('group_session')['joint']['state'], 'withdrawn')
        forwarded = self.backend.inputs('map')[-1]['panel_insight']
        self.assertNotIn('joint_seed', forwarded)
        self.assertIn('same prediction', forwarded['withdrawal_reason'])
        self.assertTrue(self.store.get('group_session')['panel_insight']['joint_seed'])
        self.assertEqual(len(self.backend.inputs('group_contribution')), 2)
        self.assertNotIn('joint_idea', self.backend.inputs('map')[-1])
        self.assertEqual(len(self.backend.inputs('map')[-1]['problem_cases']), 2)
        self.assertNotIn('joint', self.store.get('problem_contrasts'))
        self.run_stage(True)
        self.assertNotIn('joint_idea', self.backend.inputs('frame_question')[0]['argument_handoff'][0])

    def test_chair_can_prefer_an_original_and_declined_ideas_do_not_pitch_again(self):
        self.cfg.update(team_mode='groups')
        def original(task, result):
            if task.stage == 'map':
                case = next(c for c in result['opportunities'] if c['id'] == 'conflict')
                reason = 'The original explains this and needs fewer assumptions.'
                result['joint_comparison']['reason'] = reason
                result['selected_problems'] = [dict(opportunity_id=case['id'], selection_reason=reason)]
                result['formulation'][0].update(member_ids=[case['id']], opportunity=case, scope_reason=reason)
        self.backend.hook = original
        self.run_stage()
        self.run_stage(True)
        self.assertEqual(self.store.get('group_session')['joint']['state'], 'retained')
        self.run_stage(True)
        writer = self.backend.inputs('frame_question')[0]
        self.assertNotIn('joint_idea', writer['problem_model'])
        selected = writer['argument_handoff'][0]
        self.assertEqual(selected['opportunity_id'], 'conflict')
        self.assertNotIn('joint_idea', selected)
        self.assertEqual([row['opportunity_id'] for row in selected['defended_claims']], ['conflict'])

    def test_agency_messages_target_only_the_requested_team_and_do_not_change_a_score_prompt(self):
        from research_idea.classroom_mail import mailbox, post_note
        self.cfg.update(team_mode='groups')
        write_config(self.project, self.cfg)
        self.run_stage()
        box = mailbox(self.store, self.cfg)
        self.assertEqual(box['targets'], ['auto', 'main', 'all', 'g1', 'g2'])
        texts = {'auto': 'Check the latest term', 'all': 'Do not assume external access',
                 'g1': 'Note 1 for group 1 only', 'main': 'Just for the chair'}
        for target, message in texts.items():
            post_note(self.store, self.cfg, message, target, box['channel'])
        def assign(task, result):
            if task.stage == 'route_feedback':
                result['routes'][0]['recipients'] = ['g2']
        self.backend.hook = assign
        self.run_stage(True)
        self.assertEqual(len(self.backend.inputs('route_feedback')), 1)
        self.assertEqual(len(self.backend.inputs('route_feedback')[0]['messages']), 1)
        first, second = self.backend.inputs('group_argument')
        received = lambda record: {x['content'] for x in record.get('classroom_messages', [])}
        self.assertEqual(received(first), {texts['g1'], texts['all']})
        self.assertEqual(received(second), {texts['auto'], texts['all']})
        self.assertEqual(received(self.backend.inputs('map')[0]), {texts['main'], texts['all'], texts['auto']})
        self.assertFalse(mailbox(self.store, self.cfg))
        self.run_stage(True)
        self.assertFalse(received(self.backend.inputs('frame_question')[0]))
        self.assertFalse(any(map(received, self.backend.inputs('score_idea'))))
        view = classroom(self.store, self.store.get('problem_checkpoint'), Citations.from_store(self.store), False)
        notes = {row['recipient']: row for row in view['log'] if row['role'] == 'user'}
        self.assertTrue(all(r.startswith('g1-') for r in notes['g1']['delivered']))
        self.assertIn('g1-lead', notes['g1']['delivered'])
        self.assertIn('g2-lead', notes['auto']['delivered'])
        self.assertNotIn('g1-lead', notes['auto']['delivered'])
        self.assertEqual(notes['main']['delivered'], ['main'])
        self.assertTrue(any(e['label']=='分派给主研究者、第 2 组' for e in view['log']))
        self.assertNotIn(texts['g1'], str(memory_context(self.store, 'Follow up')))

    def test_two_live_groups_share_one_route_but_not_each_others_mail(self):
        from research_idea.classroom_mail import mailbox, post_note
        self.cfg.update(team_mode='groups', backend='codex')
        write_config(self.project, self.cfg)
        self.run_stage()
        channel = mailbox(self.store, self.cfg)['channel']
        together = threading.Barrier(2, timeout=6)
        direct, routed = 'Only to group one', 'Route to group two'

        def deliver(task, result):
            if task.stage == 'group_argument':
                if together.wait() == 0:
                    # Another connection, as used by a Web message arriving
                    # after both groups have committed their turn cutoff.
                    writer = Store(self.project)
                    try:
                        post_note(writer, self.cfg, direct, 'g1', channel)
                        post_note(writer, self.cfg, routed, 'auto', channel)
                    finally:
                        writer.close()
                together.wait()
            if task.stage == 'route_feedback':
                result['routes'][0]['recipients'] = ['g2']

        self.backend.hook = deliver
        self.run_stage(True)
        self.assertEqual(len(self.backend.inputs('route_feedback')), 1)
        self.assertTrue(all('classroom_messages' not in p for p in self.backend.inputs('group_argument')))
        self.assertTrue(all('classroom_messages' not in p for p in self.backend.inputs('score_idea')))
        teams = self.store.get('group_session')['teams']
        for stage in ('group_brainstorm', 'group_exchange', 'group_defense'):
            self.assertEqual(len(self.backend.inputs(stage)), 2)
            for data in self.backend.inputs(stage):
                group = teams[data['opportunity_id']]['number']
                self.assertEqual([m['content'] for m in data['classroom_messages']],
                                 [direct if group == 1 else routed])

    def test_parallel_interruption_keeps_completed_turns_and_confirmed_directions(self):
        self.cfg.update(team_mode='groups', backend='codex')
        self.run_stage()

        def pause(task, result):
            if task.stage == 'group_exchange':
                raise KeyboardInterrupt

        self.backend.hook = pause
        with self.assertRaises(KeyboardInterrupt):
            self.run_stage(True)
        self.assertEqual(self.store.get('status'), 'interrupted')
        self.assertEqual(self.store.get('problem_checkpoint')['state'], 'confirmed')
        self.assertNotIn('running', self.store.task_summary())
        self.assertIsNone(self.store.get('agent_running'))
        saved = {t.task_id for t in self.backend.tasks if self.store.task(t.task_id)['status'] == 'succeeded'}
        self.assertTrue(any(k.startswith('group_revision_') for k in saved))
        self.backend.hook = None
        self.backend.tasks.clear()
        self.cfg.update(group_parallelism=1)
        self.run_stage()
        self.assertEqual(self.store.get('status'), 'awaiting_problem_discussion')
        self.assertFalse(saved.intersection(t.task_id for t in self.backend.tasks))
        self.assertEqual(len(self.backend.inputs('group_defense')), 2)

    def test_message_arriving_after_turn_start_survives_interrupt_without_changing_earlier_inputs(self):
        from research_idea.classroom_mail import mailbox, post_note
        self.cfg.update(team_mode='groups')
        self.run_stage()
        box = mailbox(self.store, self.cfg)
        marker = 'Follow the two sources independently.'
        first = True
        def pause(task, result):
            nonlocal first
            if task.stage == 'group_argument' and first:
                first = False
                post_note(self.store, self.cfg, marker, 'g1', box['channel'])
            if task.stage == 'group_brainstorm':
                raise KeyboardInterrupt
        self.backend.hook = pause
        with self.assertRaises(KeyboardInterrupt):
            self.run_stage(True)
        self.backend.hook = None
        self.run_stage()
        self.assertEqual(len(self.backend.inputs('group_argument')), 2)
        self.assertNotIn(marker, str(self.backend.inputs('group_argument')))
        attempts = self.backend.inputs('group_brainstorm')
        self.assertEqual(attempts[0], attempts[1])
        self.assertIn(marker, str(attempts[1]))
        self.assertNotIn(marker, str(attempts[2]))
        with self.assertRaises(RuntimeError):
            post_note(self.store, self.cfg, marker, 'g1', box['channel'])

    def test_reassignment_or_late_message_does_not_silently_redirect(self):
        from research_idea.classroom_mail import mailbox, post_note
        self.cfg.update(team_mode='groups')
        self.run_stage()
        box = mailbox(self.store, self.cfg)
        marker = 'Private correction to the original group.'
        post_note(self.store, self.cfg, marker, 'g1', box['channel'])
        saved = self.store.get('problem_checkpoint')
        saved['current']['problem_seeds'][0]['question'] = 'Revised direction?'
        self.store.set('problem_checkpoint', saved)
        with self.assertRaises(RuntimeError):
            post_note(self.store, self.cfg, 'Too late', 'g1', box['channel'])
        def late(task, result):
            if task.stage == 'group_defense' and result['opportunity_id']=='conflict':
                active = mailbox(self.store, self.cfg)
                self.assertNotIn('g1', active['targets'])
                self.assertIn('g2', active['targets'])
                with self.assertRaises(RuntimeError):
                    post_note(self.store, self.cfg, 'Expired', 'g1', active['channel'])
        self.backend.hook = late
        self.run_stage(True)
        self.assertNotIn(marker, str(self.backend.inputs('group_argument')))
        self.assertFalse(self.backend.inputs('route_feedback'))

    def test_limits_apply_per_seat_and_resume_reuses_successes_without_cost(self):
        self.cfg.update(team_mode='groups', agent_limits={'g1-lead': {'max_calls': 1, 'max_seconds': 27}})
        write_config(self.project, self.cfg)
        self.assertEqual(load_config(self.project)['agent_limits'], self.cfg['agent_limits'])
        self.run_stage()
        with self.assertRaisesRegex(BudgetExhausted, '第 1 组'):
            self.run_stage(True)
        usage = self.store.get('agent_usage')
        self.assertEqual(usage['g1-lead']['calls'], 1)
        self.assertEqual(usage['g2-lead']['calls'], 1)
        self.assertEqual(next(t.timeout_s for t in self.backend.tasks if t.stage=='group_argument'), 27)
        self.assertIsNone(self.store.get('agent_running'))
        self.cfg.update(agent_limits={})
        self.run_stage()
        self.assertEqual(len(self.backend.inputs('group_argument')), 2)
        self.assertEqual(sum(v['calls'] for v in self.store.get('agent_usage').values()), self.store.get('calls_used'))

    def test_limit_validation_and_interrupted_time_do_not_charge_idle_days(self):
        from research_idea.agent_budget import available, begin_attempt, validated_limits
        for value in ({'g9-lead':{}}, {'score':{'max_calls':1.2}}, {'main':{'other':20}},
                      {'main':{'max_calls':True}}, {'main':{'max_seconds':-1}}, None):
            with self.assertRaises(ValueError):
                validated_limits(value)
        self.assertEqual(validated_limits({'main':{'max_seconds':0}}), {})
        self.cfg.update(agent_limits={'score':{'max_seconds':10}})
        with patch('research_idea.agent_budget.time.time',return_value=10):
            self.assertEqual(begin_attempt(self.store, self.cfg, 'score', 30), 10)
        self.store.interrupt_running_tasks()
        self.assertEqual(self.store.get('agent_usage')['score']['seconds'],10)
        self.assertIsNone(self.store.get('agent_running'))
        with self.assertRaises(BudgetExhausted):
            available(self.store, self.cfg, 'score')

    def test_only_one_question_never_needs_a_fictitious_peer(self):
        self.cfg.update(team_mode='groups')
        self.run_stage()
        checkpoint = self.store.get('problem_checkpoint')
        checkpoint['current']['problem_seeds'] = checkpoint['current']['problem_seeds'][-1:]
        self.store.set('problem_checkpoint', checkpoint)
        self.run_stage(True)
        teams = self.store.get('group_session')['teams']
        self.assertEqual([t['number'] for t in teams.values()], [2])
        self.assertNotIn('peer', next(iter(teams.values())))
        self.assertFalse(self.backend.inputs('group_exchange'))
        self.assertEqual(self.backend.inputs('group_defense')[0]['questions'], [])
        self.assertEqual(next(iter(teams.values()))['defense']['replies'], [])

    def test_active_correction_survives_restart_and_handoff_until_final_grading(self):
        self.cfg.update(team_mode='groups')
        self.run_stage()
        self.assertIn('总课题组开题', why_text(self.store, 'prior'))
        self.assertIn('/10', why_text(self.store, 'score'))
        marker = '另外，不能假设能获取模型内部状态。'
        correction = '研究目标和应用环境。' * 150 + marker
        temporary = '仅本轮回复使用四行。'
        for content, scope in [(correction, 'research'), (temporary, 'turn')]:
            user = append_message(self.store, 'user', content)
            finish_turn(self.store, {'answer': '收到', 'memory_updates': [dict(action='add',
                entry_id='', scope=scope, content=content, source_message_id=user['id'])]}, {user['id']})
        for index in range(16):
            other = append_message(self.store, 'user', f'讨论其他问题 {index}')
            finish_turn(self.store, {'answer': '收到', 'memory_updates': []}, {other['id']})
        with self.subTest('fresh project reader'):
            db = Store(self.project)
            try:
                mem = memory_context(db, '研究方向')
                self.assertEqual(mem['active_memory'][0]['content'], correction)
                self.assertNotIn(marker, str(mem['recent_history']))
                Controller(db, self.backend, self.cfg).run_questions(interactive=True, continue_problem=True)
            finally:
                db.close()
        self.run_stage(True)
        for stage in ('group_argument', 'group_brainstorm', *REVIEW_STAGES, 'group_revision',
                      'score_idea', 'group_exchange', 'group_defense', 'panel_brainstorm', 'map',
                      'frame_question'):
            self.assertTrue(self.backend.inputs(stage), stage)
            for data in self.backend.inputs(stage):
                self.assertIn(marker, str(data['user_notes']), stage)
                self.assertNotIn(temporary, str(data['user_notes']), stage)
        self.assertEqual(len(self.backend.inputs('score_idea')), 3)

    def test_opening_rationale_follows_the_direction_not_the_list_position(self):
        self.cfg.update(team_mode='groups')
        self.run_stage()
        saved = self.store.get('brainstorm')
        checkpoint = self.store.get('problem_checkpoint')
        checkpoint['current']['problem_seeds'].reverse()
        seed = checkpoint['current']['problem_seeds'][0]
        self.store.set('problem_checkpoint', checkpoint)
        ids = set(next(d for d in saved['directions'] if d['direction_id']==seed['id'])['proposal_ids'])
        discuss(self.controller(), append_message(self.store, 'user', '第2组开题时有什么质疑？'))
        book = self.backend.inputs('discuss_direction')[-1]['direction_history']
        self.assertEqual({p['id'] for p in book['proposals']}, ids)
        self.assertEqual(book['retained'][0]['number'], 2)
        self.assertTrue(book['opening_reviews']['prior'])
        self.assertNotIn('score', book['opening_reviews']['score'][0])
        for item in seed_insights(self.store, seed)['opening_considerations']['findings'].values():
            self.assertEqual({r['proposal_id'] for r in item}, ids)
        changed = dict(seed, question='New question')
        self.assertEqual(seed_insights(self.store, changed), {})
        checkpoint['current']['problem_seeds'][0] = changed
        book = discussion_lookup(self.store, checkpoint, '第2组开题时有什么质疑？')['direction_history']
        self.assertEqual(book['proposals'], [])

    def test_bounded_extra_passages_never_drop_cited_quotes_or_other_routes(self):
        papers = [dict(id=f'p{i}', title='Similar titles', content_kind='full_text') for i in range(12)]
        quotes = [dict(id=f'e{i}_{j}', paper_id=p['id'], statement='Signal',
                       source_section='Methods', start=3, end=7, conditions='At test time',
                       quote='原始研究' * 200 + f' · {i}-{j}', kind='reported_result')
                  for i,p in enumerate(papers) for j in range(7)]
        context = dict(papers=papers, evidence=quotes, paper_cards=[{'copy': 'x'*80000}],
                       reasoning_notes=[dict(kind='user_objection', text='Corrected'),
                                        dict(kind='analysis_revision', text='Vote')],
                       literature_landscape={'paper_notes':[dict(paper_id=p['id'], basis='abstract',
                         connection='private opinion', problem='Question') for p in papers]})
        snapshot = deepcopy(context)
        pin = {'defenses': [{'replies': [{'evidence_ids': [quotes[-1]['id']]}]}]}
        tiny = team_sources(context, pin, budget=0)
        self.assertEqual(tiny['evidence'], [quotes[-1]])
        packet = decision_sources(context, pin)
        self.assertEqual(context, snapshot)
        self.assertEqual(len(packet['literature_landscape']['paper_notes']), 12)
        self.assertNotIn('private opinion', str(packet))
        self.assertNotIn('Vote', str(packet))
        self.assertIn('Corrected', str(packet))
        self.assertEqual({q['paper_id'] for q in packet['evidence']}, {p['id'] for p in papers})
        shown = {q['id'] for q in packet['evidence']}
        rest = {e for ids in packet['other_passages_by_paper'].values() for e in ids}
        self.assertTrue(rest)
        self.assertFalse(rest & shown)
        self.assertEqual(rest | shown, {q['id'] for q in quotes})
        self.assertLess(len(json.dumps(packet)),len(json.dumps(context))//2)
        self.assertTrue(all(q in quotes for q in packet['evidence']))
        self.assertIn('Vote', str(decision_sources(context, pin, chair=True)['reasoning_notes']))

    def test_previous_round_is_recalled_only_on_request_and_never_as_current_evidence(self):
        self.cfg.update(team_mode='groups')
        self.controller().run_questions()
        old = self.store.get('group_session')['teams']
        from research_idea.question_workflow import _fresh_cycle
        _fresh_cycle(self.controller(), self.store.get('question_cycle'))
        checkpoint = {'kind': 'direction', 'current': {'problem_seeds': []}}
        self.assertEqual(discussion_lookup(self.store, checkpoint, '第 2 组讨论了什么？'), {})
        recalled = discussion_lookup(self.store, checkpoint, '上轮的第二组答辩后改了什么？')
        item = next(t for t in old.values() if t['number'] == 2)
        entry = recalled['archived_roundtable']
        self.assertEqual(len(entry['groups']), 1)
        self.assertEqual(entry['groups'][0]['final_claim'], item['defense']['final_claim'])
        self.assertTrue(entry['selection'][0]['reason'])
        self.assertNotIn('evidence_ids', str(entry))
        self.assertNotIn('active_memory', recalled)

    def test_slots_survive_reordering(self):
        initial = [dict(id=a) for a in 'abcd']
        changed = [dict(id=a) for a in 'caxy']
        self.assertEqual(slots(changed, initial), {'c': 3, 'a': 1, 'x': 2, 'y': 4})

    def test_five_confirmed_topics_all_ask_and_reply_in_ten_calls(self):
        self.run_stage()
        checkpoint = self.store.get('problem_checkpoint')
        first, second = checkpoint['current']['problem_seeds']
        checkpoint['current']['problem_seeds'] = [
            dict(first, id='missing', question='Does a missing passage matter?'), second,
            dict(first, id='style', question='Does writing style change the answer?'),
            first, dict(second, id='recency', question='Which timestamp matters?')]
        self.store.set('problem_checkpoint', checkpoint)
        self.cfg.update(team_mode='groups')
        def hook(task, result):
            if task.stage == 'group_defense':
                result['replies'].reverse()
                for r in result['replies']:
                    r['effect'] = 'Response to '+r['from_id']
        self.backend.hook = hook
        self.run_stage(True)
        teams = self.store.get('group_session')['teams']
        self.assertEqual(teams[first['id']]['number'], 1)
        self.assertEqual(teams[second['id']]['number'], 2)
        self.assertEqual({team['number'] for team in teams.values()}, {1, 2, 3, 4, 5})
        for pid, team in teams.items():
            others = set(teams) - {pid}
            self.assertEqual({q['from_id'] for q in team['questions']}, others)
            self.assertEqual({r['from_id'] for r in team['defense']['replies']}, others)
            self.assertEqual({q['target_id'] for q in team['exchange']['questions']}, others)
            pairs = exchanges(team, teams, Citations.from_store(self.store))
            self.assertEqual(len(pairs),4)
            for pair in pairs:
                source = next(k for k,t in teams.items() if t['number']==pair['from'])
                self.assertEqual(pair['effect'], 'Response to '+source)
        original = self.store.get('problem_checkpoint')['current']['defenses']
        for stage in ('map', 'panel_brainstorm', *REVIEW_STAGES):
            answers = self.backend.inputs(stage)[-1]['defenses']
            self.assertEqual({r['opportunity_id']:r for r in answers}, original)
        discuss(self.controller(), append_message(self.store, 'user', '第五组在圆桌上改变了什么？'))
        turn = self.backend.inputs('discuss_question')[-1]
        self.assertEqual(len(turn['group_index']), 5)
        self.assertEqual([s['number'] for s in turn['group_history']], [5])
        target = turn['group_history'][0]['opportunity_id']
        current = turn['problem_model']['defenses']
        self.assertEqual(len(current), 5)
        self.assertEqual(sum(len(c['replies']) for c in current.values()), 8)
        for pid, record in current.items():
            self.assertEqual(record['final_claim'], original[pid]['final_claim'])
            self.assertTrue(all(pid==target or r['from_id']==target for r in record['replies']))
        checkpoint = self.store.get('problem_checkpoint')
        self.assertEqual(checkpoint['current']['defenses'], original)
        lookup = discussion_lookup(self.store, checkpoint, '回顾所有组的质疑')
        self.assertEqual(discussion_view(checkpoint['current'],lookup)['defenses'], original)
        del checkpoint['current']['defenses'][target]
        lookup = discussion_lookup(self.store, checkpoint, '第 5 组呢？')
        self.assertFalse(lookup['group_history'])
        clean = discussion_view(checkpoint['current'],lookup)
        self.assertNotIn(target, clean['defenses'])
        self.assertFalse(any(r['from_id']==target for d in clean['defenses'].values() for r in d['replies']))
        from research_idea.problem_revision import refresh_arguments
        from research_idea.problem_discovery import argument_handoff
        before = self.store.get('problem_checkpoint')['current']
        edited = deepcopy(before)
        next(o for o in edited['opportunities'] if o['id']==target)['question'] = 'A different claim'
        refresh_arguments(before, edited, {target})
        self.assertNotIn(target, edited['defenses'])
        for item in argument_handoff(edited):
            for answer in item.get('defended_claims', []):
                for row in answer['questions'] + answer['replies']:
                    self.assertNotEqual(row['from_id'], target)
        history = classroom(self.store, dict(checkpoint, current=edited), Citations.from_store(self.store), False)
        self.assertTrue(next(t for t in history['teams'] if t['number']==5)['archived'])
        self.assertEqual(sum(len(t['exchanges']) for t in history['teams']), 20)
        self.assertEqual(original, before['defenses'])
        self.run_stage(True)
        counts = Counter(self.backend.stages())
        for stage in ('group_argument', 'group_brainstorm','group_revision','group_exchange','group_defense'):
            self.assertEqual(counts[stage], 5)
        for stage in (*REVIEW_STAGES,'score_idea'):
            self.assertEqual(counts[stage],6)
        for stage in ('brainstorm_ideas', 'explore_problems', 'merge_directions','panel_brainstorm',
                      'map', 'frame_question'):
            self.assertEqual(counts[stage], 1)
        self.assertEqual(self.store.get('status'), 'completed')

    def test_interrupted_group_reuses_completed_calls_and_restores_role(self):
        self.cfg.update(team_mode='groups')
        self.run_stage()
        def stop(task, result):
            if task.stage == 'group_defense':
                raise KeyboardInterrupt
        self.backend.hook = stop
        controller = self.controller()
        with self.assertRaises(KeyboardInterrupt):
            controller.run_questions(interactive=True, continue_problem=True)
        self.assertEqual(controller.active_group, 0)
        self.assertEqual(self.store.get('status'), 'interrupted')
        completed = self.backend.stages()[:-1]
        self.backend.hook = None
        self.controller().run_questions(interactive=True)
        self.assertEqual(self.store.get('status'), 'awaiting_problem_discussion')
        self.assertEqual(self.backend.stages()[len(completed):],
                         ['group_defense', 'group_defense', 'group_defense', 'panel_brainstorm',
                          'group_contribution', 'group_contribution', 'panel_synthesis', *REVIEW_STAGES, 'map'])
        self.assertEqual(len({t.task_id for t in self.backend.tasks}),len(self.backend.tasks)-1)
        self.assertEqual(len(self.backend.inputs('group_defense')), 3)

    def test_treating_inferences_as_observations_requires_a_matching_full_text_result(self):
        self.cfg.update(team_mode='groups')
        self.run_stage()
        self.run_stage(True)
        team = next(iter(self.store.get('group_session')['teams'].values()))
        draft = deepcopy(team['draft'])
        draft['grounding'].update(kind='observation', evidence_ids=['q'])
        context = {'papers': [{'id': 'a'}, {'id': 'b'}], 'evidence': [
            {'id': 'q', 'paper_id': 'a', 'kind': 'author_claim', 'source_kind': 'full_text'}]}
        seed = draft['opportunity']
        with self.assertRaisesRegex(ValueError, 'reported full text'):
            _check_argument(draft, seed, context)
        context['evidence'][0]['kind'] = 'reported_result'
        _check_argument(draft, seed, context)
        draft['contrast']['closest_responses'] = [{'paper_id': 'b', 'evidence_ids': ['q'], 'scope': 'wrong'}]
        with self.assertRaisesRegex(ValueError, 'that paper'):
            _check_argument(draft, seed, context)
        draft['contrast']['closest_responses'][0]['evidence_ids'] = []
        _check_argument(draft, seed, context)
        self.assertEqual(draft['contrast']['closest_responses'][0]['scope'], '')

    def test_mixed_providers_use_real_routing_with_repair_bound_to_each_group(self):
        from research_idea.backends import APIBackend, ClaudeBackend, CodexBackend
        choices = {'brainstorm': dict(backend='claude', model='author-b'),
                   'g1-lead': dict(backend='codex', model='one', reasoning_effort='max'),
                   'g2-lead': dict(backend='deepseek', model='two', reasoning_effort='high'),
                   'g1-critic': dict(backend='anthropic', model='skeptic'),
                   'g2-critic': dict(backend='openai', model='challenge'),
                   'score': dict(backend='codex', model='advisory')}
        self.cfg.update(team_mode='groups', backend='codex', model='host', agent_models=choices)
        calls = []
        def simulate(client, task):
            calls.append((task.stage, model_info(client.config), task.task_id))
            output = DemoBackend().generate(task)
            if (task.stage == 'review_alternatives' and task.model == 'skeptic'
                    and sum(tid == task.task_id for _, _, tid in calls) == 1):
                output.output['findings'][0]['opportunity_id'] = 'another-case'
            return output
        for provider in (APIBackend, ClaudeBackend, CodexBackend):
            self.enterContext(patch.object(provider, 'generate', simulate))
        self.run_stage()
        self.run_stage(True)
        self.run_stage(True)
        self.assertCountEqual([m['model'] for stage,m,_ in calls if stage=='review_alternatives'],
                              ['skeptic','skeptic','challenge'])
        scores = [m['model'] for stage,m,_ in calls if stage=='score_idea']
        self.assertCountEqual(scores[:-1], ['one', 'two'])
        self.assertEqual(scores[-1], 'advisory')
        for step in ('group_brainstorm', 'group_exchange', 'group_contribution'):
            self.assertCountEqual([m['model'] for stage,m,_ in calls if stage==step], ['one','two'])
        self.assertEqual([m['model'] for stage,m,_ in calls if stage=='panel_synthesis'],['author-b'])
        repairs = [k for _,m,k in calls if m['model']=='skeptic']
        self.assertEqual(repairs[0], repairs[1])
        self.assertTrue(all(t.model == 'host' for t in self.backend.tasks))
        self.assertEqual(self.store.get('calls_used'), len(self.backend.tasks) + len(calls))
        self.assertEqual(self.store.get('group_session')['teams']['order']['models']['lead']['model'], 'two')

    def test_no_cap_on_group_totals_does_not_remove_timeout_or_single_limits(self):
        self.store.set_many({'calls_used': 205, 'elapsed_s': 18050})
        groups = self.controller(team_mode='groups', timeout_s=75)
        self.assertTrue(math.isinf(groups.check_budget()))
        groups.run_questions(interactive=True)
        self.assertTrue(all(0 < t.timeout_s <= 75 for t in self.backend.tasks))
        with self.assertRaisesRegex(BudgetExhausted, 'max_calls'):
            self.controller().check_budget()
        with self.assertRaisesRegex(BudgetExhausted, 'group_max_calls'):
            self.controller(team_mode='groups', group_max_calls=202).check_budget()
        with self.assertRaisesRegex(BudgetExhausted, 'group_max_seconds'):
            self.controller(team_mode='groups', group_max_seconds=18000).check_budget()
        self.assertEqual(limit(DEFAULTS, 'max_calls'), 200)
        self.assertEqual(limit(DEFAULTS, 'max_seconds'), 18000)

    def test_batch_options_do_not_reactivate_hidden_assignments(self):
        write_config(self.project, dict(self.cfg, team_mode='groups', agent_models={
            'g3-reader': dict(backend='codex', model='check', reasoning_effort='xhigh')}))
        args = build_parser().parse_args(['run', '--project', str(self.project), '--team-mode', 'single',
            '--agent-model', 'brainstorm=claude:sonnet', '--max-calls', '55'])
        updated, changed = execution_config(args, self.project)
        self.assertTrue(changed)
        write_config(self.project, updated)
        cfg = load_config(self.project)
        self.assertEqual((cfg['team_mode'], cfg['max_calls'], cfg['max_seconds']), ('single', 55, 18000))
        self.assertEqual(cfg['agent_models']['brainstorm']['model'], 'sonnet')
        with self.assertRaisesRegex(ValueError, '多课题组模式已暂停'):
            parse_assignment(cfg, 'g3-reader=codex:check@xhigh')
        # Keep the dormant engine and historical routing independently testable.
        cfg['team_mode'] = 'groups'
        cfg['backend'] = 'codex'
        for stage in ('screen_papers', 'plan_problem_reading', 'read_problem_source'):
            self.assertEqual(stage_role(stage, 3), 'g3-reader')
            self.assertEqual(for_stage(cfg, stage, 3)['model'], 'check')
        cfg.update(parse_assignment(cfg, 'g3-reader=inherit'))
        self.assertIs(for_stage(cfg, 'plan_problem_reading', 3), cfg)
        with self.assertRaises(ValueError):
            parse_assignment(cfg, 'g6-critic=claude:any')
        for bad in (-1, True, '0'):
            with self.assertRaises(ValueError):
                write_config(self.project, dict(cfg, group_max_calls=bad))

    def test_archived_groups_stay_readable_without_reopening_group_launches(self):
        web = WebWorkspace(self.project.parent)
        self.addCleanup(web.close)
        with self.assertRaisesRegex(ValueError, '多课题组模式已暂停'):
            web.configure(self.project.name, {'team_mode': 'groups'})
        self.cfg.update(team_mode='groups', agent_models={'g1-reader': dict(backend='claude', model='alternate')})
        write_config(self.project, self.cfg)
        snap = web.snapshot(self.project.name)
        self.assertEqual((snap['max_calls'], snap['max_seconds']), (200, 18000))
        self.controller().run_questions()
        export_report(self.store)
        compact = web.snapshot(self.project.name, compact=True)
        json.dumps(compact, allow_nan=False)
        self.assertFalse(compact.get('report'))
        self.assertEqual(len(compact['classroom']['teams']), 2)
        self.assertTrue(compact['brief'])
        self.assertTrue(web.report(self.project.name))
        self.assertEqual(set(idea_card(self.store.get('research_brief'))),
                         {'background', 'existing_methods', 'problem', 'motivation', 'idea', 'takeaway'})
        after = web.configure(self.project.name, {'team_mode': 'single'})
        self.assertEqual(after['max_calls'], 200)
        self.assertEqual(after['calls'], compact['calls'])
        self.assertNotIn('g1-reader', after['config']['agent_models'])
        self.assertIn('g1-reader', load_config(self.project)['agent_models'])
        self.assertEqual(after['classroom']['teams'], compact['classroom']['teams'])

    def test_web_new_research_from_offline_classroom_uses_a_real_connection(self):
        self.store.set('demo', True)
        web = WebWorkspace(self.project.parent, output=self.project.parent / 'results')
        self.assertTrue(web.snapshot(self.project.name)['demo'])
        created = web.create(inherit=self.project.name)
        self.assertFalse(created['demo'])
        self.assertEqual(created['config']['backend'], 'codex')
        self.assertTrue(created['config']['auto_search'])
        self.assertEqual(created['calls'], 0)
        self.assertEqual(created['config']['team_mode'], 'single')

    def test_classroom_reports_only_an_actual_running_task(self):
        view = lambda busy: classroom(self.store, {}, Citations.from_store(self.store), busy)['active']
        self.assertIsNone(view(True))
        self.store.begin_task('busy', 'review_alternatives')
        self.store.event('model_context', {'task_id': 'earlier', 'group': 3})
        self.assertIsNone(view(True))
        self.store.event('model_context', {'task_id': 'busy', 'group': 2,
                        'model_choice': {'backend': 'claude', 'model': 'fixture'}})
        self.assertEqual(view(True)['role'], 'g2-critic')
        self.store.begin_task('second', 'group_exchange')
        self.store.event('model_context', {'task_id': 'second', 'group': 1})
        speakers = classroom(self.store, {}, Citations.from_store(self.store), True)['speakers']
        self.assertEqual([s['role'] for s in speakers], ['g1-lead', 'g2-critic'])
        self.store.finish_task('second', {}, {})
        self.assertEqual(view(True)['role'], 'g2-critic')
        self.assertIsNone(view(False))
        self.store.interrupt_running_tasks()
        self.assertIsNone(view(True))

    def test_reader_only_checks_requested_local_text_once_with_its_own_model(self):
        from research_idea.backends import ClaudeBackend
        from research_idea.discussion_sources import investigate_problem
        self.store.put('papers', dict(id='supplied', title='Source equivalence', url='',
            content_kind='full_text', text='Evidence and implications of scope.\n'
            'A local experiment supplies two statements under distinct conditions.\n'))
        calls = []
        def fake(client, task):
            calls.append((task.stage, task.model, payload(task)))
            response = DemoBackend().generate(task)
            if task.stage == 'plan_problem_reading':
                response.output['requests'] = [dict(question='Are the inputs independent?',
                    query='"distinct conditions" implications', paper_ids=['supplied'], relation='same_problem')]
            return response
        self.enterContext(patch.object(ClaudeBackend, 'generate', fake))
        self.enterContext(patch('research_idea.literature.fetch_full_text', side_effect=AssertionError('offline')))
        ctl = self.controller(team_mode='groups', backend='codex', agent_models={
            'g2-reader': dict(backend='claude', model='local-reader')})
        self.enterContext(patch.object(ctl, 'search_once', side_effect=AssertionError('offline')))
        item = dict(id='focus', question='What if both statements are correct?')
        with _assigned(ctl, 2, '查证'):
            reading = investigate_problem(ctl, item)
            self.assertEqual(investigate_problem(ctl, item), reading)
        self.assertEqual([x[:2] for x in calls], [('plan_problem_reading', 'local-reader'),
                                                   ('read_problem_source', 'local-reader')])
        self.assertEqual(calls[0][2]['local_body_ids'], ['supplied'])
        self.assertEqual(calls[1][2]['acquisition_requests'][0]['search_terms'], ['distinct conditions', 'implications'])
        self.assertEqual(reading['requests'][0]['query'], '')
        self.assertFalse(reading['search_performed'])
        self.assertEqual(reading['reading_status'], 'completed')
        self.assertTrue(reading['readings'][0]['evidence_ids'])
        self.assertEqual(ctl.active_group, 0)

    def test_classroom_connects_findings_to_their_source_and_type(self):
        for pid in ('a', 'b'):
            self.store.put('papers', dict(id=pid, title='Work '+pid, url='https://example.org/'+pid))
        row = reading_record({'reading_status': 'completed', 'readings': [
            {'paper_id': 'a', 'reading_points': [
                dict(role='processing', information_type='paper_claim', text='Mechanism', evidence_ids=[]),
                dict(role='research_impact', information_type='reasoned_inference', text='Scope', evidence_ids=[])]},
            {'paper_id': 'b', 'reading_points': [
                dict(role='research_impact', information_type='hypothesis', text='Other explanation', evidence_ids=[])]}
        ]}, 'both')
        note = team_notes({'reading': row}, {}, Citations.from_store(self.store))[0]['text']
        self.assertLess(note.index('example.org/a'), note.index('分析推断'))
        self.assertLess(note.index('Scope'), note.index('example.org/b'))
        self.assertLess(note.index('example.org/b'), note.index('研究猜想'))
        self.assertNotIn('Mechanism', note)
