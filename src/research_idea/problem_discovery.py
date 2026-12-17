"""Explore a problem pool, develop each case, then hand all cases to selection.

These are reasoning tasks, not scientific acceptance tests. The controller only
checks identity, provenance and handoff completeness; no scores or vetoes.
"""
from __future__ import annotations

from copy import deepcopy
from .store import digest
from .agent_models import MAX_GROUPS, grouped
from .problem_reviews import REVIEW_STAGES, review_handoff, review_pool, reviewed_analysis


def source_basis(response, papers, evidence, notes):
    """Limit a paper comparison to what was actually supplied for this source."""
    pid = response['paper_id']
    quotes = [evidence[eid] for eid in response['evidence_ids']]
    if any(e['paper_id'] != pid for e in quotes):
        raise ValueError('A closest response must cite evidence from that paper')
    if quotes and all(e.get('source_kind') == 'full_text' for e in quotes):
        return 'full_text'
    if any(e.get('source_kind') == 'notes' for e in quotes):
        return 'notes'
    if (papers[pid].get('abstract') or notes.get(pid) == 'abstract'
            or any(e.get('source_kind') == 'abstract' for e in quotes)):
        return 'abstract'
    return 'lead'


def grounded_contrast(contrast, context):
    """Annotate the reach of each prior response from sources, not model confidence."""
    result = deepcopy(contrast)
    papers = {p['id']: p for p in context['papers']}
    evidence = {e['id']: e for e in context['evidence']}
    notes = {n['paper_id']: n['basis']
             for n in context.get('literature_landscape', {}).get('paper_notes', [])}
    for response in result['closest_responses']:
        basis = source_basis(response, papers, evidence, notes)
        if basis == 'lead':
            # A bibliographic lead can guide acquisition, never establish coverage.
            response['scope'] = ''
        response['basis'] = basis
    return result


def _check_analysis(value, seed, context):
    from .controller import check_references
    check_references(value, {e['id'] for e in context['evidence']},
                     {p['id'] for p in context['papers']})
    grounded = grounded_contrast(value['contrast'], context)
    for raw, response in zip(value['contrast']['closest_responses'], grounded['closest_responses']):
        raw['scope'] = response['scope']
    case = value['opportunity']
    if case['id'] != seed['id']:
        raise ValueError('Develop the assigned problem ID')
    routes = {r['id'] for r in context.get('discovery_plan', {}).get('research_routes', [])}
    if not set(case['research_route_ids']) <= routes:
        raise ValueError('Use supplied research routes')
    if any(not case[key].strip() for key in (
            'question', 'derivation', 'bottleneck_hypothesis', 'why_it_matters',
            'prior_art_delta', 'research_need')):
        raise ValueError('Explain the problem, its consequences, existing responses and motivation')
    if case['basis'] == 'source_observation' and not case['evidence_ids']:
        raise ValueError('Source observations must cite supplied evidence')


