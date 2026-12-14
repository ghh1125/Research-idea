"""Real persistence around question-directed search and targeted source reading."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research_idea.backend_types import BackendResult
from research_idea.config import DEFAULTS
from research_idea.controller import Controller
from research_idea.discussion_sources import investigate_problem, research_requests, validate_requests
from research_idea.literature import normalize_paper
from research_idea.store import Store


class SourceController:
    """Match actual controller return contracts, including selection's bool."""
    def __init__(self, store, *, auto_search=True, backend='codex'):
        self.store = store
        self.config = dict(auto_search=auto_search, backend=backend, search_source='hybrid',
                           search_venues=['ACL', 'ICLR'])
        self.guidance_keys = {'inspect_source': 'v1'}
        self.phase = 'ideation'
        self.calls = []
        self.events = []
        self.fail_reading = False
        self.fail_download = False
        self.available = ['new1', 'new2']
        self.search_fail = False

    def context(self):
        return {'search_windows': {'novelty': {'since': '2026-04-25', 'until': '2026-10-25'}}}

    def progress(self, text):
        self.events.append(text)

    def search_once(self, query, reason, max_new=None, purpose='strategy', candidate=None):
        self.calls.append(('search', query, reason, purpose, max_new))
        key = 'search:' + query
        ledger = self.store.get('search_ledger', {})
        ledger[key] = {'status': 'failed' if self.search_fail else 'completed',
                       'metadata': [] if self.search_fail else [{'id': pid} for pid in self.available]}
        self.store.set('search_ledger', ledger)
        return key

    def ideation_context(self, focus=''):
        return {'papers': self.store.rows('papers')}

    def task(self, stage, payload, checker, *, publish=True):
        self.calls.append(('task', stage, deepcopy(payload)))
        result = {'requests': [{'question': '已有方法在状态变化后仍能共享哪些信息？',
                                'query': 'agent shared state', 'paper_ids': []}]}
        checker(result)
        return result

    def select_search_results(self, keys, limit, candidate=None, *, checkpoint_design=False, selection_phase=None):
        self.calls.append(('select', keys, limit, selection_phase))
        self.selection_context = deepcopy(candidate)
        selected = self.available[:limit]
        for paper_id in selected:
            self.store.put('papers', {'id': paper_id, 'title': paper_id,
                'text': 'Original source passage.', 'content_kind': 'full_text'})
        candidate['retrieved_work_ids'] = selected
        return bool(selected)

    def retrieve_full_texts(self, selected):
        self.calls.append(('retrieve', list(selected)))
        if self.fail_download:
            raise RuntimeError('download interrupted')

    def focus_sources(self, candidate, selected_ids=None, reading_question='', acquisition_requests=None):
        self.calls.append(('read', list(selected_ids), reading_question, deepcopy(acquisition_requests), self.phase))
        if self.fail_reading:
            raise RuntimeError('model failed after source selection')
        readings = []
        for paper_id in selected_ids:
            evidence_id = 'ev_' + paper_id
            self.store.replace_evidence(paper_id, [{'id': evidence_id, 'paper_id': paper_id,
                'quote': 'Original source passage.', 'statement': 'A grounded source detail.'}])
            readings.append({'paper_id': paper_id, 'evidence_ids': [evidence_id],
                             'reading_question': reading_question})
        return readings


class DiscussionSourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name))
        self.controller = SourceController(self.store)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def request(self, *, query='agent shared state', paper_ids=None):
        return [{'question': '已有方法在状态变化后仍能共享哪些信息？',
                 'query': query, 'paper_ids': paper_ids or []}]

    def test_search_selects_two_and_passes_question_into_actual_reading(self):
        requests = self.request()
        result = research_requests(self.controller, requests, key='turn-1')
        self.assertEqual(result['selected_ids'], ['new1', 'new2'])
        self.assertEqual(self.controller.calls[0], ('search', 'agent shared state',
            requests[0]['question'], 'novelty', 0))
        reading = next(call for call in self.controller.calls if call[0] == 'read')
        self.assertEqual(reading[1], ['new1', 'new2'])
        self.assertEqual(reading[2], requests[0]['question'])
        self.assertEqual(reading[-1], 'problem')
        self.assertEqual(self.store.get('question_source_evidence'), ['ev_new1', 'ev_new2'])
        self.assertEqual(self.controller.phase, 'ideation')
        self.assertTrue(result['completed'])
        self.assertTrue(result['performed'])
        self.assertEqual(result['search_status'], 'completed')
        self.assertEqual(result['reading_status'], 'completed')

    def test_completed_request_reuses_sources_without_new_calls(self):
        first = research_requests(self.controller, self.request(), key='turn-1')
        calls = deepcopy(self.controller.calls)
        again = research_requests(self.controller, self.request(), key='turn-1')
        self.assertEqual(first, again)
        self.assertEqual(self.controller.calls, calls)

    def test_selection_receives_the_problem_argument_not_only_topic_words(self):
        from research_idea.discussion_sources import comparison_arguments
        problem = {'opportunities': [{'id': 'p1', 'question': 'What remains after useful feedback?',
            'prior_art_delta': 'Existing active elicitation already obtains new information.',
            'research_need': 'Understand which observation conditions still matter.'}]}
        arguments = comparison_arguments(problem)
        research_requests(self.controller, self.request(), key='comparison',
                          reading_context={'problem_arguments': arguments})
        search = self.controller.selection_context['proposal']['comparison_search']
        self.assertEqual(search['problem_arguments'], arguments)
        self.assertEqual(search['questions'][0]['question'], self.request()[0]['question'])

    def test_failed_reading_reuses_persisted_selection_and_restores_phase(self):
        self.controller.fail_reading = True
        with self.assertRaisesRegex(RuntimeError, 'model failed'):
            research_requests(self.controller, self.request(), key='turn-1')
        self.assertEqual(self.controller.phase, 'ideation')
        entry = next(iter(self.store.get('problem_research_ledger').values()))
        self.assertFalse(entry['completed'])
        self.assertEqual(entry['selected_ids'], ['new1', 'new2'])
        self.controller.fail_reading = False
        self.controller.available = ['different']
        result = research_requests(self.controller, self.request(), key='turn-1')
        self.assertEqual(result['selected_ids'], ['new1', 'new2'])
        self.assertEqual(len([call for call in self.controller.calls if call[0] == 'search']), 1)
        self.assertEqual(len([call for call in self.controller.calls if call[0] == 'select']), 1)

    def test_source_revision_invalidates_completed_reading(self):
        research_requests(self.controller, self.request(), key='turn-1')
        self.store.set('source_revision', 1)
        research_requests(self.controller, self.request(), key='turn-1')
        self.assertEqual(len([call for call in self.controller.calls if call[0] == 'read']), 2)

    def test_download_interruption_keeps_same_selection(self):
        self.controller.fail_download = True
        with self.assertRaisesRegex(RuntimeError, 'download interrupted'):
            research_requests(self.controller, self.request(), key='download-turn')
        saved = next(iter(self.store.get('problem_research_ledger').values()))
        self.assertEqual(saved['selected_ids'], ['new1', 'new2'])
        self.controller.fail_download = False
        self.controller.available = ['different']
        result = research_requests(self.controller, self.request(), key='download-turn')
        self.assertEqual(result['selected_ids'], ['new1', 'new2'])
        self.assertEqual(len([call for call in self.controller.calls if call[0] == 'select']), 1)

    def test_disabled_search_reports_no_search_but_can_read_existing_sources(self):
        self.controller.config['auto_search'] = False
        self.store.put('papers', {'id': 'local', 'title': 'Local supplied source',
                                 'content_kind': 'full_text', 'text': 'Original source passage.'})
        result = research_requests(self.controller, self.request(paper_ids=['local']), key='local-turn')
        self.assertFalse(result['search_enabled'])
        self.assertEqual(result['search_status'], 'disabled')
        self.assertTrue(result['reading_performed'])
        self.assertEqual(result['search_keys'], [])
        self.assertEqual(result['selected_ids'], ['local'])
        self.assertEqual(self.store.get('question_source_evidence'), ['ev_local'])
        self.assertNotIn('search', [call[0] for call in self.controller.calls])

    def test_disabled_search_with_query_does_not_invent_results(self):
        self.controller.config['auto_search'] = False
        result = research_requests(self.controller, self.request(), key='off-turn')
        self.assertFalse(result['search_enabled'])
        self.assertFalse(result['performed'])
        self.assertEqual(result['search_status'], 'disabled')
        self.assertEqual(result['search_keys'], [])
        self.assertEqual(result['selected_ids'], [])
        self.assertEqual(result['readings'], [])
        self.assertNotIn('search', [call[0] for call in self.controller.calls])
        self.assertNotIn('read', [call[0] for call in self.controller.calls])

    def test_query_only_no_results_produces_no_evidence(self):
        self.controller.available = []
        result = research_requests(self.controller, self.request(), key='nothing-found')
        self.assertEqual(result['selected_ids'], [])
        self.assertEqual(result['readings'], [])
        self.assertEqual(self.store.get('question_source_evidence'), [])
        self.assertEqual(result['search_status'], 'no_results')

    def test_failed_search_is_distinct_from_success_with_no_hits(self):
        self.controller.available = []
        self.controller.search_fail = True
        result = research_requests(self.controller, self.request(), key='search-failed')
        self.assertTrue(result['search_performed'])
        self.assertEqual(result['search_status'], 'failed')
        self.assertEqual(result['readings'], [])

    def test_enabling_search_invalidates_disabled_run(self):
        self.controller.config['auto_search'] = False
        disabled = research_requests(self.controller, self.request(), key='same-turn')
        self.assertFalse(disabled['performed'])
        self.controller.config['auto_search'] = True
        enabled = research_requests(self.controller, self.request(), key='same-turn')
        self.assertTrue(enabled['search_performed'])
        self.assertEqual(enabled['selected_ids'], ['new1', 'new2'])

    def test_problem_reading_plan_is_reused_after_new_sources_and_restart(self):
        seed = {'id': 'p1', 'question': '信息在变化时哪些已有关系仍成立？'}
        first = investigate_problem(self.controller, seed)
        self.assertEqual(len([call for call in self.controller.calls if call[0] == 'task']), 1)
        self.assertEqual(len(self.store.rows('papers')), 2)
        # A fresh controller has no in-memory task cache. Persisted planning is enough.
        restarted = SourceController(self.store)
        result = investigate_problem(restarted, seed)
        self.assertEqual(result, first)
        self.assertEqual(restarted.calls, [])

    def test_analysis_guides_planning_selection_and_invalidates_changed_argument(self):
        seed = {'id': 'p1', 'question': 'Why does useful feedback arrive too late?'}
        analysis = {'opportunity': dict(seed, prior_art_delta='Feedback already identifies errors.',
            bottleneck_hypothesis='Actions become irreversible before feedback arrives.',
            derivation='Accurate retrospective feedback cannot change the prior action.',
            why_it_matters='Errors affect ongoing decisions.', research_need='Understand timing.'),
            'response_analysis': [{'effective_response': 'Existing correction changes future actions.'}],
            'independent_reviews': {'review_tractability': {'reading_question': 'When was the action observed?'}}}
        investigate_problem(self.controller, seed, analysis=analysis)
        plan = next(c[2] for c in self.controller.calls if c[:2] == ('task', 'plan_problem_reading'))
        self.assertEqual(plan['problem_analysis'], analysis)
        compared = self.controller.selection_context['reading_context']['problem_arguments'][0]
        self.assertEqual(compared['bottleneck_hypothesis'], analysis['opportunity']['bottleneck_hypothesis'])
        self.assertEqual(compared['derivation'], analysis['opportunity']['derivation'])
        self.assertEqual(compared['independent_reviews'], analysis['independent_reviews'])
        changed = deepcopy(analysis)
        changed['opportunity']['bottleneck_hypothesis'] = 'Delayed feedback is attributed to the wrong action.'
        investigate_problem(self.controller, seed, analysis=changed)
        plans = [c for c in self.controller.calls if c[:2] == ('task', 'plan_problem_reading')]
        self.assertEqual(len(plans), 2)
        self.assertEqual(plans[-1][2]['problem_analysis'], changed)

    def test_direct_response_and_other_domains_keep_their_purposes_and_windows(self):
        for relation in ['shared_obstacle', 'information_access']:
            self.controller.calls.clear()
            reqs = [dict(question='What has already been answered?', query='feedback timing',
                         relation='same_problem', paper_ids=[]),
                    dict(question='What else reveals this obstacle?', query='delayed signals',
                         relation=relation, paper_ids=[])]
            result = research_requests(self.controller, reqs, key=relation)
            searches = [item for item in self.controller.calls if item[0] == 'search']
            self.assertEqual([item[3] for item in searches], ['novelty', 'strategy'])
            self.assertEqual([r['relation'] for r in result['question_coverage']], ['same_problem', relation])
            self.assertEqual(self.controller.selection_context['proposal']['comparison_search']['questions'], reqs)
            self.assertEqual(len(result['selected_ids']), 2)

    def test_problem_plan_survives_failure_after_selecting_sources(self):
        seed = {'id': 'p1', 'question': '信息变化后已有关系还成立吗？'}
        self.controller.fail_reading = True
        with self.assertRaises(RuntimeError):
            investigate_problem(self.controller, seed)
        restarted = SourceController(self.store)
        result = investigate_problem(restarted, seed)
        self.assertEqual(result['selected_ids'], ['new1', 'new2'])
        self.assertNotIn('task', [call[0] for call in restarted.calls])
        self.assertNotIn('search', [call[0] for call in restarted.calls])
        self.assertNotIn('select', [call[0] for call in restarted.calls])

    def test_supplied_papers_use_remaining_total_reading_allowance(self):
        self.store.put('papers', {'id': 'known', 'title': 'Known', 'content_kind': 'full_text'})
        result = research_requests(self.controller, self.request(paper_ids=['known']), key='mixed')
        self.assertEqual(result['selected_ids'], ['known', 'new1'])
        self.assertEqual(next(call for call in self.controller.calls if call[0] == 'select')[2], 1)

    def add_known(self, *ids):
        for pid in ids:
            self.store.put('papers', normalize_paper(dict(id=pid, title='Supplied ' + pid,
                abstract='A study of agents.', content_kind='full_text', text='Original source passage.')))

    def test_two_named_papers_do_not_preempt_a_relevant_new_hit_on_resume(self):
        self.add_known('first', 'second')
        req = self.request(paper_ids=['first', 'second'])
        self.controller.fail_reading = True
        with self.assertRaisesRegex(RuntimeError, 'model failed'):
            research_requests(self.controller, req, key='mixed-recovery')
        self.assertEqual([call[0] for call in self.controller.calls].count('select'), 1)
        restarted = SourceController(self.store)
        result = research_requests(restarted, req, key='mixed-recovery')
        self.assertEqual([call[0] for call in restarted.calls], ['retrieve', 'read'])
        self.assertEqual(result['selected_ids'], ['first', 'new1'])
        self.assertEqual(result['deferred_paper_ids'], ['second'])
        coverage = result['question_coverage'][0]
        self.assertEqual(coverage['search_hit_ids'], ['new1'])
        self.assertEqual(coverage['read_ids'], ['first', 'new1'])
        self.assertEqual(restarted.calls[-1][3][0]['paper_ids'], ['first', 'new1'])

    def test_failed_and_empty_queries_fall_back_to_named_readings(self):
        self.add_known('first', 'second')
        self.controller.available = []
        for failed in (False, True):
            self.controller.search_fail = failed
            result = research_requests(self.controller, self.request(paper_ids=['first', 'second']),
                                       key=['no_new', failed])
            self.assertEqual(result['selected_ids'], ['first', 'second'])
            self.assertEqual(result['search_status'], 'failed' if failed else 'no_results')
            self.assertEqual(result['question_coverage'][0]['search_hit_ids'], [])

    def test_no_second_read_after_explicit_screening_decision(self):
        self.add_known('first', 'second')
        def decline(keys, limit, candidate=None, **kwargs):
            candidate['selection_summary'] = 'The first paper already answers this question.'
        with patch.object(self.controller, 'select_search_results', side_effect=decline):
            result = research_requests(self.controller, self.request(paper_ids=['first', 'second']),
                                       key='decline')
        self.assertEqual(result['selected_ids'], ['first'])
        self.assertEqual(result['deferred_paper_ids'], ['second'])
        self.assertEqual(result['question_coverage'][0]['read_ids'], ['first'])

    def test_missing_body_uses_already_available_original_once(self):
        self.add_known('first', 'second')
        def download(ids):
            self.assertEqual(ids, ['first', 'new1'])
            self.store.put('papers', dict(id='new1', title='New', content_kind='abstract',
                                          abstract='Only a search hit.'))
        req = self.request(paper_ids=['first', 'second'])
        self.controller.fail_reading = True
        with patch.object(self.controller, 'retrieve_full_texts', side_effect=download), \
                self.assertRaisesRegex(RuntimeError, 'model failed'):
            research_requests(self.controller, req, key='missing-body')
        restarted = SourceController(self.store)
        result = research_requests(restarted, req, key='missing-body')
        self.assertEqual(result['selected_ids'], ['first', 'second'])
        self.assertEqual(result['unavailable_ids'], ['new1'])
        self.assertEqual(result['question_coverage'][0]['read_ids'], ['first', 'second'])
        self.assertEqual([c[0] for c in restarted.calls], ['retrieve', 'read'])

    def test_local_only_allocates_across_questions_and_marks_deferred_papers(self):
        self.add_known('first', 'second', 'third')
        req = self.request(query='', paper_ids=['first', 'second']) + [
            dict(question='Which actions used the old state?', query='', paper_ids=['third'])]
        result = research_requests(self.controller, req, key='local')
        self.assertEqual(result['selected_ids'], ['first', 'third'])
        self.assertEqual(result['deferred_paper_ids'], ['second'])
        self.assertEqual([q['read_ids'] for q in result['question_coverage']], [['first'], ['third']])
        self.assertFalse(any(call[0] in {'search', 'select'} for call in self.controller.calls))

    def test_real_screen_can_choose_the_other_original_or_a_fresh_response(self):
        self.add_known('first', 'second')
        fresh = normalize_paper(dict(id='fresh', title='Strongest current response',
                                     abstract='Directly studies shared state updates.',
                                     text='Source on timing.', content_kind='full_text'))
        self.store.set('search_ledger', {'s': {'query': 'shared state', 'status': 'completed',
                                               'metadata': [fresh]}})
        class Backend:
            name = 'selection-test'
            def generate(inner, task):
                import json
                self.assertEqual(task.stage, 'screen_papers')
                data = json.loads(task.prompt.split('BEGIN_RESEARCH_DATA\n')[1].split('\nEND_RESEARCH_DATA')[0])
                self.assertEqual(data['max_papers'], 1)
                self.assertEqual(data['already_selected']['id'], 'first')
                self.assertEqual(data['other_requested_ids'], ['second'])
                self.assertEqual({p['id'] for p in data['papers']}, {'second', 'fresh'})
                self.assertEqual(data['research_intent']['goal'], 'Timing of updates')
                self.assertEqual(data['constraints'], 'Only the public API is available.')
                self.assertIn('signal', data['comparison_search']['problem_arguments'][0]['contrast']['entry'])
                return BackendResult(dict(selection_summary='This response changes the timing argument.',
                    selected=[dict(paper_id=inner.choice, reason='It obtains updates before action.',
                        reading_question='When does feedback arrive?', reading_role='method', route_ids=[])]))
        backend = Backend()
        controller = Controller(self.store, backend, dict(DEFAULTS, max_papers=1,
            auto_search=True, builtin_skills=False, fetch_full_text=False,
            constraints='Only the public API is available.'))
        request = self.request(paper_ids=['first', 'second'])
        with patch.object(controller, 'search_once', return_value='s'), \
             patch.object(controller, 'retrieve_full_texts'), \
             patch.object(controller, 'focus_sources', return_value=[]), \
             patch('research_idea.controller.enrich_screening_pool',
                   side_effect=lambda pool, **kw: (pool, {'attempted': 0, 'enriched': 0, 'pages': []})):
            for choice in ('second', 'fresh'):
                backend.choice = choice
                signal = 'Feedback time' if choice == 'second' else 'Action time'
                context = {'research_intent': {'goal': 'Timing of updates'},
                           'problem_arguments': [{'question': 'What changed?',
                                                  'contrast': {'entry': {'signal': signal}}}]}
                result = research_requests(controller, request, key=choice, reading_context=context)
                self.assertEqual(result['selected_ids'], ['first', choice])
                self.assertIn('timing', result['selection_summary'])
                self.assertFalse(result['reading_performed'])
                self.assertEqual(result['question_coverage'][0]['read_ids'], [])
                self.assertEqual(result['reading_status'], 'unavailable')
        self.assertEqual(self.store.rows('candidates'), [])

    def test_invalid_paper_reference_is_rejected_before_any_source_calls(self):
        with self.assertRaisesRegex(ValueError, 'supplied paper'):
            research_requests(self.controller, self.request(query='', paper_ids=['invented']), key='invalid')
        self.assertEqual(self.controller.calls, [])
        self.assertEqual(self.controller.phase, 'ideation')

    def test_at_most_two_focused_requests(self):
        with self.assertRaisesRegex(ValueError, 'At most two'):
            validate_requests(self.request() * 3, set())
        with self.assertRaisesRegex(ValueError, 'question'):
            validate_requests([{'question': 'why?', 'query': '', 'paper_ids': []}], set())

    def test_investigate_skips_backend_demo_or_disabled_auto_search(self):
        for controller in (SourceController(self.store, auto_search=False),
                           SourceController(self.store, backend='demo')):
            self.assertIsNone(investigate_problem(controller, {'question': '问题'}))
            self.assertEqual(controller.calls, [])

    def test_real_selection_can_add_two_after_initial_cap_without_fake_candidate(self):
        records = [normalize_paper({'id': name, 'title': 'Shared state ' + name,
                   'abstract': 'Source on changing shared state.', 'publication_date': '2026-10-01'})
                   for name in ('existing', 'new1', 'new2')]
        self.store.put('papers', records[0])
        self.store.set('search_ledger', {'s': {'query': 'shared state', 'status': 'completed', 'metadata': records}})
        class Backend:
            name = 'selection-test'
            def generate(self, task):
                import json
                self.payload = json.loads(task.prompt.split('BEGIN_RESEARCH_DATA\n')[1].split('\nEND_RESEARCH_DATA')[0])
                return BackendResult({'selection_summary': 'Read two sources relevant to the question.',
                    'selected': [{'paper_id': pid, 'reason': 'Directly addresses the question.',
                        'reading_question': 'What remains after the method works?',
                        'reading_role': 'method', 'route_ids': []} for pid in ('new1', 'new2')]})
        controller = Controller(self.store, Backend(), dict(DEFAULTS, max_papers=1,
            builtin_skills=False, fetch_full_text=False))
        comparison = {'comparison_need': 'Could an existing acquisition method already solve this?',
                      'questions': [{'question': 'What signal does it observe?', 'query': 'feedback acquisition'}]}
        candidate = {'id': 'question_test', 'proposal': {'problem': 'What remains?',
                     'comparison_search': comparison}, 'retrieved_work_ids': []}
        with patch('research_idea.controller.enrich_screening_pool',
                   side_effect=lambda pool, **kw: (pool, {'attempted': 0, 'enriched': 0, 'pages': []})), \
             patch.object(controller, 'retrieve_full_texts', return_value=False) as retrieve:
            self.assertTrue(controller.select_search_results(['s'], 2, candidate, selection_phase='problem'))
        self.assertEqual({p['id'] for p in self.store.rows('papers')}, {'existing', 'new1', 'new2'})
        self.assertEqual(candidate['retrieved_work_ids'], ['new1', 'new2'])
        retrieve.assert_not_called()  # The caller saves selected IDs before downloading.
        self.assertEqual(self.store.rows('candidates'), [])
        self.assertIn('new1', controller.initial_paper_ids())
        self.assertEqual(controller.backend.payload['comparison_search'], comparison)


if __name__ == '__main__':
    unittest.main()
