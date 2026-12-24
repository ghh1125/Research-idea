"""Method-only retrieval, date precision, body selection and discussion reuse."""
from __future__ import annotations

from datetime import date
import json
import tempfile
import unittest
from unittest.mock import patch

from research_idea.config import DEFAULTS
from research_idea.controller import Controller
from research_idea.literature import normalize_paper
from research_idea.method_reading import method_excerpt
from research_idea.method_sources import eligible, publication_window, _crossref
from research_idea.method_workflow import _check
from research_idea.store import Store


class TechnicalReadingTests(unittest.TestCase):
    def setUp(self):
        self.window = publication_window(date(2026, 12, 24))

    def test_strict_six_calendar_months_include_both_boundaries(self):
        self.assertEqual(self.window['since'], '2026-06-24')
        self.assertEqual(publication_window(date(2024, 8, 31))['since'], '2024-02-29')
        base = dict(source='official_proceedings', venue='ACL')
        for day in ('2026-06-24', '2026-12-24'):
            self.assertTrue(eligible(dict(base, publication_date=day), self.window))
        for day in ('2026-06-23', '2026-12-25', '2026', '2026-06', 'invalid'):
            self.assertFalse(eligible(dict(base, publication_period=day), self.window))
        self.assertTrue(eligible(dict(base, publication_period='2026-07'), self.window))
        for label in ('ACL Workshop', 'ACL Findings', 'EMNLP short papers', 'Unknown'):
            self.assertFalse(eligible(dict(base, venue_name=label, publication_period='2026-10'), self.window))
        self.assertFalse(eligible(dict(source='arxiv', venue='ICML', venue_evidence='journal_ref',
                                       publication_date='2026-09-01'), self.window))

    @staticmethod
    def journal():
        return {'title': ['Predictive graph compression'], 'type': 'journal-article',
                'container-title': ['IEEE Transactions on Knowledge and Data Engineering'],
                'published-online': {'date-parts': [[2026, 7, 24]]}, 'DOI': '10.1234/journal'}

    def test_early_publication_precedes_print_and_metadata_lookup(self):
        paper = self.journal()
        self.assertTrue(eligible(_crossref(paper), self.window))
        paper['published'] = {'date-parts': [[2026, 11, 2]]}
        paper['published-online'] = {'date-parts': [[2026, 4, 15]]}
        self.assertFalse(eligible(_crossref(paper), self.window))
        paper['container-title'] = ['A different journal']
        self.assertIsNone(_crossref(paper))

    def test_search_recognizes_the_publishing_series_without_assigning_a_conference(self):
        for code, name in [('PACMMOD', 'Management of Data'), ('PACMSE', 'Software Engineering'),
                           ('PACMPL', 'Programming Languages'),
                           ('POMACS', 'Measurement and Analysis of Computing Systems')]:
            with self.subTest(series=code):
                item = self.journal()
                item['container-title'] = ['Proceedings of the ACM on ' + name]
                paper = _crossref(item)
                self.assertEqual(paper['venue'], code)
                self.assertTrue(eligible(paper, self.window))
                item['container-title'][0] += ' Companion'
                self.assertIsNone(_crossref(item))

    def test_combine_technical_sources_and_cache_without_altering_initial_scope(self):
        journal = self.journal()
        response = json.dumps({'message': {'items': [journal, {'title': []}]}}).encode()
        paper = normalize_paper({'id': 'tech', 'title': 'Predictive compression on graphs', 'venue': 'ICML',
                                 'source': 'official_proceedings', 'publication_date': '2026-09-10'})
        config = {**DEFAULTS, 'backend': 'codex', 'auto_search': True,
                  'search_source': 'arxiv', 'conference_policy': 'latest', 'strategy_months': 12}
        with tempfile.TemporaryDirectory() as tmp, patch('research_idea.method_sources._request_bytes',
                 return_value=response) as crossref, patch('research_idea.method_sources._json_results',
                 return_value=([], {})), patch('research_idea.proceedings.discover_proceedings',
                 return_value=[paper, dict(paper, publication_date='2025-09-10', id='too-old')]):
            from pathlib import Path
            db = Store(Path(tmp))
            try:
                controller = Controller(db, object(), config)
                def fetch():
                    return controller.search_once('predictive compression', 'select technology',
                        purpose='method', candidate={'design_search_plan': {'window': self.window}}, max_new=0)
                key = fetch()
                entry = db.get('search_ledger')[key]
                self.assertEqual(entry['status'], 'completed')
                self.assertEqual(entry['filters']['conference_policy'], 'window')
                self.assertEqual({p['venue'] for p in entry['metadata']}, {'ICML', 'TKDE'})
                self.assertEqual(len(entry['metadata']), 2)
                self.assertEqual(fetch(), key)
                crossref.assert_called_once()
                self.assertEqual(controller.config['search_source'], 'arxiv')
                self.assertEqual(controller.config['strategy_months'], 12)
            finally:
                db.close()

    def test_technique_requires_eligible_full_text_even_when_paper_is_relevant(self):
        inputs = dict(paper_index=[{'id': 'a'}], transfer_paper_ids=[],
                      evidence=[dict(id='ev_a', paper_id='a', source_kind='full_text')])
        result = dict(transfers=[{'paper_id':'a', 'evidence_ids':['ev_a']}])
        with self.assertRaises(ValueError):
            _check('method_transfer', inputs, result)
        _check('method_transfer', dict(inputs, transfer_paper_ids=['a']), result)

    def test_algorithm_and_constraints_survive_long_generic_background(self):
        body = ('1 Introduction\n' + ('prediction overview ' * 1200) +
                '\n2 Method\nOperation unknown to introduction. ' + 'solver ' * 1300 +
                '\n3 Limitations\nBoundary is offline. ' + 'outcomes ' * 800)
        selection = method_excerpt({'id':'x', 'text':body}, 6000, ['prediction'], 'select operation')
        self.assertIn('Operation unknown', selection['excerpt'])
        self.assertIn('Boundary is offline', selection['excerpt'])
        self.assertLessEqual(len(selection['excerpt']), 6000)
        for span in selection['spans']:
            self.assertIn(body[span['start']:span['end']], selection['excerpt'])
