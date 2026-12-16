"""Durable pause between problem discovery and idea construction."""
from copy import deepcopy

from .conversation import MEMORY_INSTRUCTIONS, memory_context, revised_memory, finish_turn, supplied_user_ids, bind_discussion_memory
from .store import digest, now
from .judgments import assessment_lines, current_decisions

WAITING = 'awaiting_problem_discussion'
WAITING_BY_KIND = {'direction': 'awaiting_direction_discussion', 'problem': WAITING}
DISCUSSION_INSTRUCTIONS = """
研究停在问题讨论阶段。围绕用户本轮消息，结合当前问题、已有方法和原文资料进行讨论。若提供上一版研究主张，用户正在就它继续讨论。
先直接解释用户困惑的地方：到底什么事情做不到，为什么重要，现有方法正常发挥以后为什么仍可能留下它。
支持纠正原因、重新选择问题、提出新切口。只问问题不代表用户同意你的建议；保留其他候选的原论证。
合理猜想可以大胆推进，区分来源报告和推演。不能把“让模型准确判断/发现问题”当作解决难点的理由。
不要在此展开技术方案、实验计划或宣称检索已完成。引用事实使用提供的论文和 evidence IDs。
updated_problems 仅给出需要改动或新增的问题完整记录，未改动的留在原处；selected_problems
仅在实际调整重点时填写完整选择及理由，否则 []。追问需要解释时可以只答复，两者均为 []。
当前 problem_model 是正在讨论的工作版本，不代表用户已认可。你可以根据本轮讨论主动修改问题和
优先建议，无须用户逐字段批准；/continue 才会按当前版本推进。如果本轮分析改变了对原因或优先级的判断，
同步返回 updated_problems 或 selected_problems，不能只在 answer 口头否定旧论证、让后续仍沿用它。
answer 说明改了哪里、为什么，把自己的推荐标为当前建议，不伪装为用户已经选择。只解释而判断未变时可不改记录。
程序只在用户输入 /continue 后往下运行；普通对话即便提到“继续”也保持讨论状态。
""" + MEMORY_INSTRUCTIONS


def source_key(controller):
    ids = set(controller.initial_paper_ids())
    question_refs = set(controller.store.get('question_source_evidence', []))
    ids.update(e['paper_id'] for e in controller.store.rows('evidence') if e['id'] in question_refs)
    # Model/account changes do not erase the human's problem choice. Source or
    # scope changes do require updating the problem discussion on the new basis.
    components = [controller.store.get('source_revision', 0), controller.store.get('topic'), controller.config['constraints'],
        controller.config['max_candidates'],
        {k: controller.config.get(k) for k in ('search_source', 'search_venues', 'max_papers',
            'search_date_mode', 'search_since', 'search_until', 'strategy_months', 'novelty_months',
            'conference_policy', 'search_cs_only', 'arxiv_categories', 'deep_reading',
            'source_chars', 'max_paper_read_chunks', 'max_followup_reads')},
        [{k: p.get(k) for k in ('id', 'text', 'abstract', 'content_kind')} for p in controller.store.rows('papers') if p['id'] in ids]]
    landscape_key = (controller.store.get('literature_landscape') or {}).get('key')
    return digest(components + [landscape_key] if landscape_key else components)


def open_checkpoint(controller, problem, kind='problem'):
    store = controller.store
    old = store.get('problem_checkpoint')
    if old:
        store.event('problem_checkpoint_archived', old)
    history = store.get('discussion_checkpoints', [])
    if old:
        history.append(deepcopy(old))
    created = now()
    checkpoint = dict(research_intent=deepcopy(store.get('research_intent')), kind=kind, checkpoint_id=digest([kind, created, problem, len(history)])[:20],
        state='discussing', revision=1, source_key=source_key(controller),
        original=deepcopy(problem), current=deepcopy(problem), revisions=[], created_at=now(),
        confirmed_revision=None, user_notes_at_open=controller.user_notes())
    store.set_many({'conversation_memory': bind_discussion_memory(store),
                    'discussion_checkpoints': history, 'problem_checkpoint': checkpoint,
                    'status': WAITING_BY_KIND[kind]})
    return checkpoint


