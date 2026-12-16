"""Argument-first acquisition, selective revisions, and interrupted handoffs."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research_idea.config import DEFAULTS
from research_idea.controller import Controller
from research_idea.demo import DemoBackend
from research_idea.problem_discovery import grounded_contrast, reconsider_after_reading
from research_idea.research_context import expand_task_payload
from research_idea.store import Store


def data(task):
    return expand_task_payload(json.loads(task.prompt.split('BEGIN_RESEARCH_DATA\n')[1].split('\nEND_RESEARCH_DATA')[0]))


class Backend(DemoBackend):
    def __init__(self, hook=None):
        self.calls, self.hook = [], hook

    def generate(self, task):
        self.calls.append(task)
        result = super().generate(task)
        if self.hook:
            self.hook(task, result.output)
        return result


class DevelopmentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name))
        self.addCleanup(self.store.close)
        self.store.set('topic', 'How can agents learn from changing environments?')
        self.config = dict(DEFAULTS, multi_agent=False, backend='demo', auto_search=False, builtin_skills=False,
                           max_calls=80, max_seconds=60)
        self.backend = Backend()
        self.controller().run_questions(interactive=True)
        self.pool = deepcopy(self.store.get('problem_checkpoint')['current'])
        self.ids = [s['id'] for s in self.pool['problem_seeds']]
        self.read_calls = []

    def controller(self, **config):
        return Controller(self.store, self.backend, dict(self.config, **config))

    def test_mixed_agents_both_pauses_repair_score_and_model_provenance(self):
        # Keep routing, prompts, validation, budget, cache and exports real.
        # Only the final calls to vendor backends return synthetic responses.
        from research_idea.agent_models import ROLE_STAGES, model_info
        from research_idea.backends import APIBackend, ClaudeBackend, CodexBackend
        from research_idea.idea_score import assess_idea, current_score
        from research_idea.report import export_report
        from research_idea.web_runtime import reading_views
        from research_idea.citations import Citations
        choices = {'prior': dict(backend='claude', model='sonnet'),
                   'evidence': dict(backend='deepseek', model='same', reasoning_effort='max'),
                   'value': dict(backend='openai', model='same'),
                   'alternative': dict(backend='codex', model='other', reasoning_effort='low'),
                   'score': dict(backend='anthropic', model='judge')}
        assigned_stages = {k: ROLE_STAGES[k] for k in choices}
        config = dict(backend='codex', model='writer', reasoning_effort='high',
                      multi_agent=True, agent_models=choices)
        routed = []
        def fake_generate(client, task):
            routed.append((task.stage, model_info(client.config), task.model, task.task_id))
            result = DemoBackend().generate(task)
            if len(routed) == 1:
                result.output.pop('findings')  # exercises repair on the selected connection
            return result
        for client in (APIBackend, ClaudeBackend, CodexBackend):
            self.enterContext(patch.object(client, 'generate', fake_generate))
        initial = self.store.get('calls_used')
        before = len(self.backend.calls)
        self.controller(**config).run_questions(interactive=True, continue_problem=True)
        self.assertEqual(self.store.get('status'), 'awaiting_problem_discussion')
        self.assertEqual([r[0] for r in routed], [ROLE_STAGES['prior'], *list(assigned_stages.values())[:-1]])
        self.controller(**config).run_questions(interactive=True, continue_problem=True)
        self.assertEqual(self.store.get('status'), 'completed')
        self.assertEqual([r[0] for r in routed], [ROLE_STAGES['prior'], *assigned_stages.values()])
        self.assertTrue(all(t.model == 'writer' for t in self.backend.calls[before:]))
        self.assertEqual(self.backend.calls[-1].stage, 'frame_question')
        self.assertEqual(self.store.get('calls_used')-initial, len(routed)+len(self.backend.calls)-before)
        for role, (stage, choice, model, _) in zip(assigned_stages, routed[1:], strict=True):
            self.assertEqual(choice, model_info(choices[role]))
            self.assertEqual(model, choices[role]['model'])
        self.assertEqual(routed[0], routed[1])
        old = current_score(self.store)
        self.assertTrue(old)
        brief = self.store.get('research_brief')
        cfg = {**config, 'agent_models': {**choices, 'score':dict(backend='openai', model='judge')}}
        self.assertIsNone(current_score(self.store, cfg))
        views = reading_views(self.store, self.store.get('problem_checkpoint'), Citations.from_store(self.store),
                              True, cfg)
        self.assertTrue(views['brief']['score']['can_regrade'])
        self.assertIn('Anthropic', views['brief']['score']['model'])
        self.assertIn('OpenAI', views['brief']['scorer'])
        self.assertIn('DeepSeek', views['review_notes'][1]['model'])
        calls = self.store.get('calls_used')
        assess_idea(self.controller(**cfg))
        assess_idea(self.controller(**cfg))
        self.assertEqual(self.store.get('calls_used'), calls+1)
        self.assertEqual(routed[-1][1]['backend'], 'openai')
        self.assertNotEqual(routed[-1][3], routed[-2][3])
        self.assertEqual(brief, self.store.get('research_brief'))
        md, js = export_report(self.store, self.store.project)
        exported = json.loads(js.read_text(encoding='utf-8'))
        self.assertEqual(exported['idea_score_model']['backend'], 'openai')
        self.assertEqual(exported['problem_review_models']['review_prior_work']['model'], 'sonnet')
        self.assertIn('主研究者 · Codex CLI · writer', md.read_text(encoding='utf-8'))
        self.assertIn('复核模型 · Claude Code · sonnet', md.read_text(encoding='utf-8'))
        self.assertIn('评分模型 · OpenAI API · judge', md.read_text(encoding='utf-8'))

    def test_change_one_reviewer_reuses_peers_and_rechecks_changed_explanation(self):
        from research_idea.backends import ClaudeBackend
        calls = []
        def generate(client, task):
            calls.append((task.stage, task.model))
            result = DemoBackend().generate(task)
            if task.stage == 'review_prior_work':
                result.output['findings'][0]['challenge'] = 'Distinct condition from ' + task.model
            return result
        self.enterContext(patch.object(ClaudeBackend, 'generate', generate))
        choices = {k:dict(backend='claude', model='model-a') for k in ('prior','value','evidence','alternative')}
        config = dict(backend='codex', model='writer', multi_agent=True, agent_models=choices)
        self.controller(**config).discover_problems(pool=self.pool)
        self.assertEqual(len(calls), 4)
        calls.clear()
        choices['prior'] = dict(backend='claude', model='model-b')
        self.controller(**config).discover_problems(pool=self.pool)
        self.assertEqual(calls, [('review_prior_work', 'model-b'), ('review_alternatives', 'model-a')])
        calls.clear()
        self.controller(**config).discover_problems(pool=self.pool)
        self.assertEqual(calls, [])

    def test_comparison_distinguishes_full_text_abstract_and_title_only(self):
        context = {'papers': [dict(id='a', content_kind='full_text'),
                              dict(id='b', content_kind='abstract'), dict(id='c', content_kind='abstract')],
                   'literature_landscape': {'paper_notes': [
                       dict(paper_id='b', basis='abstract'), dict(paper_id='c', basis='title_only')]},
                   'evidence': [dict(id='ea', paper_id='a', source_kind='full_text')]}
        contrast = {'closest_responses': [
            dict(paper_id='a', scope='Testing limited to delayed feedback.', evidence_ids=['ea']),
            dict(paper_id='b', scope='Authors report immediate adaptation.', evidence_ids=[]),
            dict(paper_id='c', scope='Title makes it sound solved.', evidence_ids=[])]}
        rows = grounded_contrast(contrast, context)['closest_responses']
        self.assertEqual([r['basis'] for r in rows], ['full_text', 'abstract', 'lead'])
        self.assertEqual(rows[2]['scope'], '')
        self.assertEqual(rows[0]['scope'], contrast['closest_responses'][0]['scope'])
        contrast['closest_responses'][1]['evidence_ids'] = ['ea']
        with self.assertRaisesRegex(ValueError, 'that paper'):
            grounded_contrast(contrast, context)

    def test_one_existing_question_keeps_its_contrast_without_inventing_other_topics(self):
        cp = self.store.get('problem_checkpoint')
        cp['current']['problem_seeds'] = cp['current']['problem_seeds'][:1]
        self.store.set('problem_checkpoint', cp)
        self.controller().run_questions(interactive=True, continue_problem=True)
        case_id = self.ids[0]
        args = self.store.get('problem_contrasts')[case_id]
        self.controller().run_questions(interactive=True, continue_problem=True)
        mapped = data(next(t for t in self.backend.calls if t.stage == 'map'))
        handoff = data(next(t for t in self.backend.calls if t.stage == 'frame_question'))['argument_handoff']
        self.assertEqual(len(handoff), 1)
        self.assertEqual(mapped['problem_contrasts'], {case_id: args})
        self.assertEqual(handoff[0]['contrast'], args)
        self.assertEqual(handoff[0]['entry'], args['entry'])
        self.assertTrue(handoff[0]['comparison']['if_resolved'])
        self.assertEqual(handoff[0]['member_arguments'], [])
        self.assertEqual([t.stage for t in self.backend.calls].count('deepen_problem'), 1)

    def read(self, controller, seed, *, analysis):
        self.read_calls.append(seed['id'])
        self.assertEqual(len(self.store.get('problem_cases')), len(self.ids))
        self.assertIn('bottleneck_hypothesis', analysis['opportunity'])
        self.assertTrue(analysis['response_analysis'])
        paper_id = 'source-' + seed['id']
        self.store.put('papers', {'id': paper_id, 'title': 'Concrete existing response',
            'url': 'https://example.org/' + paper_id, 'content_kind': 'full_text',
            'text': 'The existing method revises future decisions after receiving feedback.'})
        return {'readings': [{'paper_id': paper_id, 'evidence_ids': [],
                             'reading_question': analysis['opportunity']['bottleneck_hypothesis']}]}

    def revise_second(self, task, output):
        if task.stage != 'reconsider_problems':
            return
        before = data(task)['problem_analyses']
        self.assertEqual(len(before), len(self.ids))
        updated = deepcopy(before[1])
        updated['opportunity']['bottleneck_hypothesis'] = 'Feedback arrives after an irreversible action.'
        updated['opportunity']['research_need'] = 'Understand when timely correction is possible.'
        updated['contrast']['distinction'] = 'Could the same information still change the first action?'
        updated['contrast']['entry'].update(signal='Time of feedback relative to the action.',
                                            access='The action and correction share one recorded decision ID.')
        updated['response_analysis'][0]['why_it_remains'] = 'Correction can improve later actions, not undo prior ones.'
        updated['explanation_comparison'][0]['explanation'] = 'Timing rather than missing information.'
        updated['revision_reason'] = 'The first source resolves the assumed lack of information.'
        output['case_updates'] = [updated]
        output['changes'] = [{'previous_ids': [self.ids[1]], 'current_ids': [self.ids[1]],
            'reason': updated['revision_reason'], 'evidence_ids': []}]

    def test_reading_follows_analysis_and_only_affected_case_changes_before_selection(self):
        self.backend.hook = self.revise_second
        with patch('research_idea.discussion_sources.investigate_problem', side_effect=self.read):
            self.controller().run_questions(interactive=True, continue_problem=True)
        stages = [t.stage for t in self.backend.calls]
        self.assertEqual(stages.count('deepen_problem'), len(self.ids))
        self.assertEqual(stages.count('reconsider_problems'), 1)
        self.assertLess(stages.index('reconsider_problems'), stages.index('map'))
        initial = self.store.get('problem_development')['initial']
        mapping = data(next(t for t in self.backend.calls if t.stage == 'map'))
        self.assertEqual(mapping['problem_cases'][0], initial[self.ids[0]]['opportunity'])
        self.assertEqual(mapping['problem_cases'][1]['bottleneck_hypothesis'],
                         'Feedback arrives after an irreversible action.')
        self.assertEqual(mapping['response_analyses'][self.ids[1]][0]['why_it_remains'],
                         'Correction can improve later actions, not undo prior ones.')
        self.assertEqual(mapping['explanation_comparisons'][self.ids[1]][0]['explanation'],
                         'Timing rather than missing information.')
        self.assertEqual(mapping['problem_contrasts'][self.ids[0]], initial[self.ids[0]]['contrast'])
        self.assertEqual(mapping['problem_contrasts'][self.ids[1]]['distinction'],
                         'Could the same information still change the first action?')
        self.assertEqual(mapping['problem_contrasts'][self.ids[1]]['entry']['signal'],
                         'Time of feedback relative to the action.')
        checkpoint = self.store.get('problem_checkpoint')
        self.assertEqual(checkpoint['kind'], 'problem')
        self.assertEqual(checkpoint['state'], 'discussing')
        self.assertNotIn('frame_question', stages)
        journal = next(iter(self.store.get('problem_reconsiderations').values()))
        self.assertEqual(journal['analyses_before'][0], journal['analyses_after'][0])
        self.assertNotEqual(journal['analyses_before'][1], journal['analyses_after'][1])

    def test_resume_after_new_source_does_not_repeat_initial_analysis_or_completed_reading(self):
        failed = False
        def interrupted(controller, seed, *, analysis):
            nonlocal failed
            if seed['id'] == self.ids[1] and not failed:
                failed = True
                raise RuntimeError('interrupted during second source')
            return self.read(controller, seed, analysis=analysis)
        with patch('research_idea.discussion_sources.investigate_problem', side_effect=interrupted):
            with self.assertRaisesRegex(RuntimeError, 'second source'):
                self.controller().run_questions(interactive=True, continue_problem=True)
            self.assertTrue(self.store.rows('papers'))
            saved_context = deepcopy(self.store.get('problem_development')['context'])
            self.controller(max_calls=100).run_questions(interactive=True)
        stages = [t.stage for t in self.backend.calls]
        self.assertEqual(stages.count('deepen_problem'), len(self.ids))
        self.assertEqual(self.read_calls, self.ids)
        self.assertEqual(self.store.get('problem_development')['context'], saved_context)
        self.assertEqual(stages.count('reconsider_problems'), 1)

    def test_no_reading_keeps_analyses_without_revision_call(self):
        with patch('research_idea.discussion_sources.investigate_problem',
                   return_value={'readings': [], 'search_status': 'no_results'}):
            self.controller().run_questions(interactive=True, continue_problem=True)
        self.assertNotIn('reconsider_problems', [t.stage for t in self.backend.calls])
        self.assertFalse(any(t.stage.startswith('review_') for t in self.backend.calls))
        self.assertNotIn('independent_reviews', data(self.backend.calls[-1]))
        self.assertEqual(self.store.get('problem_cases'),
                         [v['opportunity'] for v in self.store.get('problem_development')['initial'].values()])

    def test_reviews_see_whole_pool_independently_and_only_their_case_guides_reading(self):
        from research_idea.report import export_report
        snapshots = {}
        def annotate(task, result):
            if task.stage.startswith('review_'):
                result['cross_case_insight'] = 'HANDOFF-' + task.stage
                for finding in result['findings']:
                    finding['reading_question'] = task.stage + ' for ' + finding['opportunity_id']
            self.revise_second(task, result)
        def read(controller, seed, *, analysis):
            snapshots[seed['id']] = deepcopy(analysis['independent_reviews'])
            return self.read(controller, seed, analysis=analysis)
        self.backend.hook = annotate
        enabled = dict(multi_agent=True, builtin_skills=True)
        with patch('research_idea.discussion_sources.investigate_problem', side_effect=read):
            self.controller(**enabled).run_questions(interactive=True, continue_problem=True)
        self.assertEqual(self.store.get('status'), 'awaiting_problem_discussion')
        roles = ['review_prior_work', 'review_tractability', 'review_significance', 'review_alternatives']
        reviews = [t for t in self.backend.calls if t.stage in roles]
        self.assertEqual([t.stage for t in reviews], roles)
        self.assertEqual(data(reviews[0]), data(reviews[1]))
        self.assertEqual(data(reviews[0]), data(reviews[2]))
        cross = data(reviews[3])
        self.assertEqual(set(cross) - set(data(reviews[0])), {'peer_findings'})
        for thread in cross['peer_findings']:
            self.assertEqual(set(thread['opinions']), set(roles[:3]))
            self.assertNotIn('reading_question', str(thread))
        self.assertNotIn('peer_findings', data(reviews[0]))
        for task in reviews:
            self.assertIn('LOADED REFERENCE: reviews.md', task.prompt)
            self.assertNotIn('HANDOFF-', task.prompt)
            self.assertEqual({p['id'] for p in data(task)['comparison_cards']}, set(self.ids))
            self.assertEqual(data(task)['comparison_cards'], self.store.get('problem_review_cards'))
            self.assertNotIn('problem_discussion', data(task))
            self.assertEqual(data(task)['topic'], self.store.get('topic'))
        self.assertEqual(set(snapshots), set(self.ids))
        for pid, findings in snapshots.items():
            self.assertEqual(set(findings), set(roles))
            for role, finding in findings.items():
                self.assertEqual(finding['reading_question'], role + ' for ' + pid)
        for stage in ['reconsider_problems', 'map']:
            received = data(next(t for t in self.backend.calls if t.stage == stage))
            for role in roles:
                incoming = received['independent_reviews'][role]
                self.assertEqual(incoming['cross_case_insight'], 'HANDOFF-' + role)
                self.assertEqual(incoming['findings'], [
                    {k: v for k, v in f.items() if k not in {'question', 'reading_question'}}
                    for f in self.store.get('problem_reviews')[role]['findings']])
            self.assertEqual(received['review_routes'],
                             [{'current_id': pid, 'previous_ids': [pid]} for pid in self.ids])
        self.assertEqual(received['reading_changes'][0]['current_ids'], [self.ids[1]])
        self.assertNotIn('independent_reviews', self.store.get('problem_model'))
        self.controller(**enabled).run_questions(interactive=True, continue_problem=True)
        self.assertEqual(self.store.get('status'), 'completed')
        self.assertEqual([t.stage for t in self.backend.calls[-2:]], ['frame_question', 'score_idea'])
        for task in self.backend.calls[-2:]:
            self.assertNotIn('HANDOFF-', task.prompt)
        self.assertIn('review_decision', data(self.backend.calls[-2])['argument_handoff'][0]['comparison'])
        self.assertNotIn('review_decision', self.backend.calls[-1].prompt)
        md, js = export_report(self.store, self.store.project)
        self.assertEqual(json.loads(js.read_text(encoding='utf-8'))['problem_reviews'], self.store.get('problem_reviews'))
        report = md.read_text(encoding='utf-8')
        self.assertIn('从哪里入手，为什么有希望', report)
        self.assertIn('选题复核记录', report)
        self.assertIn('HANDOFF-review_tractability', report)

    def test_focus_is_per_question_and_confidence_never_ranks_the_topic_or_the_score(self):
        from research_idea.judgments import why_text
        from research_idea.report import export_report
        from research_idea.web_runtime import reading_views
        from research_idea.citations import Citations

        def annotate(task, output):
            if task.stage in ('review_prior_work', 'review_tractability', 'review_significance'):
                self.assertNotIn('peer_findings', data(task))
                output['findings'].reverse()
                for finding in output['findings']:
                    first = finding['opportunity_id'] == self.ids[0]
                    pivotal = 'review_significance' if first else 'review_prior_work'
                    finding['assessment'].update(
                        judgment=task.stage + ' ' + finding['opportunity_id'], confidence='low',
                        impact='pivotal' if task.stage == pivotal else 'supporting')
            elif task.stage == 'review_alternatives':
                for thread in data(task)['peer_findings']:
                    pid = thread['opportunity_id']
                    role = 'review_significance' if pid == self.ids[0] else 'review_prior_work'
                    self.assertEqual(thread['focus_roles'], [role])
                    self.assertEqual(thread['opinions'][role]['assessment']['judgment'], role + ' ' + pid)
                for finding in output['findings']:
                    expected = 'review_significance' if finding['opportunity_id'] == self.ids[0] else 'review_prior_work'
                    self.assertEqual(finding['responds_to'], expected)
                    finding['assessment']['impact'] = 'supporting'
            elif task.stage == 'map':
                for c in output['problem_comparisons']:
                    c['review_decision'].update(confidence='low' if c['opportunity_id']==self.ids[0] else 'high',
                                                basis='Reason for the priority decision')
            elif task.stage == 'frame_question':
                self.assertIn('Reason for the priority decision', task.prompt)
                output['assessment'].update(confidence='low', judgment='The author’s own tentative explanation')
            elif task.stage == 'score_idea':
                self.assertNotIn('The author’s own tentative explanation', task.prompt)
                self.assertNotIn('Reason for the priority decision', task.prompt)
                self.assertNotIn('assessment', data(task)['idea'])
                output.update(overall='9')
                output['assessment'].update(confidence='low', judgment='Independent reason for scoring')

        self.backend.hook = annotate
        c = self.controller(multi_agent=True)
        with patch('research_idea.discussion_sources.investigate_problem', return_value=None) as read:
            c.run_questions(interactive=True, continue_problem=True)
        self.assertEqual([r.kwargs['analysis']['focus_roles'] for r in read.call_args_list],
                         [['review_significance'], ['review_prior_work']])
        self.assertEqual(self.store.get('problem_model')['selected_problems'][0]['opportunity_id'], self.ids[0])
        before = self.store.get('calls_used')
        c.run_questions(interactive=True, continue_problem=True)
        self.assertEqual(self.store.get('calls_used'), before+2)
        self.assertIn('The author’s own tentative explanation', why_text(self.store))
        self.assertIn('Independent reason for scoring', why_text(self.store, 'score'))
        self.assertIn('选题时的原始意见', why_text(self.store, 'prior'))
        views = reading_views(self.store, self.store.get('problem_checkpoint'), Citations.from_store(self.store), True)
        self.assertEqual(views['brief']['score']['overall'], 9)
        self.assertEqual(views['brief']['score']['assessment']['level'], '初步猜想')
        self.assertEqual(views['brief']['assessment']['confidence'], 'low')
        self.assertEqual(views['discussion']['questions'][0]['decision']['basis'], 'Reason for the priority decision')
        self.assertIn('assessment', views['review_notes'][0]['findings'][0])
        md, js = export_report(self.store, self.store.project)
        report = md.read_text(encoding='utf-8')
        for text in ['初步猜想', '最拿不准的地方', '什么会改变判断', 'Independent reason for scoring']:
            self.assertIn(text, report)
        self.assertEqual(json.loads(js.read_text(encoding='utf-8'))['research_brief']['assessment']['confidence'], 'low')
        self.assertEqual(self.store.get('calls_used'), before+2)

    def test_high_confidence_does_not_promote_an_abstract_to_full_text_evidence(self):
        from research_idea.judgments import review_focus
        def finding(level, impact, source):
            return {'assessment': dict(confidence=level, impact=impact),
                    'sources': [dict(basis=source, evidence_ids=['e'])]}
        self.assertEqual(review_focus({
            'uncertain_but_peripheral': finding('low', 'supporting', 'lead'),
            'abstract_only': finding('high', 'pivotal', 'abstract'),
            'pivotal': finding('low', 'pivotal', 'full_text'),
            'grounded': finding('high', 'pivotal', 'full_text'),
            'old': {},
        }), ['pivotal', 'abstract_only'])

    def test_invalid_decision_evidence_gets_one_repair_and_no_extra_review_or_score(self):
        def broken_reference(task, result):
            if task.stage == 'frame_question' and not any(t.stage==task.stage for t in self.backend.calls[:-1]):
                result['assessment']['evidence_ids'] = ['ev_unknown']
        self.backend.hook = broken_reference
        c = self.controller(multi_agent=False)
        c.run_questions(interactive=True, continue_problem=True)
        self.assertIn('assessment', self.store.get('problem_model')['problem_comparisons'][0])
        c.run_questions(interactive=True, continue_problem=True)
        self.assertEqual([t.stage for t in self.backend.calls[-2:]], ['frame_question','frame_question'])
        self.assertFalse(any(t.stage.startswith('review_') or t.stage == 'score_idea' for t in self.backend.calls))
        self.assertEqual(self.store.get('research_brief')['assessment']['evidence_ids'], [])

    def test_review_can_redirect_real_selection_reading_and_the_confirmed_claim(self):
        """Only the search transport and model responses are fixtures."""
        from research_idea.literature import normalize_paper
        question = 'Does the feedback arrive before the action can be changed?'
        topic = normalize_paper(dict(id='topic', title='Agent feedback timing',
            abstract='Error counts only.', content_kind='full_text', text='Errors were aggregated by day.'))
        source = normalize_paper(dict(id='signal', title='Timestamps in delayed quality control',
            abstract='Matched event times include correction and commitment.',
            content_kind='full_text', text='Each correction was logged after the action became irreversible.'))
        self.store.set('search_ledger', {'timing': {'query': 'agent feedback timing',
            'status': 'completed', 'metadata': [topic, source]}})

        def answer(task, result):
            payload = data(task)
            if task.stage == 'review_tractability':
                row = next(f for f in result['findings'] if f['opportunity_id'] == self.ids[1])
                row['reading_question'] = question
            elif task.stage == 'plan_problem_reading' and payload['problem_seed']['id'] == self.ids[1]:
                self.assertEqual(payload['problem_analysis']['focus_roles'][0], 'review_tractability')
                finding = payload['problem_analysis']['independent_reviews']['review_tractability']
                result['requests'] = [dict(question=finding['reading_question'], paper_ids=[],
                                           query='agent feedback timing', relation='information_access')]
            elif task.stage == 'screen_papers':
                self.assertEqual(payload['comparison_search']['questions'][0]['question'], question)
                self.assertEqual({p['id'] for p in payload['papers']}, {'topic', 'signal'})
                result['selected'] = [r for r in result['selected'] if r['paper_id'] == 'signal']
            elif task.stage == 'read_problem_source':
                self.assertEqual(payload['paper_id'], 'signal')
                self.assertEqual(payload['acquisition_requests'][0]['relation'], 'information_access')
                self.assertEqual(payload['reading_question'], question)
                result['observations'][0].update(quote=source['text'], statement='Correction arrived late.')
            elif task.stage == 'reconsider_problems':
                self.revise_second(task, result)
                evidence = next(e for e in payload['evidence'] if e['paper_id'] == 'signal')
                self.assertEqual(evidence['quote'], source['text'])
                update = result['case_updates'][0]
                update['contrast']['entry'].update(access='Match the two timestamps for one action.',
                                                    evidence_ids=[evidence['id']])
                result['changes'][0]['evidence_ids'] = [evidence['id']]
            elif task.stage == 'map':
                decision = result['problem_comparisons'][1]['review_decision']
                evidence = next(e for e in payload['evidence'] if e['paper_id'] == 'signal')
                decision.update(confidence='high', basis='Correction arrived late.', evidence_ids=[evidence['id']])
                form = result['formulation'][0]
                form.update(member_ids=[self.ids[1]], opportunity=deepcopy(payload['problem_cases'][1]),
                            scope_reason='Timing explains why retrospective correctness may not help.')
        self.backend.hook = answer
        cfg = dict(multi_agent=True, auto_search=True, backend='codex')
        with patch.object(Controller, 'search_once', return_value='timing') as search, \
                patch('research_idea.controller.enrich_screening_pool',
                      side_effect=lambda pool, **kw: (pool, {'attempted': 0, 'enriched': 0, 'pages': []})):
            self.controller(**cfg).run_questions(interactive=True, continue_problem=True)
            self.assertEqual(search.call_count, 1)
            self.assertEqual(search.call_args.kwargs['purpose'], 'strategy')
            self.controller(**cfg).run_questions(interactive=True, continue_problem=True)
        self.assertEqual([t.stage for t in self.backend.calls].count('read_problem_source'), 1)
        self.assertEqual(self.store.get('problem_model')['selected_problems'][0]['opportunity_id'], self.ids[1])
        self.assertIn('Match the two timestamps', self.store.get('research_brief')['why_tractable'])
        self.assertIn('Timing explains', self.store.get('research_brief')['why_priority'])
        from research_idea.judgments import why_text
        self.assertIn('Timestamps in delayed quality control', why_text(self.store))
        self.assertNotIn('ev_', why_text(self.store))

    def test_same_cards_without_author_recommendations_or_proposal_order(self):
        from research_idea.problem_reviews import comparison_cards
        def recommend(task, result):
            if task.stage == 'deepen_problem':
                result['opportunity']['why_it_matters'] = 'AUTHOR RECOMMENDATION'
                result['revision_reason'] = 'AUTHOR RECOMMENDATION'
        self.backend.hook = recommend
        self.controller(multi_agent=True).discover_problems(pool=self.pool)
        contrasts = self.store.get('problem_contrasts')
        cases = self.store.get('problem_cases')
        cards = comparison_cards(reversed(cases), contrasts)
        self.assertEqual(cards, self.store.get('problem_review_cards'))
        for task in self.backend.calls:
            if task.stage.startswith('review_'):
                self.assertNotIn('AUTHOR RECOMMENDATION', task.prompt)
                self.assertEqual(data(task)['comparison_cards'], cards)
                self.assertEqual(data(task)['constraints'], self.config['constraints'])
        self.assertIn('AUTHOR RECOMMENDATION', self.backend.calls[-1].prompt)
        for card in cards:
            self.assertEqual(card['entry'], contrasts[card['id']]['entry'])
            self.assertEqual(card['what_changes'], contrasts[card['id']]['what_changes'])

    def test_resume_uses_completed_review_after_budget_interrupts_second(self):
        from research_idea.controller import BudgetExhausted
        cap = self.store.get('calls_used') + len(self.ids) + 1
        with self.assertRaises(BudgetExhausted):
            self.controller(multi_agent=True, max_calls=cap).run_questions(
                interactive=True, continue_problem=True)
        self.assertEqual(self.store.get('calls_used'), cap)
        self.assertEqual(list(self.store.get('problem_reviews')), ['review_prior_work'])
        self.controller(multi_agent=True).run_questions(interactive=True, continue_problem=True)
        stages = [t.stage for t in self.backend.calls]
        self.assertEqual(stages.count('deepen_problem'), len(self.ids))
        self.assertEqual(stages.count('review_prior_work'), 1)
        self.assertEqual(stages.count('review_tractability'), 1)
        self.assertEqual(stages[-1], 'map')
        self.assertEqual(stages.count('review_significance'), 1)
        self.assertEqual(stages.count('review_alternatives'), 1)
        self.assertEqual(self.store.get('calls_used'), cap + 4)
        self.assertEqual(len(data(self.backend.calls[-1])['independent_reviews']), 4)

    def test_cross_review_follows_identity_and_explicit_split_merge_links(self):
        from research_idea.problem_reviews import INDEPENDENT_STAGES, peer_findings, review_handoff
        ids = ('a', 'b', 'c')
        reviews = {role: {'cross_case_insight': 'includes retired c',
                          'findings': [dict(opportunity_id=k, challenge=role + k) for k in order]}
                   for role, order in zip(INDEPENDENT_STAGES, (ids, ids[::-1], ('b', 'c', 'a')))}
        for thread in peer_findings([dict(id=k) for k in ids], reviews):
            for role, note in thread['opinions'].items():
                self.assertEqual(note['challenge'], role + thread['opportunity_id'])
        routed = review_handoff(reviews, [dict(id=i) for i in ('x', 'y', 'c')], [
            dict(previous_ids=['a'], current_ids=['x', 'y']),
            dict(previous_ids=['b'], current_ids=['y']),
            dict(previous_ids=['c'], current_ids=[]),
            dict(previous_ids=[], current_ids=['c'])])
        self.assertEqual([r['previous_ids'] for r in routed['review_routes']], [['a'], ['a', 'b'], []])
        for block in routed['independent_reviews'].values():
            self.assertEqual(block['cross_case_insight'], '')
            self.assertCountEqual([f['opportunity_id'] for f in block['findings']], ['a', 'b'])

    def test_blind_assessment_is_advisory_cached_and_visible_in_every_view(self):
        from research_idea.web_runtime import reading_views
        from research_idea.citations import Citations
        from research_idea.idea_score import current_score, assess_idea, DIMENSIONS, LEARNING
        from research_idea.judgments import why_text
        from research_idea.report import export_report
        def low_mark(task, output):
            if task.stage == 'score_idea':
                output.update(overall='2', objection='Can it be distinguished?', improvement='Separate the signals.')
        self.backend.hook = low_mark
        c = self.controller(multi_agent=True, builtin_skills=True)
        c.run_questions(continue_problem=True)
        before = self.store.get('problem_model')
        self.assertIsNone(current_score(self.store))
        c.run_questions(continue_problem=True)
        self.assertEqual(before, self.store.get('problem_model'))
        self.assertEqual(self.store.get('status'), 'completed')
        task = self.backend.calls[-1]
        self.assertEqual(task.stage, 'score_idea')
        self.assertIn('LOADED REFERENCE: scoring.md', task.prompt)
        self.assertIn('若猜错', task.prompt)
        self.assertIn('if_refuted', task.prompt)
        self.assertLess(task.output_schema['required'].index('learning'), task.output_schema['required'].index('overall'))
        self.assertIn('有方向的猜想', self.backend.calls[-2].prompt)
        payload = data(task)
        self.assertEqual(payload['idea']['research_claim'], self.store.get('research_brief')['research_claim'])
        self.assertNotIn('why_priority', payload['idea'])
        self.assertFalse(set(payload) & {'problem_model', 'problem_reviews', 'independent_reviews',
                                         'idea_score', 'discussion_handoff', 'argument_handoff'})
        used = self.store.get('calls_used')
        score = assess_idea(c)
        self.assertEqual(score['overall'], 2)
        self.assertTrue(all(isinstance(score[k]['score'], int) for k in DIMENSIONS))
        c.run_questions()
        self.assertEqual(self.store.get('calls_used'), used)
        self.assertEqual(assess_idea(c), score)
        views = reading_views(self.store, self.store.get('problem_checkpoint'), Citations.from_store(self.store), True)
        self.assertEqual(len(views['review_notes']), 4)
        self.assertEqual(len(views['brief']['score']['dimensions']), 4)
        self.assertEqual(views['brief']['score']['overall'], 2)
        self.assertEqual(views['brief']['score']['learning'], [
            dict(label=label, text=score['learning'][key]) for key, label in LEARNING.items()])
        self.assertTrue(views['discussion']['questions'][0]['decision']['judgment'])
        md, js = export_report(self.store, self.store.project)
        self.assertIn('Idea 评分 · 2/10', md.read_text(encoding='utf8'))
        for statement in score['learning'].values():
            self.assertIn(statement, md.read_text(encoding='utf8'))
            self.assertIn(statement, why_text(self.store, 'score'))
        self.assertEqual(json.loads(js.read_text(encoding='utf8'))['idea_score'], score)

    def test_old_mark_remains_readable_until_explicit_regrade_and_survives_failed_attempt(self):
        from research_idea.citations import Citations
        from research_idea.controller import OutputValidationError
        from research_idea.idea_score import assess_idea, current_score, score_markdown
        from research_idea.web_runtime import reading_views
        controller = self.controller(multi_agent=True)
        controller.run_questions(continue_problem=True)
        controller.run_questions(continue_problem=True)
        old = self.store.get('idea_score')
        old.pop('rubric_version')
        old['result'].pop('learning')
        self.store.set('idea_score', old)
        # Simulate the old task cache, whose ID used the previous schema version.
        self.store.db.execute("DELETE FROM tasks WHERE stage='score_idea'")
        brief = self.store.get('research_brief')
        used = self.store.get('calls_used')
        citations = Citations.from_store(self.store)
        # The built-in skill manifest changes when just the scoring reference
        # changes. A frame cache hit must not silently replace or bill a mark.
        controller.skill_key = 'updated-scoring-reference'
        controller.run_questions()
        controller.run_questions()
        self.assertEqual(self.store.get('idea_score'), old)
        self.assertEqual(current_score(self.store), old['result'])
        self.assertIsNone(current_score(self.store, controller.config))
        self.assertNotIn('如果猜想被推翻', score_markdown(old['result'], citations))
        view = reading_views(self.store, self.store.get('problem_checkpoint'), citations, True, controller.config)
        self.assertEqual(view['brief']['score']['learning'], [])
        self.assertTrue(view['brief']['score']['can_regrade'])
        self.assertEqual(self.store.get('calls_used'), used)
        self.backend.hook = lambda task, result: result['learning'].update(if_refuted=' ')
        with self.assertRaisesRegex(OutputValidationError, 'distinguishing signal'):
            assess_idea(controller)
        self.assertEqual(self.store.get('idea_score'), old)
        self.backend.hook = None
        fresh = assess_idea(controller)
        self.assertTrue(fresh['learning']['if_refuted'])
        self.assertEqual(current_score(self.store, controller.config), fresh)
        self.assertEqual(assess_idea(controller), fresh)
        self.assertEqual(self.store.get('calls_used'), used + 3)
        self.assertEqual(self.store.get('research_brief'), brief)
        archived = self.store.db.execute("SELECT payload FROM events WHERE kind='idea_score_archived'").fetchall()
        self.assertEqual([json.loads(r[0]) for r in archived], [old])

    def test_optional_assessment_exhaustion_then_manual_scoring_and_revision(self):
        from research_idea.idea_score import assess_idea, current_score, delivery_for_discussion
        c = self.controller(multi_agent=True)
        c.run_questions(continue_problem=True)
        cap = self.store.get('calls_used') + 1
        self.controller(multi_agent=True, max_calls=cap).run_questions(continue_problem=True)
        self.assertEqual(self.store.get('status'), 'completed')
        written = self.store.get('research_brief')
        self.assertTrue(written['research_claim'])
        self.assertIsNone(current_score(self.store))
        score = assess_idea(self.controller())
        self.assertEqual(self.store.get('calls_used'), cap+1)
        self.assertEqual(written, self.store.get('research_brief'))
        checkpoint = self.store.get('problem_checkpoint')
        self.store.set('status', 'awaiting_problem_discussion')
        self.assertIsNone(current_score(self.store))
        prior = delivery_for_discussion(self.store, checkpoint)['previous_delivery']
        self.assertEqual(prior['advisory_review'], score)
        self.assertEqual(prior['research_claim'], written['research_claim'])
        checkpoint['revision'] += 1
        self.assertEqual(delivery_for_discussion(self.store, checkpoint), {})
        self.store.set_many({'research_brief': {**written, 'title': 'Changed'}, 'status': 'completed'})
        self.assertIsNone(current_score(self.store))

    def test_invalid_assessment_gets_one_repair_without_losing_completed_brief(self):
        from research_idea.idea_score import current_score
        def malformed(task, output):
            if task.stage == 'score_idea':
                output['novelty']['score'] = '11'
        self.backend.hook = malformed
        c = self.controller(multi_agent=True)
        c.run_questions(continue_problem=True)
        c.run_questions(continue_problem=True)
        self.assertEqual([t.stage for t in self.backend.calls[-3:]], ['frame_question', 'score_idea', 'score_idea'])
        self.assertEqual(self.store.get('status'), 'completed')
        self.assertTrue(self.store.get('research_brief')['research_claim'])
        self.assertIsNone(current_score(self.store))

    def test_score_comparisons_require_matching_paper_and_do_not_assert_title_overlap(self):
        from research_idea.idea_score import assess_idea
        from research_idea.controller import OutputValidationError
        c = self.controller()
        c.run_questions(continue_problem=True)
        c.run_questions(continue_problem=True)
        self.assertNotIn('score_idea', [t.stage for t in self.backend.calls])
        context = {'papers': [{'id': 'a', 'title': 'Same words'}, {'id': 'b', 'title': 'Other paper'}],
                   'evidence': [dict(id='e', paper_id='b', source_kind='full_text')]}
        def compare(task, output):
            output['comparisons'] = [dict(paper_id='a', overlap='Already solved', difference='Nothing',
                                          evidence_ids=ids)]
        ids = ['e']
        self.backend.hook = compare
        with self.assertRaisesRegex(OutputValidationError, 'from that paper'):
            assess_idea(c, context)
        ids = []
        ref = assess_idea(c, context)['comparisons'][0]
        self.assertEqual((ref['basis'], ref['overlap'], ref['difference']), ('lead', '', ''))

    def test_followup_receives_current_objection_only_when_reopening_the_brief(self):
        from research_idea.conversation import append_message
        from research_idea.problem_dialogue import discuss, WAITING
        from research_idea.idea_score import current_score
        c = self.controller(multi_agent=True)
        c.run_questions(continue_problem=True)
        c.run_questions(continue_problem=True)
        score = current_score(self.store)
        checkpoint = self.store.get('problem_checkpoint')
        checkpoint['state'] = 'discussing'
        self.store.set_many({'problem_checkpoint': checkpoint, 'status': WAITING})
        discuss(c, append_message(self.store, 'user', '这条异议的根据是什么？'))
        first = data(self.backend.calls[-1])
        self.assertEqual(first['previous_delivery']['advisory_review'], score)
        self.assertEqual(first['previous_delivery']['assessment'], self.store.get('research_brief')['assessment'])
        self.assertNotIn('previous_delivery', first.get('research_intent', {}))
        discuss(c, append_message(self.store, 'user', '保留问题，先不采纳这条建议。'))
        self.assertNotIn('previous_delivery', data(self.backend.calls[-1]))
        self.assertIsNone(current_score(self.store))
        c.run_questions(continue_problem=True)
        self.assertIsNotNone(current_score(self.store))
        self.assertNotIn('advisory_review', self.backend.calls[-1].prompt)
        self.assertEqual(sum(t.stage.startswith('review_') for t in self.backend.calls), 4)

    def test_disabling_review_does_not_reuse_advice_or_erase_the_direction(self):
        self.controller(multi_agent=True).discover_problems(pool=self.pool)
        self.assertTrue(self.store.get('problem_reviews'))
        self.controller(multi_agent=False).discover_problems(pool=self.pool)
        self.assertFalse(self.store.get('problem_reviews'))
        self.assertNotIn('independent_reviews', data(self.backend.calls[-1]))
        self.assertEqual([t.stage for t in self.backend.calls].count('deepen_problem'), len(self.ids))

    def test_review_checks_sources_and_relabels_title_only_matches(self):
        from research_idea.problem_reviews import review_pool
        controller = self.controller()
        controller.discover_problems(pool=self.pool)
        context = {'papers': [{'id': 'same-title'}, {'id': 'actual-source'}],
                   'evidence': [{'id': 'ev_real', 'paper_id': 'actual-source', 'source_kind': 'full_text'}]}
        analyses = list(self.store.get('problem_development')['initial'].values())
        invalid = []
        def annotate(task, result):
            if task.stage != 'review_prior_work':
                return
            invalid.append(task)
            item = result['findings'][0]
            item['sources'] = [
                dict(paper_id='same-title', relation='same_problem',
                     evidence_ids=['ev_real'] if len(invalid) == 1 else []),
                dict(paper_id='actual-source', relation='shared_obstacle', evidence_ids=['ev_real'])]
        self.backend.hook = annotate
        reviews = review_pool(controller, self.pool, context, analyses)
        self.assertEqual(len(invalid), 2)
        sources = reviews['review_prior_work']['findings'][0]['sources']
        self.assertEqual([s['basis'] for s in sources], ['lead', 'full_text'])
        self.assertEqual([s['relation'] for s in sources], ['lead', 'shared_obstacle'])

    def test_changed_model_invalidates_saved_analysis(self):
        with patch('research_idea.discussion_sources.investigate_problem', return_value=None):
            self.controller().discover_problems(pool=self.pool)
            self.controller(model='different-model').discover_problems(pool=self.pool)
        self.assertEqual([t.stage for t in self.backend.calls].count('deepen_problem'), 2 * len(self.ids))

    def test_replaced_direction_cannot_inherit_an_unrelated_old_analysis(self):
        controller = self.controller()
        with patch('research_idea.discussion_sources.investigate_problem', return_value=None):
            controller.discover_problems(pool=self.pool)
        analyses = list(self.store.get('problem_development')['initial'].values())
        attempts = []
        def replace(task, output):
            if task.stage != 'reconsider_problems':
                return
            attempts.append(task)
            output['pool']['problem_seeds'][0]['id'] = 'replacement'
            output['changes'] = [{'previous_ids': [self.ids[0]], 'current_ids': ['replacement'],
                                  'reason': 'The old premise is resolved.', 'evidence_ids': []}]
            if len(attempts) > 1:
                update = deepcopy(analyses[0])
                update['opportunity']['id'] = 'replacement'
                update['opportunity']['bottleneck_hypothesis'] = 'A different causal explanation.'
                output['case_updates'] = [update]
        self.backend.hook = replace
        pool, revised = reconsider_after_reading(controller, self.pool, controller.ideation_context(),
            [{'readings': [{'paper_id': 'synthetic', 'evidence_ids': []}]}], analyses)
        self.assertEqual(len(attempts), 2)
        self.assertIn('complete updated analyses', attempts[1].prompt)
        self.assertEqual(revised[0]['opportunity']['id'], pool['problem_seeds'][0]['id'])
        self.assertEqual(revised[1], analyses[1])


if __name__ == '__main__':
    unittest.main()