def reconsider_after_reading(controller, pool, context, work, analyses, reviews=None):
    """Revise affected arguments once; preserve the other analyses unchanged."""
    if not any(entry and entry.get('readings') for entry in work):
        return pool, analyses
    from .controller import check_references
    previous = {seed['id']: seed for seed in pool['problem_seeds']}
    original = {item['opportunity']['id']: item for item in analyses}
    def check(value):
        revised = value['pool']
        current = {seed['id']: seed for seed in revised['problem_seeds']}
        if not current or len(current) != len(revised['problem_seeds']) or len(current) > MAX_GROUPS:
            raise ValueError('Keep one to five distinct research directions')
        check_references(value, {e['id'] for e in context['evidence']}, {p['id'] for p in context['papers']})
        routes = {r['id'] for r in context.get('discovery_plan', {}).get('research_routes', [])}
        for seed in revised['problem_seeds']:
            if not set(seed['research_route_ids']) <= routes:
                raise ValueError('Use supplied research routes')
        changed_before, changed_after = set(), set()
        for change in value['changes']:
            if not set(change['previous_ids']) <= previous.keys() or not set(change['current_ids']) <= current.keys():
                raise ValueError('Revision links must name the before and after directions')
            if not change['reason'].strip():
                raise ValueError('Explain why the reading changes the argument')
            changed_before.update(change['previous_ids'])
            changed_after.update(change['current_ids'])
        updates = value['case_updates']
        update_ids = {item['opportunity']['id'] for item in updates}
        if len(updates) != len(update_ids) or not update_ids <= current.keys():
            raise ValueError('Update each affected current problem at most once')
        required = {pid for pid, seed in current.items() if previous.get(pid) != seed}
        if not required <= update_ids or not changed_after <= update_ids:
            raise ValueError('Changed directions need complete updated analyses')
        if not update_ids <= changed_after or not previous.keys() - current.keys() <= changed_before:
            raise ValueError('Record the reasons for updated or removed problems')
        for item in updates:
            _check_analysis(item, current[item['opportunity']['id']], context)
    controller.progress('[analysis] 把新读到的材料带回构思：保留、重述或更换问题方向。')
    from .source_understanding import reading_result_view
    result = controller.task('reconsider_problems', {**context, 'previous_pool': pool,
        **review_handoff(reviews, [a['opportunity'] for a in analyses]),
        'problem_analyses': analyses,
        'reading_results': [reading_result_view(item) for item in work]}, check)
    updated = {item['opportunity']['id']: item for item in result['case_updates']}
    final = [deepcopy(updated.get(seed['id'], original.get(seed['id'])))
             for seed in result['pool']['problem_seeds']]
    record = {'before': deepcopy(pool), 'after': deepcopy(result['pool']), 'changes': result['changes'],
              'analyses_before': deepcopy(analyses), 'analyses_after': deepcopy(final)}
    journal = controller.store.get('problem_reconsiderations', {})
    journal[digest(record)] = record
    controller.store.set_many({'problem_reconsiderations': journal, 'problem_exploration': result['pool'],
                               'current_problem_changes': result['changes']})
    return result['pool'], final


def selection_focus(pool, cases, contrasts, intent, topic):
    """Keep the current direction next to the evidence we can actually obtain.

    A deeper analysis can recast a seed as a question about its observable
    proxy. Preserve the direction from before that rewrite. A new direction
    from reconsideration takes precedence over its superseded predecessor.
    """
    directions = {s['id']: s['question'] for s in pool['problem_seeds']}
    return {
        'goal': (intent or {}).get('goal') or topic,
        'directions': [
            {'id': case['id'], 'question': directions.get(case['id'], case['question']),
             'signal': contrasts.get(case['id'], {}).get('entry', {}).get('signal', '')}
            for case in cases],
    }


def argument_handoff(problem):
    """Carry the selected causal argument into writing, in explanatory order.

    These are starting arguments, not frozen scientific conclusions. New source
    details can change them; an implementation difficulty is not a substitute
    for the research need that motivated the selected problem.
    """
    cases = {case['id']: case for case in problem.get('opportunities', [])}
    comparisons = {c['opportunity_id']: c for c in problem.get('problem_comparisons', [])}
    forms = {f['opportunity']['id']: f for f in problem.get('formulation', [])}
    contrasts = problem.get('problem_contrasts', {})
    explanations = problem.get('explanation_comparisons', {})
    arguments = []
    for choice in problem.get('selected_problems', []):
        case = cases[choice['opportunity_id']]
        # A synthesis/reframe has its own ID. Keep its source arguments separate
        # so an explanation for one member is not attributed to the whole claim.
        members = forms.get(case['id'], {}).get('member_ids', [case['id']])
        joint = problem.get('joint_idea', {})
        is_joint = case['id'] == joint.get('id')
        if is_joint:
            members = joint['member_ids']
        entry = (forms.get(case['id'], {}).get('entry')
                 or contrasts.get(case['id'], {}).get('entry'))
        arguments.append({
            'opportunity_id': case['id'],
            'user_goal': problem.get('research_frame', {}).get('user_goal', ''),
            'question': case['question'],
            'research_intent': deepcopy(problem.get('research_intent')),
            'formulation': deepcopy(problem.get('formulation', [])),
            'steps': [{'role': role, 'text': case[field]} for role, field in (
                ('existing_response', 'prior_art_delta'),
                ('causal_insight', 'bottleneck_hypothesis'),
                ('derivation', 'derivation'),
                ('goal_impact', 'why_it_matters'),
                ('research_need', 'research_need')) if case.get(field)],
            'selection_reason': choice['selection_reason'],
            'evidence_ids': list(case.get('evidence_ids', [])),
            'closest_work_ids': list(case.get('closest_work_ids', [])),
            'explanations': deepcopy(explanations.get(case['id'], [])),
            'contrast': deepcopy(contrasts.get(case['id'])),
            'entry': deepcopy(entry),
            'outcome': deepcopy(forms.get(case['id'], {}).get('outcome')),
            'comparison': deepcopy(comparisons.get(case['id'])),
            **({'defended_claims': [deepcopy(problem['defenses'][mid]) for mid in members
                                    if mid in problem['defenses']]} if problem.get('defenses') else {}),
            **({'joint_idea': deepcopy(joint)} if is_joint else {}),
            'member_arguments': [
                {'id': mid, 'question': cases[mid]['question'],
                 'contrast': deepcopy(contrasts.get(mid)), 'comparison': deepcopy(comparisons.get(mid)),
                 'explanations': deepcopy(explanations.get(mid, []))}
                for mid in members if mid != case['id'] and mid in cases],
            'cross_paper_synthesis': deepcopy(problem.get('cross_paper_synthesis', [])),
        })
    return arguments