def problem_text(store, detail=False):
    checkpoint = store.get('problem_checkpoint') or {}
    problem = checkpoint.get('current', {})
    if not problem:
        return '还没有调研后的候选问题。输入 /run 开始。'
    if checkpoint.get('kind') == 'direction':
        return direction_text(store, problem, detail=detail)
    from .citations import Citations
    citations = Citations.from_store(store)
    lines = ['## 调研后的问题 · 先讨论，再构思', '',
             '**背景：** ' + problem.get('research_frame', {}).get('literature_logic', '')]
    if decision := problem.get('joint_comparison'):
        lines += ['', '**圆桌共同构思与取舍**  ' + decision['reason']]
    for route in problem.get('approach_landscape', []):
        lines += ['', '**现有方法 · ' + route['name'] + '**', route['principle'], route['achieved_progress']]
    chosen = {c['opportunity_id']: c['selection_reason'] for c in problem.get('selected_problems', [])}
    comparisons = {c['opportunity_id']: c for c in problem.get('problem_comparisons', [])}
    decisions = current_decisions(problem)
    entries = {f['opportunity']['id']: f.get('entry') for f in problem.get('formulation', [])}
    outcomes = {f['opportunity']['id']: f.get('outcome') for f in problem.get('formulation', [])}
    for i, case in enumerate(problem.get('opportunities', []), 1):
        lines += ['', f"### 问题 {i}：{case['question']}"]
        for field, label in [('prior_art_delta', '现有办法已经做了什么，为什么还会遇到困难'),
                             ('bottleneck_hypothesis', '我们对原因的判断'), ('derivation', '怎样影响原目标'),
                             ('why_it_matters', '为什么值得研究'), ('research_need', '由此需要推进什么')]:
            if detail or field in {'prior_art_delta', 'why_it_matters', 'research_need'}:
                lines += ['', f'**{label}：** ' + (case[field] if detail else concise(case[field]))]
        if answer := problem.get('defenses', {}).get(case['id']):
            lines += ['', '**答辩后主张**  ' + answer['final_claim']]
            if detail:
                from .presentation import activity_summary
                lines += ['', activity_summary('group_defense', answer, citations)]
        contrast = problem.get('problem_contrasts', {}).get(case['id'], {})
        entry = entries.get(case['id']) or contrast.get('entry', {})
        for field, label in [('alternative', '另一种可能'), ('distinction', '关键分歧'),
                             ('what_changes', '弄清后会改变什么')]:
            if contrast.get(field) and (detail or field == 'distinction'):
                lines += ['', f'**{label}**  ' + contrast[field]]
        outcome = outcomes.get(case['id'])
        if outcome and case['id'] in chosen:
            if detail and outcome.get('target'):
                lines += ['', '**最终想解释的变化**  ' + outcome['target']]
            if detail and outcome.get('same_signal'):
                lines += ['', '**同一条线索还可能意味着什么**  ' + outcome['same_signal']]
            if outcome.get('link'):
                lines += ['', '**怎样看出原问题有了进展**  ' + outcome['link']]
        if entry and (detail or case['id'] in chosen):
            lines += ['', '**从哪里入手**  ' + entry['access'], '', '**为什么有希望**  ' + entry['why_informative']]
            if detail:
                lines += ['', '**关键线索**  ' + entry['signal'], '', '**最怕哪一步不成立**  ' + entry['fragile_assumption']]
                if entry['evidence_ids']:
                    lines += ['', '**线索来源**  ' + '、'.join(citations.reference(eid) for eid in entry['evidence_ids'])]
        compared = set()
        if detail:
            for response in contrast.get('closest_responses', []):
                pid = response['paper_id']
                compared.add(pid)
                basis = {'full_text': '正文依据', 'abstract': '摘要主张',
                         'notes': '资料笔记', 'lead': '补读线索'}[response['basis']]
                locations = list(dict.fromkeys(citations.location(citations.evidence[eid])
                    for eid in response['evidence_ids'] if eid in citations.evidence))
                lines += ['', f'**{basis}**  ' + ' · '.join([citations.paper(pid), *locations])]
                if response['scope']:
                    lines += ['', response['scope']]
            remaining = comparisons.get(case['id'], {}).get('if_resolved')
            if remaining:
                lines += ['', '**有了答案之后**  ' + remaining]
        decision = decisions.get(case['id'])
        if decision and (detail or case['id'] in chosen):
            if decision.get('issue'):
                lines += ['', '**关键争议**  ' + decision['issue']]
            if decision.get('confidence'):
                lines += ['', '\n\n'.join(assessment_lines(decision, citations))]
            else:  # Earlier projects preserved a choice without an assurance level.
                lines += ['', '**取舍理由**  ' + decision['judgment'], '', '**什么会改变判断**  ' + decision['revisit_if']]
                if decision['evidence_ids']:
                    lines += ['', '**取舍依据**  ' + '、'.join(citations.reference(eid) for eid in decision['evidence_ids'])]
        related = [pid for pid in case.get('closest_work_ids', []) if pid not in compared]
        if related:
            lines += ['', '**相关论文：** ' + '；'.join(citations.paper(pid) for pid in related)]
        if case['id'] in chosen:
            lines += ['', '**优先考虑这个问题的理由：** ' + chosen[case['id']]]
        if detail:
            for explanation in problem.get('explanation_comparisons', {}).get(case['id'], []):
                lines += ['', '**考虑过的原因：** ' + explanation['explanation'],
                          explanation['how_it_arises'],
                          '**已有回应：** ' + explanation['strongest_response'],
                          '**仍值得追问：** ' + explanation['remaining_obstacle'],
                          '**对研究重点的影响：** ' + explanation['implication']]
    lines += ['', '直接输入你的意见，可以追问、纠正或换一个问题。输入 /continue 后，按当前讨论结果整理动机与研究主张。/problems detail 查看完整推导。']
    return citations.text('\n'.join(lines), compact=not detail)


