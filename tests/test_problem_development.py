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
        self.config = dict(DEFAULTS, backend='demo', auto_search=False, builtin_skills=False,
                           max_calls=80, max_seconds=60)
        self.backend = Backend()
        self.controller().run_questions(interactive=True)
        self.pool = deepcopy(self.store.get('problem_checkpoint')['current'])
        self.ids = [s['id'] for s in self.pool['problem_seeds']]
        self.read_calls = []

    def controller(self, **config):
        return Controller(self.store, self.backend, dict(self.config, **config))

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
        roles = ['review_prior_work', 'review_tractability']
        reviews = [t for t in self.backend.calls if t.stage in roles]
        self.assertEqual([t.stage for t in reviews], roles)
        self.assertEqual(data(reviews[0]), data(reviews[1]))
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
            self.assertEqual(received['independent_reviews'], self.store.get('problem_reviews'))
        self.assertEqual(received['reading_changes'][0]['current_ids'], [self.ids[1]])
        self.assertNotIn('independent_reviews', self.store.get('problem_model'))
        self.controller(**enabled).run_questions(interactive=True, continue_problem=True)
        self.assertEqual(self.store.get('status'), 'completed')
        self.assertEqual(self.backend.calls[-1].stage, 'frame_question')
        self.assertNotIn('HANDOFF-', self.backend.calls[-1].prompt)
        md, js = export_report(self.store, self.store.project)
        self.assertEqual(json.loads(js.read_text(encoding='utf-8'))['problem_reviews'], self.store.get('problem_reviews'))
        report = md.read_text(encoding='utf-8')
        self.assertIn('从哪里入手，为什么有希望', report)
        self.assertIn('选题复核记录', report)
        self.assertIn('HANDOFF-review_tractability', report)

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
            if task.stage in {'review_prior_work', 'review_tractability'}:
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
        self.assertEqual(self.store.get('calls_used'), cap + 2)
        self.assertEqual(len(data(self.backend.calls[-1])['independent_reviews']), 2)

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