def explore_problem_pool(controller, context, check_refs):
    routes = {item['id'] for item in context.get('discovery_plan', {}).get('research_routes', [])}

    def check_pool(value):
        check_refs(value)
        seeds = value['problem_seeds']
        if len(seeds) > MAX_GROUPS or (not seeds and controller.config.get('multi_agent')) or len({s['id'] for s in seeds}) != len(seeds):
            raise ValueError('Use one to five directions with unique problem IDs')
        if not value['background_logic'].strip():
            raise ValueError('Connect the background goal and existing progress')
        for seed in seeds:
            if any(not seed[key].strip() for key in ('id', 'question', 'entry_reason')):
                raise ValueError('Describe each problem and its connection to the goal')
            if not set(seed['research_route_ids']) <= routes:
                raise ValueError('Use supplied research route IDs')
        for approach in value['approach_landscape']:
            if any(not approach[key].strip() for key in ('name', 'principle', 'achieved_progress')):
                raise ValueError('Explain the main approaches and their achieved progress')

    if controller.config.get('multi_agent'):
        from .research_teams import brainstorm
        pool = brainstorm(controller, context, check_pool)
    else:
        pool = controller.task('explore_problems', context, check_pool)
        controller.store.set('brainstorm', {})
    controller.store.set_many({'problem_exploration': pool,
                              'cross_paper_synthesis': pool.get('cross_paper_synthesis', [])})
    return pool


def _development_work(controller, pool, context):
    """Freeze starting material across source acquisition and interrupted runs."""
    from .discussion_sources import _reading_scope
    from .prompts import stage_version
    store = controller.store
    checkpoint = store.get('problem_checkpoint') or {}
    key = digest(['groups-v2' if grouped(controller.config) else 'argument-first-v1',
        pool, _reading_scope(controller),
        (store.get('question_cycle') or {}).get('created_at'),
        [checkpoint.get(k) for k in ('checkpoint_id', 'revision', 'confirmed_revision')],
        [context.get(k) for k in ('topic', 'user_notes', 'constraints', 'reasoning_notes')],
        [stage_version(stage) for stage in ('deepen_problem', 'plan_problem_reading', 'reconsider_problems')],
        [stage_version(stage) for stage in REVIEW_STAGES] if controller.config.get('multi_agent') else [],
        getattr(controller, 'skill_key', ''),
        {k: controller.config.get(k) for k in ('backend', 'model', 'reasoning_effort', 'api_provider',
                                             'base_url', 'codex_bin', 'codex_profile')}])
    saved = store.get('problem_development') or {}
    if saved.get('key') != key:
        saved = {'key': key, 'context': deepcopy(context), 'initial': {}, 'readings': {}}
        store.set('problem_development', saved)
    return saved