def _discuss_legacy(controller, message):
    from .controller import check_references
    store = controller.store
    checkpoint = store.get('problem_checkpoint')
    context = controller.ideation_context(focus=message['content'])
    memory = memory_context(store, message['content'])
    supplied = supplied_user_ids(memory)

    def revise(value):
        check_references(value, {e['id'] for e in context['evidence']}, {p['id'] for p in context['papers']})
        revised_memory(store, value['memory_updates'], supplied)
        working = deepcopy(checkpoint['current'])
        if not value['updated_problems'] and not value['selected_problems']:
            return working
        cases = {p['id']: p for p in working['opportunities']}
        updates = value['updated_problems']
        if len({p['id'] for p in updates}) != len(updates):
            raise ValueError('Update each problem once')
        routes = {r['id'] for r in context.get('discovery_plan', {}).get('research_routes', [])}
        for item in updates:
            if any(not item[k].strip() for k in ('id', 'question', 'prior_art_delta', 'bottleneck_hypothesis',
                    'derivation', 'why_it_matters', 'research_need')):
                raise ValueError('Explain the revised problem and why it matters')
            if not set(item['research_route_ids']) <= routes:
                raise ValueError('Use actual discovery route IDs')
            if item['basis'] == 'source_observation' and not item['evidence_ids']:
                raise ValueError('Observed problems need source evidence; inferred problems are hypotheses')
            cases[item['id']] = deepcopy(item)
        choices = value['selected_problems'] or working['selected_problems']
        ids = [c['opportunity_id'] for c in choices]
        if len(set(ids)) != len(ids) or not set(ids) <= set(cases) or len(ids) > controller.config['max_candidates']:
            raise ValueError('Choose existing problems within max_candidates')
        if not choices or any(not c['selection_reason'].strip() for c in choices):
            raise ValueError('Explain the current problem choice')
        working.update(opportunities=list(cases.values()), selected_problems=deepcopy(choices))
        working['problem'] = '；'.join(cases[c]['question'] for c in ids)
        working['research_frame']['research_question'] = working['problem']
        working['opportunity_types'] = list(dict.fromkeys(c['problem_origin'] for c in cases.values()))
        # Comparisons predate the dialogue; do not present them as re-evaluated.
        working['problem_comparisons'] = []
        return working

    result = controller.task('discuss_problem', {**context, **memory,
        'problem_model': checkpoint['current'], 'current_user_message': message}, revise, publish=False)
    working = revise(result)
    checkpoint = deepcopy(checkpoint)
    checkpoint['revision'] += 1
    checkpoint['current'] = working
    checkpoint['revisions'].append(dict(revision=checkpoint['revision'], source_message_id=message['id'],
        answer=result['answer'], updated_problems=result['updated_problems'],
        selected_problems=result['selected_problems'], time=now()))
    checkpoint['state'] = 'discussing'
    finish_turn(store, result, supplied, model=controller.config['model'],
        reasoning_effort=controller.config['reasoning_effort'],
        problem_checkpoint=checkpoint, problem_model=working, status=WAITING)
    return result['answer']


