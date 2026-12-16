"""One optional joint question, rooted in an actual exchange between two leads."""
from __future__ import annotations

from .problem_discovery import _check_analysis, grounded_contrast
from .team_memory import team_sources
from .model_jobs import group_jobs


def exchange_for(answers, seed):
    source, target = seed['from_id'], seed['target_id']
    answer = next((r for r in answers if r['opportunity_id'] == target), {})
    question = next((q for q in answer.get('questions', []) if q['from_id'] == source), None)
    reply = next((r for r in answer.get('replies', []) if r['from_id'] == source), None)
    if source == target or not question or not reply or question['target_id'] != target:
        raise ValueError('Use the original author and respondent of a real roundtable exchange')
    return {'question': question, 'response': reply}


def check_seed(value, answers):
    seeds = value.get('joint_seed', [])
    if len(seeds) > 1:
        raise ValueError('Pursue at most one new joint question')
    for seed in seeds:
        exchange_for(answers, seed)
        if not all(seed[key].strip() for key in ('question', 'interaction', 'prediction')):
            raise ValueError('Explain what becomes predictable only when the questions are linked')


def joint_review(controller, session, payload, context):
    """Both authors edit the same provisional idea independently. No extra team."""
    from .research_teams import _assigned, _check_focus

    panel = session['panel_insight']
    if not panel.get('joint_seed'):
        if len(session['teams']) > 1:
            session['joint'] = {'state': 'separate', 'reason': panel['connecting_insight']}
        return None
    seed = panel['joint_seed'][0]
    members = [seed['from_id'], seed['target_id']]
    exchange = exchange_for(payload['defenses'], seed)
    leads = {}
    joint = session['joint'] = {'state': 'developing', 'member_ids': members, 'seed': seed,
                                'exchange': exchange, 'contributions': leads}
    session['phase'] = 'joint'
    store = controller.store
    store.set('group_session', session)
    answers = [{k: row[k] for k in ('opportunity_id', 'final_claim', 'revision', 'remaining_assumption',
                                    'evidence_ids')} for row in payload['defenses']
               if row['opportunity_id'] in members]
    cards = [c for c in payload['comparison_cards'] if c['id'] in members]
    # Use the very same evidence pool as the reviewers. Keep quotes attached to
    # both parent claims and the actual challenge even if other passages are cut.
    data = team_sources({**context, 'evidence': payload['evidence']}, seed, exchange, answers,
                        cards, focus=seed['question'], budget=12000)
    data.update(joint_seed=seed, exchange=exchange, parent_claims=answers, parent_cards=cards)
    def contribute(controller, pid):
        def check(value):
            _check_focus(value, pid, data, ('contribution', 'revision', 'counterexample', 'signal'))

        with _assigned(controller, session['teams'][pid]['number'], '共同构思 · 独立提出修改和反例'):
            leads[pid] = yield from controller.task_steps('group_contribution', {**data, 'opportunity_id': pid}, check)
            store.set('group_session', session)

    group_jobs(controller, members, contribute)
    joint['contributions'] = {pid: leads[pid] for pid in members}
    cid = 'joint'
    while cid in session['teams']:
        cid += '_new'
    data.update(candidate_id=cid, contributions=[leads[pid] for pid in members],
                discovery_plan={'research_routes': context.get('discovery_plan', {}).get('research_routes', [])})

    def check_synthesis(result):
        if not result['reason'].strip() or len(result['candidates']) > 1:
            raise ValueError('Explain why to advance one new idea or retain the original questions')
        for item in result['candidates']:
            _check_analysis(item, {'id': cid}, data)
            entry = item['contrast']['entry']
            if item['opportunity']['basis'] != 'research_hypothesis':
                raise ValueError('The proposed connection is a hypothesis, not a reported result')
            if not (item['gain'].strip() and item['prediction'].strip() and all(entry[k].strip()
                    for k in ('signal', 'access', 'why_informative', 'fragile_assumption'))):
                raise ValueError('Describe the new prediction and an accessible way to tell the accounts apart')

    controller.progress('[analysis] 圆桌共同构思 · 比较两组的修改，看新解释能否经得住反例')
    result = controller.task('panel_synthesis', data, check_synthesis)
    joint['reason'] = result['reason']
    session['phase'] = 'panel'
    if not result['candidates']:
        joint['state'] = 'withdrawn'
        store.set('group_session', session)
        return None
    item = result['candidates'][0]
    joint.update(state='reviewing', candidate=item)
    store.set_many({'group_session': session, 'problem_contrasts': {
        **store.get('problem_contrasts'), cid: grounded_contrast(item['contrast'], data)}})
    return item['opportunity']


def panel_context(session):
    """Keep the audit record intact without promoting a withdrawn pitch."""
    insight = session.get('panel_insight') or {}
    joint = session.get('joint') or {}
    if joint.get('state') != 'withdrawn':
        return insight
    return {**{k: v for k, v in insight.items() if k != 'joint_seed'},
            'withdrawal_reason': joint['reason']}


def joint_context(session):
    joint = session.get('joint') or {}
    item = joint.get('candidate')
    if not item:
        return {}
    return {'id': item['opportunity']['id'], 'member_ids': joint['member_ids'],
            'gain': item['gain'], 'prediction': item['prediction'],
            'revision': joint['reason'], 'contributions': list(joint['contributions'].values())}


def check_decision(value, joint, teams):
    if not joint:
        return
    comparison = value['joint_comparison']
    if comparison['strongest_original_id'] not in teams or not all(t.strip() for t in comparison.values()):
        raise ValueError('Compare the joint hypothesis with the strongest original group, including its limitation')
    chosen = [row['opportunity_id'] for row in value['selected_problems']]
    forms = value.get('formulation', [])
    if len(chosen) != 1 or any(f['strategy'] != 'select' or f['member_ids'] != chosen for f in forms):
        raise ValueError('Select one reviewed candidate consistently in selected_problems and formulation')


def record_decision(controller, session, problem):
    joint = joint_context(session)
    if joint:
        winner = problem['selected_problems'][0]['opportunity_id']
        state = 'adopted' if winner == joint['id'] else 'retained'
        session['joint'].update(state=state, chosen_id=winner, comparison=problem['joint_comparison'])
        problem['joint_idea'] = joint
        label = '优先共同构思' if state == 'adopted' else '保留原题'
        controller.progress('[concept] 圆桌取舍 · ' + label + ' · ' + problem['joint_comparison']['reason'])
    session['phase'] = 'complete'
    controller.store.set_many({'group_session': session, 'problem_model': problem})
