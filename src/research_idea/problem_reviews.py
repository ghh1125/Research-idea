"""Two isolated readings of an entire question pool before source acquisition."""
from __future__ import annotations

from copy import deepcopy
from .store import digest


REVIEW_STAGES = ('review_prior_work', 'review_tractability')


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


def review_pool(controller, pool, context, analyses):
    """Reviewers share the source snapshot, never each other's conclusions."""
    from .controller import check_references
    from .problem_discovery import source_basis

    cases = {a['opportunity']['id']: a['opportunity'] for a in analyses}
    papers = {p['id']: p for p in context['papers']}
    evidence = {e['id']: e for e in context['evidence']}
    notes = {n['paper_id']: n['basis']
             for n in context.get('literature_landscape', {}).get('paper_notes', [])}
    cards = comparison_cards(cases.values(), controller.store.get('problem_contrasts'))
    controller.store.set('problem_review_cards', cards)
    # Keep user scope and real prior results. Omit the author's prose, original
    # seed order and earlier model preferences, including the discussion recap.
    shared = {key: context[key] for key in (
        'topic', 'constraints', 'user_notes', 'research_intent', 'research_mode',
        'literature_landscape', 'papers', 'evidence', 'source_understandings', 'search_windows',
    ) if key in context}
    shared['user_objections'] = [n for n in context.get('reasoning_notes', [])
                                 if n.get('kind') == 'user_objection']
    payload = {**shared, 'background_logic': pool['background_logic'],
               'approach_landscape': pool['approach_landscape'],
               'cross_paper_synthesis': pool.get('cross_paper_synthesis', []),
               'comparison_cards': cards}

    def check(value):
        ids = [f['opportunity_id'] for f in value['findings']]
        if len(ids) != len(cases) or set(ids) != cases.keys():
            raise ValueError('Review each provided problem ID exactly once')
        check_references(value, evidence, papers)
        for finding in value['findings']:
            for source in finding['sources']:
                source_basis(source, papers, evidence, notes)

    reviews = {}
    for stage in REVIEW_STAGES:
        # Controller.task caches each complete response separately, including
        # when the second call or later reading is interrupted.
        before = controller.store.get('calls_used', 0)
        result = deepcopy(controller.task(stage, payload, check, publish=False))
        for finding in result['findings']:
            finding['question'] = cases[finding['opportunity_id']]['question']
            for source in finding['sources']:
                source['basis'] = source_basis(source, papers, evidence, notes)
                if source['basis'] == 'lead':
                    source['relation'] = 'lead'
        reviews[stage] = result
        controller.store.set('problem_reviews', reviews)
        controller.activity(stage, result, controller.store.get('calls_used', 0) == before)
    return reviews


def reviewed_analysis(analysis, reviews):
    """Use only this question's objections to guide its limited reading slots."""
    if not reviews:
        return analysis
    pid = analysis['opportunity']['id']
    findings = {stage: next(f for f in review['findings'] if f['opportunity_id'] == pid)
                for stage, review in reviews.items()}
    return {**analysis, 'independent_reviews': findings}