def concise(text, limit=420):
    if len(text) <= limit:
        return text
    end = max(text.rfind('。', 0, limit), text.rfind('；', 0, limit))
    return text[:end + 1] if end > limit // 2 else text[:limit] + '…'


def direction_text(store, pool, detail=False):
    from .citations import Citations
    citations = Citations.from_store(store)
    lines = ['## 方向讨论 · 先看看哪些问题值得深入', '', '**背景：** ' + pool['background_logic']]
    for route in pool['approach_landscape']:
        lines += ['', '**现有思路 · ' + route['name'] + '**', route['principle'], route['achieved_progress']]
    if detail:
        for synthesis in pool.get('cross_paper_synthesis', []):
            lines += ['', '**把这些研究连起来看：** ' + synthesis['achieved_progress'],
                      '**共同依赖的条件：** ' + synthesis['shared_premise'],
                      '**条件如何变化：** ' + synthesis['changing_condition'],
                      '**由此可能发生什么：** ' + synthesis['possible_consequence']]
    from .agent_models import ROLE_LABELS
    from .team_memory import direction_origin
    record = store.get('brainstorm') or {}
    for i, seed in enumerate(pool['problem_seeds'], 1):
        lines += ['', f"### 方向 {i} · " + seed['question'], '', seed['entry_reason']]
        if row := direction_origin(record, seed):
            lines += ['', '**构思来源**  ' + '、'.join(ROLE_LABELS[k] for k in row['authors'])]
            if detail and row['reason'] != seed['entry_reason']:
                lines += ['', '**为什么保留**  ' + row['reason']]
    lines += ['', '可以纠正背景、补充你关心的困难，或调整要深入的方向。/continue 后逐个深入比较这些问题。']
    return citations.text('\n'.join(lines), compact=not detail)


