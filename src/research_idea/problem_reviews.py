"""Three independent readings and a cross-examination of the same questions."""
from __future__ import annotations

from copy import deepcopy
from typing import NamedTuple

from .judgments import check_assessment, review_focus
from .store import digest
from .model_jobs import group_jobs, inline


class ReviewRole(NamedTuple):
    label: str
    task: str
    upside: str
    challenge: str
    implication: str


REVIEW_ROLES = {
    'review_prior_work': ReviewRole('已有工作', '已有工作回答到哪一步',
                                    '值得弄清的地方', '最强的已有回应', '还剩什么问题'),
    'review_tractability': ReviewRole('证据来源', '关键线索能否取得',
                                     '能从哪里入手', '最可能卡在哪一步', '更可靠的线索'),
    'review_significance': ReviewRole('研究价值', '为什么优先研究这个问题',
                                     '答案会改变什么', '什么时候影响有限', '为什么值得优先追问'),
    'review_alternatives': ReviewRole('竞争解释', '换一种解释，判断还成立吗',
                                     '值得保留的判断', '另一种可能的原因', '两种解释在哪一点上不同'),
}
INDEPENDENT_STAGES = tuple(s for s in REVIEW_ROLES if s != 'review_alternatives')
REVIEW_STAGES = (*INDEPENDENT_STAGES, 'review_alternatives')


def _finding_note(finding):
    return {key: finding[key] for key in ('upside', 'challenge', 'implication', 'assessment', 'sources', 'responds_to')
            if key in finding}


def peer_findings(cards, reviews):
    """Join by case ID, even when the readers returned different orderings.

    The last reader sees arguments with their source limits, not a ranked
    shortlist, a recommendation or another reader's search plan.
    """
    by_id = {stage: {f['opportunity_id']: f for f in reviews[stage]['findings']}
             for stage in INDEPENDENT_STAGES}
    threads = []
    for card in cards:
        opinions = {stage: _finding_note(rows[card['id']]) for stage, rows in by_id.items()}
        threads.append({'opportunity_id': card['id'], 'opinions': opinions,
                        'focus_roles': review_focus(opinions)})
    return threads


def review_handoff(reviews, cases, changes=()):
    """Route each prior opinion once, following explicit revision links only.

    Reading questions have already served their purpose. A split can share one
    old note, a merge can have several, and an unrelated new case has none.
    """
    if not reviews:
        return {}
    original = {f['opportunity_id'] for f in next(iter(reviews.values()))['findings']}
    links = {}
    for change in changes:
        for pid in change['current_ids']:
            links.setdefault(pid, []).extend(change['previous_ids'])
    routes = []
    for case in cases:
        pid = case['id']
        before = [i for i in dict.fromkeys(links.get(pid, [pid])) if i in original]
        routes.append({'current_id': pid, 'previous_ids': before})
    relevant = {pid for route in routes for pid in route['previous_ids']}
    notes = {}
    for stage, review in reviews.items():
        notes[stage] = {
            'findings': [{'opportunity_id': f['opportunity_id'], **_finding_note(f)}
                         for f in review['findings'] if f['opportunity_id'] in relevant],
            'cross_case_insight': review['cross_case_insight'] if relevant == original else '',
        }
    return {'independent_reviews': notes, 'review_routes': routes}


def comparison_cards(cases, contrasts):
    """Project the same research content for each case, without a pitch or rank."""
    cards = []
    for case in cases:
        contrast = contrasts[case['id']]
        cards.append({
            'id': case['id'], 'question': case['question'],
            'prior_work': {'response': case['prior_art_delta'],
                           'scope': contrast['closest_responses'], 'paper_ids': case['closest_work_ids']},
            'hypothesis': {'explanation': case['bottleneck_hypothesis'],
                           'basis': case['basis'], 'evidence_ids': case['evidence_ids']},
            'competing_explanation': {'alternative': contrast['alternative'],
                                      'distinction': contrast['distinction']},
            'what_changes': contrast['what_changes'],
            'entry': contrast['entry'],
        })
    # Stable for replay, independent of the order in which the author proposed them.
    return sorted(cards, key=lambda card: digest([card['question'], card['id']]))