def _publish_analyses(controller, pool, analyses, context, initial=None):
    initial = initial or {}
    seeds = {s['id']: s for s in pool['problem_seeds']}
    revisions = {}
    for item in analyses:
        case = item['opportunity']
        record = {'before': deepcopy(seeds[case['id']]), 'after': deepcopy(case),
                  'reason': item.get('revision_reason', '')}
        if case['id'] in initial and initial[case['id']] != item:
            record['initial_analysis'] = deepcopy(initial[case['id']])
        revisions[case['id']] = record
    controller.store.set_many({
        'problem_cases': [item['opportunity'] for item in analyses],
        'problem_response_analyses': {i['opportunity']['id']: i['response_analysis'] for i in analyses},
        'problem_explanations': {i['opportunity']['id']: i.get('explanation_comparison', []) for i in analyses},
        'problem_contrasts': {i['opportunity']['id']: grounded_contrast(i['contrast'], context)
                              for i in analyses},
        'problem_argument_revisions': revisions,
        'cross_paper_synthesis': pool.get('cross_paper_synthesis', []),
    })


def develop_problem_pool(controller, context, check_refs, pool=None):
    supplied_pool = pool is not None
    pool = pool or explore_problem_pool(controller, context, check_refs)
    work = _development_work(controller, pool, context) if supplied_pool else None
    context = work['context'] if work else context
    if not grouped(controller.config) and controller.store.get('group_session'):
        # A legacy project may have stopped halfway through a group discussion.
        from .team_memory import archive_discussion
        archive_discussion(controller.store, controller.store.get('question_cycle') or {})
    controller.store.set_many({'problem_reviews': {}, 'problem_review_models': {},
                               'problem_review_cards': [], 'current_problem_changes': [], 'group_session': {}})
    if grouped(controller.config):
        from .research_teams import develop_groups
        return develop_groups(controller, pool, context, work)
    analyses = []
    from .research_teams import seed_insights
    # Give every candidate the same source snapshot before planning more reading.
    for index, seed in enumerate(pool['problem_seeds'], 1):
        result = work['initial'].get(seed['id']) if work else None
        if result is None:
            controller.progress(f"[analysis] 深入问题 {index}/{len(pool['problem_seeds'])} · {seed['question']}")
            result = controller.task('deepen_problem', {
                **context, **seed_insights(controller.store, seed), 'background_logic': pool['background_logic'],
                'cross_paper_synthesis': pool.get('cross_paper_synthesis', []),
                'approach_landscape': pool['approach_landscape'], 'problem_seed': deepcopy(seed),
                'related_problem_seeds': deepcopy(pool['problem_seeds']),
            }, lambda value: _check_analysis(value, seed, context))
            if work is not None:
                work['initial'][seed['id']] = deepcopy(result)
                controller.store.set('problem_development', work)
        analyses.append(result)
        _publish_analyses(controller, pool, analyses, context)
    reviews = review_pool(controller, pool, context, analyses) if controller.config.get('multi_agent') else {}
    if work is not None:
        from .discussion_sources import investigate_problem
        for seed, analysis in zip(pool['problem_seeds'], analyses):
            pid = seed['id']
            argument = reviewed_analysis(analysis, reviews)
            # A changed reviewer may redirect this question's reading on resume.
            # Keep the original cases and unaffected reading decisions intact.
            inputs = work.setdefault('reading_inputs', {})
            key = digest(argument)
            if pid not in work['readings'] or inputs.get(pid, None if reviews else key) != key:
                work['readings'][pid] = investigate_problem(controller, seed, analysis=argument)
                inputs[pid] = key
                work.pop('revision_context', None)
                controller.store.set('problem_development', work)
        readings = [work['readings'][seed['id']] for seed in pool['problem_seeds']]
        if any(entry and entry.get('readings') for entry in readings):
            if 'revision_context' not in work:
                work['revision_context'] = controller.ideation_context()
                controller.store.set('problem_development', work)
            pool, analyses = reconsider_after_reading(controller, pool, work['revision_context'],
                                                      readings, analyses, reviews)
        _publish_analyses(controller, pool, analyses, work.get('revision_context', context), work['initial'])
    return pool, [item['opportunity'] for item in analyses]