def apply_discussion(controller, checkpoint, result, context):
    """Update a working version, never infer agreement from a user's question."""
    from .controller import check_references
    from .discussion_sources import validate_requests
    check_references(result, {e['id'] for e in context['evidence']}, {p['id'] for p in context['papers']})
    validate_requests(result['research_requests'], {p['id'] for p in context['papers']})
    routes = {r['id'] for r in context.get('discovery_plan', {}).get('research_routes', [])}
    working = deepcopy(checkpoint['current'])
    if checkpoint.get('kind') == 'direction':
        if len(result['updated_pool']) > 1:
            raise ValueError('Return zero or one revised direction pool')
        if result['updated_pool']:
            working = deepcopy(result['updated_pool'][0])
        from .agent_models import MAX_GROUPS
        cases = working['problem_seeds']
        if not cases or len(cases) > MAX_GROUPS or len({c['id'] for c in cases}) != len(cases):
            raise ValueError('Keep one to five distinct research directions')
        for case in cases:
            if not all(case[k].strip() for k in ('id', 'question', 'entry_reason')):
                raise ValueError('Explain each direction and its connection to the goal')
            if not set(case['research_route_ids']) <= routes:
                raise ValueError('Use actual research route IDs')
    else:
        background = result['updated_background']
        if len(background) > 1:
            raise ValueError('Return zero or one revised background and approach landscape')
        if background:
            frame = deepcopy(background[0]['research_frame'])
            if any(not text.strip() for text in frame.values()):
                raise ValueError('Connect the updated background, question and research scope')
            frame['user_goal'] = controller.store.get('topic') or ''
            working.update(research_frame=frame,
                           approach_landscape=deepcopy(background[0]['approach_landscape']))
        if result.get('updated_intent'):
            working['research_intent'] = deepcopy(result['updated_intent'][0])
        if not (result['updated_problems'] or result['selected_problems'] or background or result.get('updated_intent')):
            return working
        from .problem_discovery import grounded_contrast
        from .problem_revision import refresh_arguments
        cases = {c['id']: c for c in working['opportunities']}
        updates = result['updated_problems']
        if len({p['id'] for p in updates}) != len(updates):
            raise ValueError('Update each problem once')
        for item in updates:
            if not all(item[k].strip() for k in ('id', 'question', 'prior_art_delta', 'derivation',
                                               'bottleneck_hypothesis', 'why_it_matters', 'research_need')):
                raise ValueError('Explain the revised question and its research value')
            if not set(item['research_route_ids']) <= routes:
                raise ValueError('Use actual research route IDs')
            if item['basis'] == 'source_observation' and not item['evidence_ids']:
                raise ValueError('Observed problems need source evidence; inferred problems are hypotheses')
            case = deepcopy(item)
            contrast = case.pop('contrast', None)  # pending pre-upgrade discussion turns
            if contrast is not None:
                working.setdefault('problem_contrasts', {})[case['id']] = grounded_contrast(contrast, context)
            elif cases.get(case['id']) != case:
                working.get('problem_contrasts', {}).pop(case['id'], None)
            cases[case['id']] = case
        choices = result['selected_problems'] or working['selected_problems']
        ids = [c['opportunity_id'] for c in choices]
        if not ids or len(ids) > controller.config['max_candidates'] or len(set(ids)) != len(ids) or not set(ids) <= cases.keys():
            raise ValueError('Choose existing problems within max_candidates')
        if any(not c['selection_reason'].strip() for c in choices):
            raise ValueError('Explain the research priority')
        working.update(opportunities=list(cases.values()), selected_problems=deepcopy(choices))
        working['problem'] = '；'.join(cases[i]['question'] for i in ids)
        working['research_frame']['research_question'] = working['problem']
        working['opportunity_types'] = list(dict.fromkeys(c['problem_origin'] for c in cases.values()))
        refresh_arguments(checkpoint['current'], working, {item['id'] for item in updates})
    return working