def review_pool(controller, pool, context, analyses, *, session=None):
    """Preserve independent first opinions before testing a shared assumption."""
    from .agent_models import for_stage, model_info

    cases = {a['opportunity']['id']: a['opportunity'] for a in analyses}
    cards = comparison_cards(cases.values(), controller.store.get('problem_contrasts'))
    controller.store.set('problem_review_cards', cards)
    # Keep user scope and real prior results. Omit the author's prose, original
    # seed order and earlier model preferences, including the discussion recap.
    if session:
        from .research_teams import defenses, panel_brainstorm
        from .team_memory import decision_sources
        by_id = {r['opportunity_id']: r for r in defenses(session)}
        shared = decision_sources(context, cards, by_id, pool)
        shared['defenses'] = [by_id[c['id']] for c in cards]
    else:
        shared = {key: context[key] for key in (
            'topic', 'constraints', 'user_notes', 'research_intent', 'research_mode',
            'literature_landscape', 'papers', 'evidence', 'source_understandings', 'search_windows',
        ) if key in context}
        shared['user_objections'] = [n for n in context.get('reasoning_notes', [])
                                     if n.get('kind') == 'user_objection']
    directions = {seed['id']: seed['question'] for seed in pool['problem_seeds']}
    payload = {**shared, 'background_logic': pool['background_logic'],
               'approach_landscape': pool['approach_landscape'],
               'cross_paper_synthesis': pool.get('cross_paper_synthesis', []),
               'original_directions': [{'id': c['id'], 'question': directions[c['id']]} for c in cards],
               'comparison_cards': cards}
    if session:
        panel_brainstorm(controller, session, payload)
        from .roundtable import joint_context, joint_review, panel_context
        if candidate := joint_review(controller, session, payload, context):
            # Compare it just like any other problem. Never allocate a sixth team.
            cases[candidate['id']] = candidate
            cards = comparison_cards(cases.values(), controller.store.get('problem_contrasts'))
            controller.store.set('problem_review_cards', cards)
            payload.update(comparison_cards=cards, joint_idea=joint_context(session))
    model_choices = {}

    def save(reviews, stage, cached):
        model_choices[stage] = model_info(for_stage(controller.config, stage))
        controller.store.set_many({'problem_reviews': reviews, 'problem_review_models': model_choices})
        controller.activity(stage, reviews[stage], cached)

    return conduct_reviews(controller, payload, save, '总课题组' if session else '选题复核',
                           panel_context(session) if session else None)


def conduct_reviews(controller, payload, save, prefix, panel_insight=None):
    return inline(review_steps(controller, payload, save, prefix, panel_insight))


def review_steps(controller, payload, save, prefix, panel_insight=None):
    """Use the same four perspectives locally and centrally, with distinct journals."""
    from .controller import check_references
    from .problem_discovery import source_basis

    cards = payload['comparison_cards']
    cases = {card['id']: card for card in cards}
    papers = {p['id']: p for p in payload['papers']}
    evidence = {e['id']: e for e in payload['evidence']}
    notes = {n['paper_id']: n['basis']
             for n in payload.get('literature_landscape', {}).get('paper_notes', [])}

    def check(value):
        ids = [f['opportunity_id'] for f in value['findings']]
        if len(ids) != len(cases) or set(ids) != cases.keys():
            raise ValueError('Review each provided problem ID exactly once')
        check_references(value, evidence, papers)
        for finding in value['findings']:
            if not all(finding[key].strip() for key in ('upside', 'challenge', 'implication')):
                raise ValueError('Describe the argument, its strongest challenge and what this changes')
            check_assessment(finding['assessment'])
            for source in finding['sources']:
                source_basis(source, papers, evidence, notes)

    reviews = {}
    def review(controller, stage):
        index = REVIEW_STAGES.index(stage) + 1
        # The first three reviewers cannot see the other opinions. The fourth
        # tests their assumptions against the independent cross-group insight.
        task_data = payload
        if stage == 'review_alternatives':
            task_data = {**payload, 'peer_findings': peer_findings(cards, reviews)}
            if panel_insight:
                task_data['panel_insight'] = panel_insight
        controller.progress(f'[analysis] {prefix} {index}/{len(REVIEW_STAGES)} · {REVIEW_ROLES[stage].task}')
        before = controller.store.get('calls_used', 0)
        result = deepcopy((yield from controller.task_steps(stage, task_data, check, publish=False)))
        for finding in result['findings']:
            finding['question'] = cases[finding['opportunity_id']]['question']
            for source in finding['sources']:
                source['basis'] = source_basis(source, papers, evidence, notes)
                if source['basis'] == 'lead':
                    source['relation'] = 'lead'
        reviews[stage] = result
        save({s: reviews[s] for s in REVIEW_STAGES if s in reviews}, stage,
             controller.store.get('calls_used', 0) == before)

    if controller.active_group:
        # The outer job already occupies one slot. Never multiply the pool.
        for stage in INDEPENDENT_STAGES:
            yield from review(controller, stage)
    else:
        group_jobs(controller, INDEPENDENT_STAGES, review)
    yield from review(controller, 'review_alternatives')
    return {s: reviews[s] for s in REVIEW_STAGES}


def reviewed_analysis(analysis, reviews):
    """Use only this question's objections to guide its limited reading slots."""
    if not reviews:
        return analysis
    pid = analysis['opportunity']['id']
    findings = {stage: next(f for f in review['findings'] if f['opportunity_id'] == pid)
                for stage, review in reviews.items()}
    return {**analysis, 'independent_reviews': findings, 'focus_roles': review_focus(findings)}
