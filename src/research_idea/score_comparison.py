"""Optional, blind prioritization of the original, pre-defense group claims."""
from __future__ import annotations

from .agent_models import for_stage, model_info, model_key, model_label
from .store import digest, now
from .team_memory import team_sources

_ARGUMENT_FIELDS = ('question', 'derivation', 'why_it_matters', 'prior_art_delta',
                    'research_need', 'closest_work_ids', 'evidence_ids')


def score_cases(store):
    """Use an allowlist. A later defense, mark or committee vote must never enter."""
    session = store.get('group_session') or {}
    teams = session.get('teams') or {}
    if store.get('status') != 'completed' or session.get('phase') != 'complete' or len(teams) < 2:
        return {}
    cases = {}
    for team in teams.values():
        revision = team.get('revision') or {}
        case = revision.get('opportunity') or {}
        number = team.get('number')
        # Older, partial archives can still be read. Do not silently compare
        # only the surviving subset or hide the report behind a missing field.
        if (not number or number in cases or not all(k in case for k in _ARGUMENT_FIELDS)
                or not all(revision.get(k) for k in ('grounding', 'claim', 'contrast'))):
            return {}
        cases[number] = {
            **{k: case[k] for k in _ARGUMENT_FIELDS},
            **{k: revision[k] for k in ('claim', 'grounding', 'contrast')}}
    return cases


def comparison_input(cases, context):
    # Stable content order for caching, independent of team number and speaking order.
    order = sorted(cases, key=lambda n: digest(cases[n]))
    numbers = {f'c{i}': n for i, n in enumerate(order, 1)}
    rows = [dict(case_id=key, **cases[n]) for key, n in numbers.items()]
    material = team_sources(context, rows, focus=context.get('topic', ''), budget=12000)
    return {**material, 'cases': rows}, numbers


def evaluate_comparison(controller, payload):
    from .controller import check_references
    from .research_teams import _require_coverage
    ids = {case['case_id'] for case in payload['cases']}

    def check(result):
        check_references(result, {e['id'] for e in payload['evidence']}, {p['id'] for p in payload['papers']})
        _require_coverage(result['findings'], 'case_id', ids, ('gain', 'risk'))
        choices = result['priority_ids']
        if (not choices or len(choices) != len(set(choices)) or not set(choices) <= ids
                or result['upside_id'] not in ids):
            raise ValueError('Choose one or more distinct priority_ids and one upside_id from the listed cases')
        if not all(result[k].strip() for k in ('reason', 'switch_if', 'upside_reason')):
            raise ValueError('Explain the tradeoff, the evidence that would change it and the highest upside')

    return controller.task('compare_ideas', payload, check, publish=False)


def current_comparison(store, config=None, *, cases=None):
    from .prompts import stage_version
    record = store.get('group_comparison')
    if not record:
        return None
    if cases is None:
        cases = score_cases(store)
    if not cases or record['claims_key'] != digest(cases):
        return None
    if config is not None and (
            record['rubric_version'] != stage_version('compare_ideas')
            or record['model_key'] != model_key(for_stage(config, 'compare_ideas'))):
        return None
    return record


def compare_groups(controller):
    """Keep advisory priorities separate from the hearing, the brief and its grade."""
    from .prompts import stage_version
    store = controller.store
    cases = score_cases(store)
    work = store.get('problem_development') or {}
    context = work.get('revision_context') or work.get('context')
    if not cases or not context:
        raise ValueError('需要至少两组已完成的原案和当时的文献记录才能比较。')
    existing = current_comparison(store, controller.config, cases=cases)
    if existing:
        return existing
    payload, numbers = comparison_input(cases, context)
    result = evaluate_comparison(controller, payload)
    cfg = for_stage(controller.config, 'compare_ideas')
    record = dict(claims_key=digest(cases), created_at=now(), model_choice=model_info(cfg),
                  model_key=model_key(cfg), rubric_version=stage_version('compare_ideas'),
                  numbers=numbers, questions={key: cases[n]['question'] for key, n in numbers.items()},
                  result=result)
    if old := store.get('group_comparison'):
        store.event('group_comparison_archived', old)
    store.set('group_comparison', record)
    return record


def comparison_view(record, citations):
    """Join anonymous IDs back to their questions only after the review."""
    result, numbers = record['result'], record['numbers']

    def render(text):
        return citations.text(text, compact=True)

    view = {k: render(result[k]) for k in ('reason', 'switch_if', 'upside_reason')}
    view.update(model=model_label(record['model_choice']), findings=[],
                priority='、'.join(f"第 {n} 组" for n in sorted(numbers[k] for k in result['priority_ids'])),
                upside=f"第 {numbers[result['upside_id']]} 组")
    for row in sorted(result['findings'], key=lambda item: numbers[item['case_id']]):
        key = row['case_id']
        by_paper = {}
        for eid in row['evidence_ids']:
            if ev := citations.evidence.get(eid):
                by_paper.setdefault(ev['paper_id'], {})[citations.location(ev)] = None
        sources = [citations.paper(pid) + ' · ' + '、'.join(locations) for pid, locations in by_paper.items()]
        view['findings'].append(dict(number=numbers[key], question=render(record['questions'][key]),
                                     gain=render(row['gain']), risk=render(row['risk']), sources=sources))
    return view


def comparison_markdown(record, citations):
    view = comparison_view(record, citations)
    lines = ['**各组原案对照 · 答辩前**', '评分模型 · ' + view['model'],
             f"**优先追问 · {view['priority']}**  " + view['reason'],
             f"**如果成立，影响最大 · {view['upside']}**  " + view['upside_reason'],
             '**什么会改变选择**  ' + view['switch_if']]
    for row in view['findings']:
        lines.extend([f"**第 {row['number']} 组 · {row['question']}**  " + row['gain'], '**风险**  ' + row['risk']])
        if row['sources']:
            lines.append('**依据**  ' + '\n\n'.join(row['sources']))
    return '\n\n'.join(lines)
