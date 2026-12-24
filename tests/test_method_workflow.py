"""Exercise real controller, cache, literature, handoffs and exports without a provider."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research_idea.backend_types import BackendResult
from research_idea.citations import Citations
from research_idea.config import DEFAULTS, write_config
from research_idea.controller import BudgetExhausted, Controller
from research_idea.idea_archive import confirm_idea, confirmed_idea
from research_idea.literature import normalize_paper
from research_idea.method_trace import flow_issues, reading_plan
from research_idea.method_view import method_view, method_markdown
from research_idea.method_workflow import (
    _check, current_method, develop_method, pending_method, prepare_input,
)
from research_idea.report import export_report
from research_idea.store import Store


CLAIM = '在设备离线时预测维修需求，同时报告哪些结果无法分辨。'
QUOTE = 'The index stores a distribution of previously observed outcomes.'


def challenge(position=1):
    return dict(premise=CLAIM[:7], difficulty=f'困难 {position}', cause='缺少未来观测',
                required_change='表达可辨认范围', distinguishing_case='同一输入存在不同结果',
                general_problem='部分观测下的预测', adjacent_field='排队论',
                search_query=f'queue conditional prediction {position}')


def part(cid, action='根据历史样本计算条件频率', leak=False):
    return dict(challenge_id=cid, input='历史和当前可见数据', operation=action, output='概率分布',
                learning='按工况分桶，记录频率', effect='相同描述下保留多种后果', evidence_ids=[],
                signals=[dict(name='标签', origin='过去记录', access='training_only'),
                         dict(name='工况', origin='当前读数', access='observed')],
                steps=[dict(phase='prepare', uses=['标签'], compute='分桶计数', result='表'),
                       dict(phase='apply', uses=['工况', '标签' if leak else '表'],
                            compute='条件频率归一化', result='预测')])


def finding(cid, action='keep'):
    return dict(challenge_id=cid, replay='从读数查表，返回频率', question='使用时拿得到输入吗？',
                weak_link='记录偏少', correction='回退到整体分布', action=action, evidence_ids=[])


class Scripted:
    name = 'method-fixture'

    def __init__(self, *, leak=False, drift=False, paper=False):
        self.stages = []
        self.data = {}
        self.prompts = {}
        self.leak, self.drift, self.paper = leak, drift, paper

    def generate(self, task):
        stage = task.stage
        payload = json.loads(task.prompt.split('BEGIN_RESEARCH_DATA\n')[1].split('\nEND_RESEARCH_DATA')[0])
        self.data.setdefault(stage, []).append(payload)
        self.prompts[stage] = task.prompt
        self.stages.append(stage)
        return BackendResult(self.answer(stage, payload))

    def answer(self, stage, data):
        ids = [c['challenge_id'] for c in data.get('challenges', [])]
        if stage == 'method_concept':
            return dict(goal_quote=CLAIM[:7], definition='从历史估计离线需求',
                        deliverable='需求数量', at_use='设备离线时', visible='过去工况',
                        unknown='未来传感器', role='根据工况估计', added_value='表达不确定性',
                        assumption='历史机制能复用')
        if stage == 'method_scope':
            feedback = data['feedback']
            commitments = []
            withdraw = [{**i, 'correction': feedback} for i in data['previous'].get('commitments', [])
                        if feedback.startswith('撤回')]
            if feedback.startswith('长期'):
                commitments.append(dict(source=data['feedback_id'], requirement=feedback))
            requests = [dict(question='核对索引如何构造', query='', paper_ids=['index'],
                             relation='shared_obstacle')] if self.paper else []
            return dict(bottleneck='无法提前读取结果', challenges=[challenge(), challenge(2)],
                        revision_targets=['C2'] if feedback and data['previous'].get('challenges') else [],
                        requests=requests, withdrawals=withdraw,
                        concept_updates=[dict(field='visible', value=feedback, quote=feedback)]
                        if feedback.startswith('明确') else [],
                        revision_focus=feedback, commitments=commitments)
        if stage == 'inspect_source':
            return {'observations': [dict(statement='Stores an empirical distribution', quote=QUOTE,
                    kind='author_claim', conditions='Offline collection', source_section='Algorithm 1')]}
        if stage == 'method_transfer':
            groups = data['source_groups']
            output = {key: [] for key in groups}
            key = next(iter(groups))
            output[key].append(dict(evidence_ids=groups[key]['evidence_ids'][:1],
                                    original_operation='存储分布', original_condition='历史齐全',
                                    original_obstacle='部分可见', missing_input='设备离线',
                                    alternative='不能用实时反馈', shared_structure='同类输入', adaptation='检索工况'))
            return dict(implication='可以用分布代替单点', by_source=output)
        if stage in ('method_minimal', 'method_alternative'):
            return dict(thesis=stage + ' 独立构思', parts=[part(i, leak=self.leak and i=='C1') for i in ids],
                        interpretation='离线时只有历史数据', assumption='记录可比', loss_if_removed='失去条件差异')
        if stage == 'method_compare':
            return dict(choice='A', rationale='减少统计负担', closest_response='直接回归',
                        resolution='不假定可读新记录', revisit=[],
                        difference='保留分布', dispensable='全局常量', evidence_ids=[])
        if stage == 'method_walk':
            return dict(findings=[finding(i) for i in ids], strongest_rival='全局频率',
                        discriminating_prediction='分组后概率有差异', requests=[])
        if stage == 'method_rebuild':
            return dict(parts=[part(i) for i in ids], change='将标签读操作移到准备阶段', assumption='历史充足')
        if stage == 'method_verify':
            return dict(findings=[finding(i) for i in ids], resolution='复核后只使用当前读数和历史统计')
        if stage == 'method_write':
            action = '用新机制' if data['feedback'] else '历史条件分布'
            return dict(thesis='维修需求' if not self.drift or data.get('realign') else '预测故障位置',
                        transition='从观测限制入手', parts=[
                            dict(part(i, action), reader_question='看不到设备接下来的状态，如何估计需求？')
                            for i in ids],
                        connection='将第一步的统计交给下一步', contribution='限定可预测部分',
                        prediction='减少过度自信', evidence_ids=[],
                        responses=[dict(challenge_id=i, decision='adapt', reason='仅使用记录') for i in ids],
                        changes=action)
        if stage == 'method_assess':
            return dict(alignment='different_goal' if data['design']['thesis']=='预测故障位置' else 'aligned',
                        fit='目标应为维修需求', depth='机制具体', feasibility='用历史记录',
                        rival='直接估计', strongest_assumption='历史足够', next_decision='选择工况',
                        rating='revise')
        raise AssertionError(stage)


class MethodWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root)
        self.addCleanup(self.store.close)
        self.cfg = dict(DEFAULTS, output_dir=str(self.root / 'results'), auto_search=False,
                        fetch_full_text=False)
        write_config(self.root, self.cfg)

    def idea(self):
        self.store.set_many({'status': 'completed', 'topic': '离线维修', 'workflow': 'question',
                             'research_brief': dict(title='需求预测', background='设备离线',
                                                    research_claim=CLAIM, motivation='减少停机',
                                                    problem='无法观测未来', closest_work_ids=[], evidence_ids=[])})

    def controller(self, backend, **overrides):
        return Controller(self.store, backend, dict(self.cfg, **overrides))

    def test_accept_once_freeze_idea_and_keep_versions_after_reopening(self):
        self.idea()
        original = self.store.get('research_brief')
        snapshot, path = confirm_idea(self.store, self.cfg)
        self.assertIn(CLAIM, path.read_text(encoding='utf-8'))
        self.assertEqual(json.loads(path.with_suffix('.json').read_text(encoding='utf-8')), snapshot)
        self.assertEqual(confirm_idea(self.store, self.cfg), (snapshot, path))
        self.assertEqual(self.store.get('calls_used', 0), 0)
        record = develop_method(self.controller(Scripted()))
        self.assertEqual(record['anchor'], snapshot['anchor'])
        self.assertEqual(self.store.get('research_brief'), original)
        self.store.set('problem_checkpoint', {'state':'discussing'})
        self.assertIsNone(current_method(self.store))
        with self.assertRaises(ValueError):
            prepare_input(self.store, '')
        self.store.set_many({'problem_checkpoint': {'state':'confirmed'},
                             'research_brief': {**original, 'research_claim': '第二个目标'}})
        self.assertIsNone(current_method(self.store))
        second, other = confirm_idea(self.store, self.cfg)
        self.assertEqual(second['version'], 2)
        self.assertNotEqual(path, other)
        self.assertNotIn('第二个目标', path.read_text(encoding='utf-8'))
        self.assertEqual(len(self.store.get('method_history')), 1)

    def test_short_card_pairs_reader_questions_with_operations_and_keeps_detail(self):
        record = develop_method(self.controller(Scripted()), 'new ' + CLAIM)
        refs = Citations.from_store(self.store)
        view = method_view(self.store, refs)
        self.assertIn('### 1. 看不到设备接下来的状态，如何估计需求？', view['card'])
        self.assertIn('历史条件分布', view['card'])
        self.assertIn('限定可预测部分', view['card'])
        for original in (CLAIM, '从观测限制入手', '缺少未来观测', '分桶计数', '减少过度自信'):
            self.assertNotIn(original, view['card'])
            self.assertIn(original, view['detail'])
        # Opening an earlier revision must not need a new model call.
        record['design']['parts'][0].pop('reader_question')
        analysis = '旧版中的长段分析。' * 35
        record['challenges'][0]['difficulty'] = analysis
        card = method_markdown(record, refs)
        self.assertIn('### 技术难点 1', card)
        self.assertIn('历史条件分布', card)
        self.assertNotIn(analysis, card)
        self.assertIn(analysis, method_markdown(record, refs, detail=True))

    def test_independent_routes_critic_rebuild_and_separate_assessor(self):
        backend = Scripted(leak=True, drift=True)
        record = develop_method(self.controller(backend), 'new ' + CLAIM)
        self.assertEqual(backend.data['method_alternative'], backend.data['method_minimal'])
        self.assertNotIn('routes', backend.data['method_alternative'][0])
        self.assertIn('离线监督', str(backend.data['method_walk'][0]['flow_issues']))
        self.assertEqual([c['challenge_id'] for c in backend.data['method_rebuild'][0]['challenges']], ['C1'])
        self.assertFalse(backend.data['method_verify'][0]['flow_issues'])
        self.assertIn('verification', backend.data['method_write'][0])
        self.assertNotIn('comparison', backend.data['method_assess'][0])
        self.assertNotIn('routes', backend.data['method_assess'][0])
        self.assertNotIn('previous', backend.data['method_assess'][0])
        self.assertNotIn('responses', backend.data['method_assess'][0]['design'])
        self.assertEqual(record['design']['thesis'], '维修需求')
        self.assertEqual(backend.stages.count('method_write'), 2)
        self.assertEqual(backend.stages.count('method_assess'), 2)
        self.assertEqual(record['assessment']['rating'], 'revise')
        self.assertIn('独立推演一次', backend.prompts['method_walk'])
        self.assertIn('将同一条论证', backend.prompts['method_write'])
        self.assertNotIn('将同一条论证', backend.prompts['method_minimal'])
        self.assertIn('复核后', method_view(self.store, Citations.from_store(self.store))['detail'])
        self.assertNotIn('复核后', method_markdown(record, Citations.from_store(self.store)))
        self.assertFalse(record['flow_issues'])

    def test_cross_field_reads_serve_both_authors_and_survive_resume(self):
        from datetime import date

        class Exploring(Scripted):
            def answer(self, stage, data):
                if stage == 'method_scout':
                    groups = [dict(challenge_id='C1', field='排队论', question='如何估算等待时间？',
                                   operation='状态转移', query='service queue', alternate='waiting time',
                                   purpose='transfer'),
                              dict(challenge_id='C2', field='可靠性', question='何时停止？',
                                   operation='稀疏风险估计', query='hazard function', alternate='failure rate',
                                   purpose='boundary')]
                    return dict(gap='初次检索缺少边界条件', perspectives=groups + [groups[0]])
                if stage == 'method_pick':
                    return dict(rationale='两种操作互补', picks=[
                        dict(perspective=g['perspective'], hit=g['hits'][0]['hit'],
                             why=g['operation'], question=g['question']) for g in data['candidates']])
                return super().answer(stage, data)

        def paper(pid, name):
            return normalize_paper(dict(id=pid, title=name, publication_date=date.today().isoformat(),
                venue='ICML', venue_evidence='fixture', url='https://example.org/' + pid,
                text='Introduction\nBackground\n\nAlgorithm 1\n' + QUOTE, content_kind='full_text'))

        first, second = paper('index', 'Waiting time'), paper('other', 'Hazard function')
        calls = []

        def search(query, reason, **options):
            calls.append(query)
            self.assertEqual(options['purpose'], 'method')
            hits = {'waiting time': [first], 'hazard function': [first, second]}.get(query, [])
            ledger = self.store.get('search_ledger', {})
            ledger[query] = dict(query=query, status='completed', metadata=hits,
                                 filters=options['candidate']['design_search_plan']['window'])
            self.store.set('search_ledger', ledger)
            return query

        backend = Exploring()
        cfg = dict(auto_search=True, fetch_full_text=True, backend='codex')
        with patch.object(Controller, 'search_once', side_effect=search), \
                patch.object(Controller, 'select_search_results'), \
                patch('research_idea.method_breadth.enrich_screening_pool',
                      side_effect=lambda papers, **opts: (papers, {})) as enriched:
            # Stop after the first supplementary original. A retry must not
            # treat it as an old paper and reshuffle the remaining screen.
            with self.assertRaises(BudgetExhausted):
                develop_method(Controller(self.store, backend, dict(self.cfg, **cfg, max_calls=5)), 'new ' + CLAIM)
            self.assertIn('cross_field_slate', pending_method(self.store))
            record = develop_method(Controller(self.store, backend, dict(self.cfg, **cfg)))
            self.assertEqual(calls.count('service queue'), 1)
            self.assertEqual(calls.count('waiting time'), 1)
            enriched.assert_called_once()
            self.assertEqual(backend.stages.count('method_pick'), 1)
            self.assertEqual(backend.stages.count('inspect_source'), 2)
            self.assertEqual([row['paper_id'] for row in record['cross_field']['coverage'] if row['read']],
                             ['index', 'other'])
            self.assertEqual(backend.data['method_minimal'], backend.data['method_alternative'])
            payload = backend.data['method_minimal'][0]
            self.assertEqual({e['paper_id'] for e in payload['evidence']}, {'index', 'other'})
            self.assertEqual(len(payload['cross_field_questions']), 2)
            self.assertNotIn('candidates', payload)
            self.assertIn('跨领域补查', method_view(self.store, Citations.from_store(self.store))['detail'])
            self.assertNotIn('跨领域补查', method_markdown(record, Citations.from_store(self.store)))
            develop_method(Controller(self.store, backend, dict(self.cfg, **cfg)), '只改第二步的措辞')
            self.assertEqual(backend.stages.count('method_scout'), 1)

    def test_cross_field_screen_cannot_invent_a_source_or_misattribute_a_hit(self):
        from research_idea.method_breadth import validate_pick, validate_scout
        groups = [dict(perspective='P1', hits=[dict(hit='H1')]),
                  dict(perspective='P2', hits=[dict(hit='H2')])]
        pick = dict(perspective='P1', hit='H1', why='机制', question='条件')
        validate_pick([pick], groups)
        validate_pick([], groups)
        for invalid in ([pick, pick], [dict(pick, hit='H2')], [dict(pick, hit='absent')]):
            with self.assertRaises(ValueError):
                validate_pick(invalid, groups)
        with self.assertRaises(ValueError):
            validate_scout({'perspectives': [{'challenge_id': 'C9'}]}, [{'challenge_id': 'C1'}])

    def test_interleaved_evidence_does_not_import_a_later_stage_on_resume(self):
        from research_idea.method_workflow import _sources
        from research_idea.method_sources import publication_window
        for pid in ('a', 'b', 'later'):
            self.store.put('papers', normalize_paper(dict(id=pid, title='Title ' + pid)))
            self.store.replace_evidence(pid, [
                dict(id=f'{pid}{i}', paper_id=pid, source_kind='full_text', quote='q' * 5800)
                for i in range(3)])
        result = _sources(self.store, ['a0', 'a1', 'a2', 'b0'], ['a', 'b'], window=publication_window(),
                          restricted=True)
        self.assertEqual([r['id'] for r in result['evidence']][:2], ['a0', 'b0'])
        self.assertEqual([r['id'] for r in result['paper_index']], ['a', 'b'])

    def test_comparison_and_replay_independently_route_disagreements(self):
        class Disagreement(Scripted):
            def answer(self, stage, data):
                value = super().answer(stage, data)
                if stage == 'method_compare':
                    value.update(revisit=['C2'], resolution='不能假定客户提供了未来需求')
                return value
        backend = Disagreement()
        row = develop_method(self.controller(backend), 'new ' + CLAIM)
        self.assertNotIn('comparison', backend.data['method_walk'][0])
        self.assertEqual(backend.data['method_walk'][0]['choice'], 'A')
        self.assertEqual([c['challenge_id'] for c in backend.data['method_rebuild'][0]['challenges']], ['C2'])
        self.assertEqual(backend.data['method_verify'][0]['disagreement'], row['comparison']['resolution'])
        self.assertEqual(row['anchor']['research_claim'], CLAIM)
        self.assertFalse(row['commitments'])

    def test_local_revision_changes_only_one_part_and_carries_sourced_constraints(self):
        backend = Scripted()
        first = develop_method(self.controller(backend), 'new ' + CLAIM)
        previous_calls = len(backend.stages)
        self.assertEqual(develop_method(self.controller(backend)), first)
        self.assertEqual(len(backend.stages), previous_calls)
        second = develop_method(self.controller(backend), '长期不使用额外传感器')
        self.assertNotIn('method_alternative', backend.stages[previous_calls:])
        self.assertNotIn('method_compare', backend.stages[previous_calls:])
        self.assertEqual(first['design']['parts'][0], second['design']['parts'][0])
        self.assertNotEqual(first['design']['parts'][1], second['design']['parts'][1])
        third = develop_method(self.controller(backend), '本次解释一下第二步')
        self.assertEqual(third['commitments'], [{'source': 'R2', 'requirement': '长期不使用额外传感器'}])
        self.assertEqual(len(self.store.get('method_history')), 3)
        self.assertEqual(third['anchor']['idea_version'], 1)
        self.assertEqual(self.store.get('chat_messages', []), [])

    def test_cancel_and_resume_after_budget_boundary_without_replaying_successful_author(self):
        backend = Scripted()
        with self.assertRaises(BudgetExhausted):
            develop_method(self.controller(backend, max_calls=3), 'new ' + CLAIM)
        self.assertEqual(confirmed_idea(self.store)['version'], 1)
        self.assertTrue(pending_method(self.store))
        self.assertFalse(current_method(self.store))
        done = develop_method(self.controller(backend))
        self.assertEqual(backend.stages.count('method_scope'), 1)
        self.assertEqual(backend.stages.count('method_minimal'), 1)
        self.assertIsNone(pending_method(self.store))
        self.assertEqual(done['revision'], 1)

    def test_method_switch_keeps_completed_work_and_real_role_attribution(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from research_idea.cli import main

        old = dict(backend='antigravity', model='original', reasoning_effort='high')
        write_config(self.root, {**self.cfg, **old})
        first = Scripted()
        with self.assertRaises(BudgetExhausted):
            develop_method(Controller(self.store, first, dict(self.cfg, max_calls=3, **old)), 'new ' + CLAIM)
        self.assertEqual(first.stages, ['method_concept', 'method_scope', 'method_minimal'])
        replacement = Scripted()
        args = ['method', '--project', str(self.root), '--backend', 'codex', '--model', 'second',
                '--reasoning-effort', 'high', '--keep-completed', '--codex-fast', '--no-search']
        with patch('research_idea.method_command.make_backend', return_value=replacement), \
                redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(main(args), 0)
        self.assertEqual(replacement.stages[0], 'method_alternative')
        self.assertTrue(set(first.stages).isdisjoint(replacement.stages))
        saved = current_method(self.store)
        for stage in first.stages:
            self.assertEqual(saved['models'][stage]['model'], 'original')
            self.assertNotIn('requested_service_tier', saved['models'][stage])
        self.assertEqual(saved['models']['method_write']['model'], 'second')
        self.assertEqual(saved['models']['method_write']['requested_service_tier'], 'fast')
        self.assertIsNone(pending_method(self.store))
        self.assertNotIn('resume_models', saved)

    def test_technical_output_can_only_use_each_originals_own_passages(self):
        from research_idea.method_workflow import _source_groups, _join_transfers
        from research_idea.schema import task_schema, validate, SCHEMAS
        sources = dict(transfer_paper_ids=['p1', 'p2'],
                       paper_index=[{'id': pid, 'title': pid} for pid in ('p1', 'p2', 'p3')],
                       evidence=[dict(id='a', paper_id='p1', source_kind='full_text'),
                                 dict(id='b', paper_id='p2', source_kind='full_text'),
                                 dict(id='c', paper_id='p1', source_kind='abstract'),
                                 dict(id='d', paper_id='p3', source_kind='full_text')])
        groups = sources['source_groups'] = _source_groups(sources)
        self.assertEqual(set(groups), {'S1', 'S2'})
        schema = task_schema('method_transfer', sources)
        response = Scripted().answer('method_transfer', sources)
        validate(response, schema)
        result = _join_transfers(groups, response)
        validate(result, SCHEMAS['method_transfer'])
        self.assertEqual(result['transfers'][0]['paper_id'], 'p1')
        _check('method_transfer', sources, result)
        for invalid in ('b', 'c', 'd', 'nonexistent'):
            response['by_source']['S1'][0]['evidence_ids'] = [invalid]
            with self.assertRaisesRegex(ValueError, 'S1'):
                validate(response, schema)
            with self.assertRaises(ValueError):
                _check('method_transfer', sources, _join_transfers(groups, response))
        # Generic signal names must stay unconstrained and a second project
        # cannot inherit the first project's available passages.
        part = task_schema('method_minimal', sources)['properties']['parts']['items']['properties']
        self.assertEqual(part['evidence_ids']['items']['enum'], ['a', 'b', 'c', 'd'])
        self.assertNotIn('enum', part['steps']['items']['properties']['uses']['items'])
        self.assertNotIn('enum', SCHEMAS['method_compare']['properties']['evidence_ids']['items'])

    def test_method_resume_invalidates_changed_inputs(self):
        from research_idea.method_workflow import keep_completed_steps
        with self.assertRaises(BudgetExhausted):
            develop_method(self.controller(Scripted(), max_calls=3), 'new ' + CLAIM)
        keep_completed_steps(self.store, self.cfg)
        pending = pending_method(self.store)
        pending['feedback'] = '只讨论新的前提'
        self.store.set('method_pending', pending)
        second = Scripted()
        result = develop_method(self.controller(second, model='another'))
        self.assertEqual(second.stages[:2], ['method_scope', 'method_minimal'])
        self.assertEqual(result['models']['method_scope']['model'], 'another')
        self.assertIsNone(pending_method(self.store))

    def test_method_model_switch_recomputes_by_default(self):
        with self.assertRaises(BudgetExhausted):
            develop_method(self.controller(Scripted(), max_calls=3), 'new ' + CLAIM)
        second = Scripted()
        develop_method(self.controller(second, model='another'))
        self.assertEqual(second.stages[:2], ['method_scope', 'method_minimal'])

    def test_single_author_offline_reading_export_and_question_evidence_isolation(self):
        self.idea()
        from datetime import date
        self.store.put('papers', normalize_paper(dict(id='index', title='Reusable index',
                       venue='ICML', venue_evidence='test fixture', publication_date=date.today().isoformat(),
                       url='https://example.org/paper', content_kind='full_text',
                       text='Introduction\nBackground\n\nAlgorithm 1\n'+QUOTE)))
        self.store.set('question_source_evidence', ['keep'])
        backend = Scripted(paper=True)
        with patch.object(Controller, 'search_once', side_effect=AssertionError('offline')):
            record = develop_method(self.controller(backend, multi_agent=False))
        self.assertEqual(backend.stages, ['method_concept','method_scope','inspect_source','method_transfer',
                                          'method_minimal','method_walk','method_write'])
        self.assertEqual(self.store.get('question_source_evidence'), ['keep'])
        self.assertTrue(self.store.get('method_reading_ledger'))
        self.assertFalse(self.store.get('problem_research_ledger'))
        self.assertEqual(backend.data['inspect_source'][0]['purpose'], 'technical_design')
        self.assertEqual(backend.data['method_transfer'][0]['evidence'][0]['quote'], QUOTE)
        md, result = export_report(self.store)
        report = json.loads(result.read_text(encoding='utf-8'))
        self.assertEqual(report['method'], record)
        self.assertIn('Reusable index', md.read_text(encoding='utf-8'))
        self.assertEqual(report['confirmed_idea']['version'], 1)
        self.assertNotIn('assessment', record)

    def test_late_full_text_reopens_only_the_method_and_identical_import_is_free(self):
        from datetime import date
        from research_idea.method_command import add_method_materials
        self.idea()
        source = dict(id='index', title='Reusable index', venue='ICML',
                      venue_evidence='fixture', publication_date=date.today().isoformat(),
                      aliases=['another-version'], abstract='Insufficient for a transfer')
        add_method_materials(self.store, [source])
        backend = Scripted()
        first = develop_method(self.controller(backend, multi_agent=False))
        self.assertNotIn('method_transfer', backend.stages)
        self.assertEqual(first['revision'], 1)
        version = confirmed_idea(self.store)
        original = dict(id='another-version', title=source['title'], text='Algorithm 1\n' + QUOTE,
                        content_kind='full_text')
        add_method_materials(self.store, [original])
        revised = develop_method(self.controller(backend, multi_agent=False))
        self.assertEqual(revised['revision'], 2)
        self.assertEqual(revised['new_materials'], ['index'])
        self.assertEqual(confirmed_idea(self.store), version)
        self.assertEqual([p['id'] for p in self.store.rows('papers')], ['index'])
        self.assertEqual(backend.stages.count('method_concept'), 1)
        self.assertEqual(backend.stages.count('inspect_source'), 1)
        self.assertEqual(backend.data['method_transfer'][0]['evidence'][0]['quote'], QUOTE)
        calls = self.store.get('calls_used')
        add_method_materials(self.store, [original, source])
        self.assertEqual(develop_method(self.controller(backend, multi_agent=False)), revised)
        self.assertEqual(self.store.get('calls_used'), calls)

    def test_review_order_is_joined_locally_without_an_extra_model_turn(self):
        class PrioritizedReview(Scripted):
            def answer(self, stage, data):
                result = super().answer(stage, data)
                if stage in ('method_walk', 'method_verify'):
                    for row in result['findings']:
                        row['action'] = 'repair'
                        row['question'] = '检查 ' + row['challenge_id']
                    result['findings'].reverse()
                if stage == 'method_write':
                    result['responses'].reverse()
                return result

        backend = PrioritizedReview()
        row = develop_method(self.controller(backend), 'new ' + CLAIM)
        for stage in ('method_walk', 'method_verify', 'method_write'):
            self.assertEqual(backend.stages.count(stage), 1)
        for review in (row['walk'], row['verification']):
            self.assertEqual([(r['challenge_id'], r['question']) for r in review['findings']],
                             [('C1', '检查 C1'), ('C2', '检查 C2')])
        self.assertEqual([r['challenge_id'] for r in row['design']['responses']], ['C1', 'C2'])

    def test_review_join_rejects_gaps_duplicates_unknown_ids_and_reordered_steps(self):
        payload = dict(paper_index=[], evidence=[], challenges=[{'challenge_id': key} for key in ('C1', 'C2')])
        for field in ('findings', 'responses'):
            for ids in (['C1'], ['C1', 'C1'], ['C2', 'C3'], ['C1', 'C2', 'C2']):
                with self.subTest(field=field, ids=ids), self.assertRaises(ValueError):
                    _check('method_walk' if field == 'findings' else 'method_write', payload,
                           {field: [dict(challenge_id=key) for key in ids]})
        with self.assertRaises(ValueError):
            _check('method_write', payload, {'parts': [part('C2'), part('C1')]})

    def test_no_new_topic_over_active_project_or_invalid_transfer(self):
        self.idea()
        with self.assertRaises(ValueError):
            prepare_input(self.store, 'new 替换主张', initialize=True)
        inputs = dict(paper_index=[{'id': 'a'}, {'id': 'b'}],
                      evidence=[dict(id='ev_a', paper_id='a', source_kind='full_text')])
        for pid, eid in [('a', 'ev_missing'), ('b', 'ev_a')]:
            with self.assertRaises(ValueError):
                _check('method_transfer', inputs,
                       dict(transfers=[dict(paper_id=pid, evidence_ids=[eid])]))
        with self.assertRaises(ValueError):
            _check('method_write', dict(inputs, challenges=[{'challenge_id': 'C1'}]),
                   dict(parts=[{'challenge_id': 'C2'}]))
        self.assertFalse(self.store.get('method_seed'))

    def test_clarification_precedes_design_and_is_pinned_during_critique(self):
        from research_idea.method_memory import clarify_concept, current_concept
        backend = Scripted(leak=True)
        flow = self.controller(backend)
        first = develop_method(flow, 'new ' + CLAIM)
        self.assertEqual(backend.stages[0], 'method_concept')
        initial = current_concept(self.store)
        self.assertEqual(initial, clarify_concept(flow))
        self.assertEqual(backend.stages.count('method_concept'), 1)
        for stage in backend.stages[1:]:
            self.assertEqual(backend.data[stage][0]['concept'], initial['definition'])
        version = develop_method(flow, '明确只有过去的工况可用')
        second = current_concept(self.store)
        self.assertEqual(second['version'], 2)
        self.assertEqual(current_method(self.store), version)
        self.assertEqual(version['revision'], 2)
        self.assertEqual(first['anchor'], version['anchor'])
        self.assertEqual(backend.data['method_assess'][-1]['concept_correction'], second['correction'])
        self.assertEqual(version['concept']['visible'], '明确只有过去的工况可用')
        self.assertEqual(self.store.get('method_history')[0], first)
        third = develop_method(flow, '请补充解释')
        self.assertEqual(third['concept'], version['concept'])
        self.assertEqual(third['concept_version'], 2)
        self.assertEqual(backend.stages.count('method_concept'), 1)

    def test_user_request_survives_omission_and_requires_sourced_withdrawal(self):
        from research_idea.method_memory import earlier_decisions, updated_commitments
        backend = Scripted()
        flow = self.controller(backend)
        develop_method(flow, 'new ' + CLAIM)
        kept = develop_method(flow, '长期保留工况限制')['commitments']
        develop_method(flow, '仅这次少写一点')
        result = develop_method(flow, '只讨论代价')
        self.assertEqual(result['commitments'], kept)
        self.assertEqual(backend.data['method_assess'][-1]['commitments'], kept)
        recalled = earlier_decisions(self.store.get('method_history'), '工况限制')
        self.assertIn('R2', [item['source'] for item in recalled])
        with self.assertRaises(ValueError):
            updated_commitments(kept, [], [dict(kept[0], correction='编造的撤回')], '另一个问题', 'R5')
        self.assertFalse(develop_method(flow, '撤回之前的工况限制')['commitments'])
        self.assertEqual(self.store.get('method_history')[1]['commitments'], kept)

    def test_branching_inputs_do_not_pretend_to_be_available(self):
        c = [dict(challenge(), challenge_id='C1')]
        invalid = part('C1')
        invalid['steps'][0]['uses'] = ['预测']
        invalid['signals'][1]['access'] = 'unavailable'
        self.assertEqual(len(flow_issues([invalid], c)), 2)
        self.assertEqual(flow_issues([part('C1')], c), [])
        plan = reading_plan({'requests': []}, [challenge(), challenge(2)], enabled=True, revising=False)
        self.assertEqual(len(plan), 2)
        self.assertTrue(all(r['relation']=='shared_obstacle' for r in plan))
        self.assertEqual(reading_plan({'requests': []}, c, enabled=True, revising=True), [])

    def test_batch_method_save_only_then_resume_same_idea_and_read_back(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from research_idea.cli import main
        args = ['method', '--project', str(self.root)]
        buf = StringIO()
        with patch('research_idea.method_command.make_backend', return_value=Scripted()) as factory, \
                redirect_stdout(buf), redirect_stderr(StringIO()):
            self.assertEqual(main(args + ['--idea', CLAIM, '--save-only']), 0)
            factory.assert_not_called()
            self.assertTrue(Path(json.loads(buf.getvalue())['idea']).exists())
            self.assertEqual(main(args + ['--no-search']), 0)
            calls = self.store.get('calls_used')
            self.assertGreater(calls, 0)
            self.assertEqual(main(args + ['--detail']), 0)
            self.assertEqual(self.store.get('calls_used'), calls)
        self.assertEqual(current_method(self.store)['anchor']['research_claim'], CLAIM)

    def test_direct_status_and_export_expose_design_progress_and_model_settings(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from research_idea.cli import main
        from research_idea.method_view import method_status
        prepare_input(self.store, 'new ' + CLAIM, initialize=True)
        confirm_idea(self.store, self.cfg)
        self.assertEqual(method_status(self.store)['state'], 'saved')
        cfg = dict(backend='codex', model='test-model', codex_fast=True, reasoning_effort='ultra')
        record = develop_method(Controller(self.store, Scripted(), dict(self.cfg, **cfg)))
        self.assertEqual(record['models']['method_concept']['requested_service_tier'], 'fast')
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(main(['status', '--project', str(self.root)]), 0)
        status = json.loads(output.getvalue())
        self.assertEqual(status['status'], 'completed')
        self.assertEqual(status['method'], {'state':'completed', 'idea_version':1, 'revision':1})
        path, machine = export_report(self.store)
        self.assertEqual(json.loads(machine.read_text(encoding='utf-8'))['status'], 'completed')
        self.assertIn('test-model · ultra · Fast', path.read_text(encoding='utf-8'))
        self.assertNotIn('test-model', method_markdown(record, Citations.from_store(self.store)))

    def test_worker_direct_entry_uses_same_output_and_never_calls_a_provider(self):
        from research_idea import chat_worker
        backend = Scripted()
        with patch.object(chat_worker, 'make_backend', return_value=backend), patch.object(chat_worker, 'event') as emit:
            chat_worker.method(self.root, 'new ' + CLAIM)
        self.assertIn('method', [item.args[0] for item in emit.call_args_list])
        self.assertTrue((Path(self.store.get('last_output_dir'))/'report.md').is_file())
        self.assertEqual(current_method(self.store)['anchor']['research_claim'], CLAIM)
