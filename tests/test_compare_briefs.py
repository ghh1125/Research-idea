import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.compare_briefs import COMMON, compare


class CompareBriefsTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / 'blind'

    def report(self, name, *, topic='Topic', quote='original', new=False):
        project = self.root / ('private-' + name)
        project.mkdir()
        brief = {field: name for field, _ in COMMON}
        brief.update(closest_work_ids=[name], evidence_ids=['ev_' + name] if new else [],
                     existing_methods=f'Result [ev_{name}]')
        if new:
            brief['why_tractable'] = 'Second pass only'
        data = dict(topic=topic, research_brief=brief, chat_messages=['private message'],
                    papers=[dict(id=name, title='Closest paper', url='https://example.org/paper')],
                    evidence=[dict(id='ev_' + name, paper_id=name, quote=quote, page=3, line=42)])
        (project / 'report.json').write_text(json.dumps(data), encoding='utf-8')
        return project

    def test_common_fields_first_and_references_separate_with_consistent_key(self):
        compare([self.report('Alpha'), self.report('Beta', new=True) / 'report.json'], self.out)
        read = lambda filename: (self.out / filename).read_text(encoding='utf-8')
        questions, checks, key = read('questions.txt'), read('checks.txt'), read('key.json')
        self.assertEqual(set(json.loads(key).values()), {1, 2})
        for label, index in json.loads(key).items():
            segment = questions.split(f'===== {label} =====')[1].split('=====')[0]
            self.assertIn(('Alpha', 'Beta')[index - 1], segment)
            self.assertIn('Result [R1]', segment)
            segment = checks.split(f'===== {label} =====')[1].split('=====')[0]
            self.assertEqual('Second pass only' in segment, index == 2)
            self.assertIn('R1 · Closest paper · https://example.org/paper · page 3, line 42', segment)
        self.assertNotIn('Second pass only', questions)
        self.assertNotIn('Different paper', checks)
        for text in ('private', 'ev_', 'original'):
            self.assertNotIn(text, questions + checks + key)

    def test_material_difference_is_visible_and_existing_output_is_preserved(self):
        paths = [self.report('a'), self.report('b', quote='different')]
        compare(paths, self.out)
        self.assertIn('Different paper', (self.out / 'checks.txt').read_text(encoding='utf-8'))
        with self.assertRaises(FileExistsError):
            compare(paths, self.out)

    def test_mismatched_or_unfinished_briefs_do_not_produce_a_key(self):
        paths = [self.report('a'), self.report('b', topic='another topic')]
        with self.assertRaisesRegex(ValueError, 'same topic'):
            compare(paths, self.out)
        (paths[1] / 'report.json').write_text('{"topic":"Topic","research_brief":null}')
        with self.assertRaisesRegex(ValueError, 'finished research brief'):
            compare(paths, self.out)
        self.assertFalse(self.out.exists())