def discuss(controller, message):
    from .idea_score import delivery_for_discussion
    from .reasoning_memory import revised_reasoning
    from .research_intent import revised_intent
    from .landscape import research_mode
    from .discussion_focus import validate_focus, previous_focus, rendered_answer, saved_focus
    store = controller.store
    checkpoint = deepcopy(store.get('problem_checkpoint'))
    if store.get('workflow') != 'question':
        return _discuss_legacy(controller, message)
    previous = checkpoint['current']
    if checkpoint.get('source_key') != source_key(controller):
        raise ValueError('论文或研究范围已变化，请 /run 更新讨论。原话与研究要点已保存。')
    kind = checkpoint.get('kind', 'problem')
    stage = 'discuss_direction' if kind == 'direction' else 'discuss_question'
    memory = memory_context(store, message['content'])
    memory.update(delivery_for_discussion(store, checkpoint))
    from .team_memory import discussion_lookup, discussion_view
    supplied = supplied_user_ids(memory)
    context = controller.ideation_context(focus=message['content'])
    pending = store.get('pending_discussion') or {}
    token = digest([checkpoint['checkpoint_id'], checkpoint['revision'], message['id']]) if checkpoint.get('checkpoint_id') else digest([checkpoint, message['id']])
    def checked(value):
        validate_focus(value)
        revised_intent(controller, value, message)
        apply_discussion(controller, checkpoint, value, context)
        revised_reasoning(store, value.get('reasoning_updates', []), message, checkpoint)
        revised_memory(store, value['memory_updates'], supplied)
    if pending.get('key') == token:
        result = pending['result']
    else:
        history = discussion_lookup(store, checkpoint, message['content'])
        result = controller.task(stage, {**context, **memory, **history, 'discussion_kind': kind,
            'problem_model': discussion_view(previous, history), 'current_user_message': message,
            'previous_discussion_focus': previous_focus(checkpoint),
            'source_work_done': False}, checked, publish=False)
        store.set('pending_discussion', {'key': token, 'result': result})
    working = apply_discussion(controller, checkpoint, result, context)
    if result['research_requests']:
        from .discussion_sources import research_requests, comparison_arguments
        from .source_understanding import understanding_context, reading_result_view
        effective_intent = (result.get('updated_intent') or [context.get('research_intent')])[0]
        reading_context = {'problem_arguments': comparison_arguments(working)}
        if result.get('updated_intent'):
            reading_context.update(research_intent=effective_intent, user_goal=effective_intent['goal'])
        reading_options = {'reading_context': reading_context}
        try:
            work = research_requests(controller, result['research_requests'], key=['discussion', message['id']], **reading_options)
        finally:
            # Only this operation's own source acquisition changes the saved
            # fingerprint; external scope changes still invalidate the pause.
            saved = deepcopy(store.get('problem_checkpoint'))
            saved['source_key'] = source_key(controller)
            store.set('problem_checkpoint', saved)
        context = controller.ideation_context(focus=message['content'])
        view = understanding_context(controller, intent_key=digest(effective_intent))
        context['source_understandings'] = view['readings']
        context['source_understanding_coverage'] = view['coverage']
        working_checkpoint = {**checkpoint, 'current': working}
        def checked_followup(value):
            validate_focus(value)
            revised_intent(controller, value, message)
            apply_discussion(controller, working_checkpoint, value, context)
            revised_reasoning(store, value.get('reasoning_updates', []), message, checkpoint)
            if value['research_requests']:
                raise ValueError("Use this turn's reading results; further questions belong to the next discussion turn")
            revised_memory(store, value['memory_updates'], supplied)
        history = discussion_lookup(store, working_checkpoint, message['content'])
        followup = controller.task(stage, {**context, **memory, **history, 'discussion_kind': kind,
            'problem_model': discussion_view(working, history), 'current_user_message': message, 'source_work_done': True,
            'reading_result': reading_result_view(work), 'previous_discussion': result,
            'previous_discussion_focus': previous_focus(checkpoint),
            'research_intent': effective_intent,
            'research_mode': research_mode(effective_intent),
            'saved_research_intent': store.get('research_intent'),
            'memory_instruction': 'Return the final complete memory_updates and reasoning_updates for this turn against active_memory and reasoning_notes. Replace the preliminary suggestions; do not concatenate them. research_intent is provisional for this reading, not yet saved. Return updated_intent as the final complete revision against saved_research_intent; [] means keep the saved intent.'}, checked_followup, publish=False)
        working = apply_discussion(controller, working_checkpoint, followup, context)
        result = followup
    intent_changes = revised_intent(controller, result, message)
    current_intent = deepcopy(intent_changes.get('research_intent', store.get('research_intent')))
    if kind == 'problem':
        working['research_intent'] = current_intent
    result = {**result, 'answer': rendered_answer(result)}
    checkpoint.update(discussion_focus=saved_focus(result, message),
                      research_intent=current_intent, current=working, revision=checkpoint['revision'] + 1,
                      source_key=source_key(controller), state='discussing')
    checkpoint['revisions'].append({'revision': checkpoint['revision'], 'source_message_id': message['id'],
                                    'answer': result['answer'], 'current': deepcopy(working), 'time': now()})
    state = {**intent_changes, 'problem_checkpoint': checkpoint, 'pending_discussion': None,
             'reasoning_notes': revised_reasoning(store, result.get('reasoning_updates', []), message, checkpoint),
             'status': WAITING_BY_KIND[kind]}
    if kind == 'problem':
        from .problem_revision import current_analysis_state
        state.update(current_analysis_state(store, previous, working, state['reasoning_notes'], message['id']))
    else:
        state['cross_paper_synthesis'] = working.get('cross_paper_synthesis', [])
    state['problem_exploration' if kind == 'direction' else 'problem_model'] = working
    finish_turn(store, result, supplied, model=controller.config['model'],
                reasoning_effort=controller.config['reasoning_effort'], **state)
    from .citations import Citations
    return Citations.from_store(store).text(result['answer'], compact=True)
