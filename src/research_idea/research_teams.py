"""Independent ideation, topic-specific work and a single shared oral defense.

Each contribution is a separately cached model task. The controller owns
identity, citation scope and the speaking order. Only evidence is shared before
the exchange. Distinct roles may use the same model.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy

from .agent_models import GROUP_ROSTER, MAX_GROUPS, OPENING_ROLES, ROLE_LABELS, for_stage, grouped, model_info
from .store import digest
from .model_jobs import group_jobs
from .team_memory import direction_origin, opening_findings, team_sources


def _references(value, context):
    from .controller import check_references
    check_references(value, {r['id'] for r in context['evidence']},
                     {r['id'] for r in context['papers']})


def _material(context):
    """Keep the user's actual corrections, never hand a second author a draft or a vote."""
    material = {key: context[key] for key in (
        'topic', 'constraints', 'user_notes', 'research_intent', 'research_mode',
        'literature_landscape', 'discovery_plan', 'papers', 'evidence',
        'source_understandings', 'paper_cards', 'paper_claim_audits', 'search_windows',
        'discovery_coverage', 'quote_gaps', 'retrieval_gaps') if key in context}
    material['reasoning_notes'] = [n for n in context.get('reasoning_notes', [])
                                   if n.get('kind') == 'user_objection']
    return material


def evidence_first(shared, synthesis=()):
    """Allocate complementary sources without disclosing any other author's reasoning."""
    data = {k: deepcopy(shared[k]) for k in (
        'topic', 'constraints', 'user_notes', 'research_intent', 'research_mode',
        'reasoning_notes', 'papers', 'evidence', 'search_windows') if k in shared}
    data['paper_notes'] = [{k: v for k, v in note.items()
                            if k not in ('connection', 'reading_question', 'relevance')}
                           for note in shared.get('literature_landscape', {}).get('paper_notes', [])]
    data['available_route_ids'] = [r['id'] for r in shared.get('discovery_plan', {}).get('research_routes', [])]
    # Retain the same source pool and exact quotes. Put one result per paper
    # first, so one long paper or a cluster of author claims cannot set the agenda.
    buckets = {}
    priority = {'reported_result': 0, 'limitation': 1, 'author_claim': 2}
    for item in sorted(data['evidence'], key=lambda row: priority.get(row.get('kind'), 3)):
        buckets.setdefault(item['paper_id'], []).append(item)
    data['evidence'] = [rows[i] for i in range(max(map(len, buckets.values()), default=0))
                        for rows in buckets.values() if i < len(rows)]
    # Only source identifiers cross this boundary. Keep even the closest works
    # in view: withholding them would manufacture novelty. A result we can
    # probe under other conditions beats a title merely absent from the draft.
    cited = {pid for row in synthesis for pid in row.get('paper_ids', [])}
    used = {eid for row in synthesis for eid in row.get('evidence_ids', [])}
    cited.update(e['paper_id'] for e in data['evidence'] if e['id'] in used)
    candidates = [e for e in data['evidence'] if e.get('kind') in {'reported_result', 'limitation'}]
    picks = ([e for e in candidates if e['paper_id'] not in cited]
             or [e for e in candidates if e['id'] not in used] or candidates)
    anchors = {}
    for e in picks:
        anchors.setdefault(e['paper_id'], e['id'])
    data['starting_points'] = list(anchors.values())[:5]
    data['starting_papers'] = list(anchors)[:5] or [
        n['paper_id'] for n in data['paper_notes']
        if n.get('basis') == 'abstract' and n['paper_id'] not in cited][:5]
    return data


def _require_coverage(rows, field, ids, fields):
    if len(rows) != len(ids) or {row[field] for row in rows} != set(ids):
        raise ValueError('Return one response per ' + field + ': ' + ', '.join(sorted(ids)))
    if not all(row[k].strip() for row in rows for k in fields):
        raise ValueError('Explain each of these points: ' + ', '.join(fields))


def _opening_board(controller, shared, proposals, authors, models, source_links=()):
    """Five reads of the entire anonymized slate. Cost does not grow per proposal."""
    board = {}
    # References can be attached to the primary synthesis rather than its
    # short proposal. Pin those excerpts without giving reviewers the pitch.
    data = team_sources(shared, proposals, source_links, focus=shared.get('topic', ''))
    data['proposals'] = proposals
    record = {'proposals': [dict(p, author=authors[p['id']]) for p in proposals],
              'opening_reviews': board, 'models': models, 'directions': [], 'deferred': []}
    controller.store.set('brainstorm', record)

    def check(value):
        _references(value, data)
        _require_coverage(value['findings'], 'proposal_id', authors, ('reason', 'consequence'))

    def read(controller, role):
        stage = 'opening_' + role
        controller.progress('[analysis] 总课题组开题 · ' + ROLE_LABELS[role])
        result = yield from controller.task_steps(stage, data, check, publish=False)
        board[role] = result['findings']
        models[role] = model_info(for_stage(controller.config, stage))
        controller.store.set('brainstorm', record)

    group_jobs(controller, OPENING_ROLES, read)
    return {role: board[role] for role in OPENING_ROLES}


def brainstorm(controller, context, check_pool):
    """Two authors see the same primary materials, with different discovery tasks."""
    shared = _material(context)
    primary = controller.task('explore_problems', deepcopy(shared), check_pool)
    alternate_input = evidence_first(shared, primary.get('cross_paper_synthesis', []))
    owners = {e['id']: e['paper_id'] for e in shared['evidence']}
    def check_independent(value):
        _references(value, shared)
        seeds = value['problem_seeds']
        if not 1 <= len(seeds) <= MAX_GROUPS or len({s['id'] for s in seeds}) != len(seeds):
            raise ValueError('Give independent ideas with distinct IDs, at most five')
        for seed in seeds:
            if not all(seed[k].strip() for k in ('question', 'entry_reason', 'premise',
                       'competing_explanation', 'decisive_condition', 'available_signal')):
                raise ValueError('Explain the premise, alternative, discriminating condition and feasible signal')
            if not set(seed['research_route_ids']) <= set(alternate_input['available_route_ids']):
                raise ValueError('Use provided route IDs only, or an empty list')
            if not all(owners[eid] in seed['paper_ids'] for eid in seed['evidence_ids']):
                raise ValueError('Include the paper ID of every cited excerpt in this idea')
    independent = controller.task('brainstorm_ideas', alternate_input, check_independent)
    pool_by_role = {'main': primary, 'brainstorm': independent}
    models = {role: model_info(for_stage(controller.config, stage))
              for role, stage in [('main', 'explore_problems'), ('brainstorm', 'brainstorm_ideas')]}

    choices = [(role, seed) for role, draft in pool_by_role.items() for seed in draft['problem_seeds']]
    choices.sort(key=lambda row: digest(row[1]))
    proposals, authors = [], {}
    for index, (role, seed) in enumerate(choices, 1):
        key = f'c{index}'
        proposals.append({**seed, 'id': key})
        authors[key] = role

    def check(value):
        check_pool(value['pool'])
        ids = {s['id'] for s in value['pool']['problem_seeds']}
        origins = value['origins']
        if len(origins) != len(ids) or {r['direction_id'] for r in origins} != ids:
            raise ValueError('Give one origin record for each retained direction')
        for row in origins:
            if (not row['proposal_ids'] or not set(row['proposal_ids']) <= authors.keys()
                    or not row['reason'].strip()):
                raise ValueError('Explain the substantive choice using the supplied proposal IDs')
        used = {key for origin in origins for key in origin['proposal_ids']}
        missing = authors.keys() - used
        deferred = value['deferred']
        if ({item['proposal_id'] for item in deferred} != missing or len(deferred) != len(missing)
                or not all(item['reason'].strip() for item in deferred)):
            raise ValueError('Give one reason in deferred for each unused proposal: ' + ', '.join(sorted(missing)))

    # An author's background paragraph can already pitch their favourite ideas.
    # Let the chair reconstruct the argument from progress and both proposals.
    summary = {'approach_landscape': primary['approach_landscape']}
    board = {}
    if grouped(controller.config):
        board = _opening_board(controller, shared, proposals, authors, models,
                               primary.get('cross_paper_synthesis', []))
        # Numerical grades are private to the score seat. Preserve the actual
        # scientific argument for the decision, without a popularity signal.
        summary['opening_reviews'] = opening_findings({'opening_reviews': board}, authors)
        summary['max_groups'] = MAX_GROUPS
    result = controller.task('merge_directions', {**shared, 'proposals': proposals,
        'synthesis': summary}, check, publish=False)
    pool, origins = result['pool'], result['origins']
    origin_map = {r['direction_id']: r for r in origins}
    directions = []
    for seed in pool['problem_seeds']:
        origin = origin_map[seed['id']]
        directions.append({**origin, 'question': seed['question'],
            'seed_key': digest(seed),
            'authors': list(dict.fromkeys(authors[k] for k in origin['proposal_ids']))})
    questions = {p['id']: p['question'] for p in proposals}
    record = {'proposals': [dict(p, author=authors[p['id']]) for p in proposals],
              'deferred': [dict(d, question=questions[d['proposal_id']]) for d in result['deferred']],
              'starting_papers': alternate_input['starting_papers'],
              'directions': directions, 'models': models, 'opening_reviews': board}
    controller.store.set('brainstorm', record)
    controller.activity('merge_directions', record, False)
    return pool


def seed_insights(store, seed):
    """Pass forward only the substance behind this exact, still-current direction."""
    record = store.get('brainstorm') or {}
    origin = direction_origin(record, seed)
    if not origin:
        return {}
    wanted = set(origin['proposal_ids'])
    # No author identities, model names, vote counts or other groups' proposals.
    keys = ('premise', 'competing_explanation', 'decisive_condition', 'available_signal',
            'paper_ids', 'evidence_ids')
    hints = [{k: idea[k] for k in keys if k in idea} for idea in record.get('proposals', [])
             if idea['id'] in wanted and idea.get('premise')]
    result = {'hypotheses_to_check': hints} if hints else {}
    if record.get('opening_reviews'):
        result['opening_considerations'] = {
            'reason': origin['reason'],
            'questions': {s['id']: s['question'] for s in record['proposals'] if s['id'] in wanted},
            'findings': opening_findings(record, wanted),
        }
    return result


def slots(seeds, original):
    """A discussion may reorder, replace or drop a direction. Keep its model slot by ID."""
    ids = [s['id'] for s in seeds]
    kept = {s['id']: i for i, s in enumerate(original, 1) if s['id'] in ids}
    free = iter(i for i in range(1, MAX_GROUPS + 1) if i not in kept.values())
    return {pid: kept[pid] if pid in kept else next(free) for pid in ids}


def group_slots(store, seeds):
    checkpoint = store.get('problem_checkpoint') or {}
    return slots(seeds, (checkpoint.get('original') or {}).get('problem_seeds', seeds))


@contextmanager
def _assigned(controller, number, message):
    previous = getattr(controller, 'active_group', 0)
    controller.active_group = number
    try:
        controller.progress(f'[analysis] 第 {number} 组 · {message}')
        yield
    finally:
        controller.active_group = previous


def _check_argument(result, seed, context):
    from .problem_discovery import _check_analysis
    _check_analysis(result, seed, context)
    ground = result['grounding']
    if not all(v.strip() for v in (result['claim'], ground['reason'], ground['starting_point'])):
        raise ValueError('Describe the observation or inference and how it supports this specific claim')
    if ground['kind'] == 'observation':
        evidence = {e['id']: e for e in context['evidence']}
        if not any(evidence[eid].get('kind') == 'reported_result' and
                   evidence[eid].get('source_kind') == 'full_text' for eid in ground['evidence_ids']):
            raise ValueError('Cite a reported full text result for an observation. Otherwise explain the inference.')
    entry = result['contrast']['entry']
    if not all(entry[k].strip() for k in ('signal', 'access', 'why_informative', 'fragile_assumption')):
        raise ValueError('Describe how the key information is obtained and when it would mislead us')


def _check_focus(value, pid, context, fields):
    if value['opportunity_id'] != pid:
        raise ValueError('Respond to the assigned opportunity ID')
    _references(value, context)
    if not all(value[k].strip() for k in fields):
        raise ValueError('Explain each of these judgments: ' + ', '.join(fields))


def _draft_view(seed, draft, context):
    from .problem_discovery import grounded_contrast
    return {**draft, 'original_direction': seed['question'],
            'contrast': grounded_contrast(draft['contrast'], context)}


def _case_input(context, seed, pool):
    return {**_material(context), 'background_logic': pool['background_logic'],
            'approach_landscape': pool['approach_landscape'],
            'cross_paper_synthesis': pool.get('cross_paper_synthesis', []),
            'problem_seed': seed, 'related_problem_seeds': [seed]}


def _internal_review(controller, session, pool, context, seed):
    """Two independent accounts followed by the same four lenses as single mode."""
    from .problem_reviews import comparison_cards, review_steps, reviewed_analysis

    store = controller.store
    pid = seed['id']
    team = session['teams'][pid]
    data = _case_input(context, seed, pool)
    data.update(seed_insights(store, seed))
    draft = yield from controller.task_steps('group_argument', data, lambda v: _check_argument(v, seed, context))
    team['draft'] = draft
    store.set('group_session', session)
    assigned = _draft_view(seed, draft, context)

    material = team_sources(context, seed, focus=seed['question'])
    author = {**material, 'opportunity_id': pid, 'question': seed['question']}
    independent = yield from controller.task_steps('group_brainstorm', author, lambda v: _check_focus(
        v, pid, author, ('premise', 'insight', 'alternative', 'decisive_condition', 'available_signal')))
    team['independent'] = independent
    store.set('group_session', session)
    cards = comparison_cards([draft['opportunity']], {pid: assigned['contrast']})
    # Each reviewer has one case, both independent hypotheses, and the source
    # index. No other group's work, author grades or preference order.
    payload = {**team_sources(context, draft, independent, focus=seed['question']),
               'original_directions': [{'id': pid, 'question': seed['question']}],
               'comparison_cards': cards, 'local_hypothesis': independent,
               'grounding': draft['grounding'], 'claim': draft['claim'],
               'background_logic': pool['background_logic']}

    def save(reviews, stage, cached):
        team['reviews'] = reviews
        store.set('group_session', session)

    reviews = yield from review_steps(controller, payload, save, f"第 {team['number']} 组 · 组内复核")
    return reviewed_analysis({**assigned, 'local_hypothesis': independent}, reviews)


def _reading_questions(analysis):
    """A query must have an actual decision to resolve. Keep pivotal issues first."""
    reviews = analysis['independent_reviews']
    order = dict.fromkeys([*analysis['focus_roles'], *reviews])
    return list(dict.fromkeys(reviews[k]['reading_question'].strip() for k in order
                              if reviews[k]['reading_question'].strip()))


def _local_grade(controller, context, pool, revision):
    from .idea_score import assessment_input, score_steps
    case = revision['opportunity']
    contrast = revision['contrast']
    brief = {'title': case['question'], 'background': pool['background_logic'],
             'existing_methods': case['prior_art_delta'], 'problem': case['derivation'],
             'motivation': case['why_it_matters'] + '\n' + case['research_need'],
             'research_claim': revision['claim'], 'why_tractable': contrast['entry'],
             'closest_work_ids': case['closest_work_ids'], 'evidence_ids': case['evidence_ids']}
    sources = team_sources(context, revision, focus=case['question'])
    payload = assessment_input(brief, sources)
    # Preserve the authors' strongest alternative and differing predictions.
    # Their reply to reviewers and the review trail remain private.
    payload['local_claim'] = {'grounding': revision['grounding'], 'comparison': contrast['closest_responses'],
                              **{key: contrast[key] for key in ('alternative', 'distinction', 'what_changes')}}
    return score_steps(controller, payload)


def reading_record(reading, need):
    """Keep each reader's answer with the paper it concerns. Prefer the impact
    on the research question over a list of links or a full analysis card.
    """
    reading = reading or {}
    sources = reading.get('readings', [])
    return {'status': reading.get('reading_status', 'not_needed' if need == 'none' else 'disabled'),
            'search_status': reading.get('search_status'),
            'queries': [q['query'] for q in reading.get('requests', []) if q.get('query')],
            'paper_ids': [r['paper_id'] for r in sources],
            'findings': [{'paper_id': r['paper_id'], **point} for r in sources
                         for point in r.get('reading_points', []) if point['role'] == 'research_impact']}


def develop_groups(controller, pool, context, work):
    """Complete one lightweight research process per topic, then meet in plenary."""
    from .discussion_sources import investigate_problem
    from .source_understanding import reading_result_view
    from .problem_discovery import _publish_analyses
    from .problem_reviews import review_pool

    store = controller.store
    seeds = pool['problem_seeds']
    numbers = group_slots(store, seeds)
    teams = {}
    session = {'teams': teams, 'phase': 'drafts', 'format': 2}
    for seed in seeds:
        pid = seed['id']
        models = {role: model_info(for_stage(controller.config, stage, numbers[pid]))
                  for role, (_, stage) in GROUP_ROSTER.items()}
        teams[pid] = {'number': numbers[pid], 'question': seed['question'], 'models': models,
                      'seed_key': digest(seed)}
    store.set('group_session', session)

    def draft(controller, seed):
        team = teams[seed['id']]
        with _assigned(controller, team['number'], '独立构思与组内复核 · ' + seed['question']):
            return (yield from _internal_review(controller, session, pool, context, seed))

    drafts = dict(zip(teams, group_jobs(controller, seeds, draft), strict=True))

    # Freeze all first opinions before acquiring extra sources. One investigation
    # combines overlapping questions within a team. Reuse the shared source ledger.
    readings = {}
    session['phase'] = 'reading'
    for seed in seeds:
        pid = seed['id']
        team = teams[pid]
        questions = _reading_questions(drafts[pid])
        team['reading_questions'] = questions
        reading = None
        if questions and work is not None:
            with _assigned(controller, team['number'], '查证 · ' + questions[0]):
                reading = investigate_problem(controller, seed, analysis=drafts[pid])
        readings[pid] = reading_result_view(reading)
        team['reading'] = reading_record(reading, 'requested' if questions else 'none')
        store.set('group_session', session)

    if any(v and v.get('readings') for v in readings.values()):
        key = digest(readings)
        if work.get('revision_key') != key:
            work.update(revision_key=key, revision_context=controller.ideation_context())
            store.set('problem_development', work)
        context = work['revision_context']
    session['phase'] = 'revision'
    def revise(controller, seed):
        pid = seed['id']
        team = teams[pid]

        def check(value):
            _check_argument(value, seed, context)
            if not value['reply'].strip():
                raise ValueError('Explain what the independent idea, the reviews or the evidence changed')

        with _assigned(controller, team['number'], '主研究者修订主张'):
            payload = _case_input(context, seed, pool)
            payload.update(assigned=drafts[pid], reading_results=readings[pid],
                           reading_impact=team['reading']['findings'])
            revised = yield from controller.task_steps('group_revision', payload, check)
            team['revision'] = revised
            store.set('group_session', session)
            controller.progress(f"[analysis] 第 {team['number']} 组 · 独立评分")
            team['score'] = yield from _local_grade(controller, context, pool, revised)
            store.set('group_session', session)
            return revised

    analyses = group_jobs(controller, seeds, revise)
    _publish_analyses(controller, pool, analyses, context, drafts)
    _roundtable(controller, session, context)
    session['phase'] = 'panel'
    store.set('group_session', session)
    review_pool(controller, pool, context, analyses, session=session)
    session['phase'] = 'selection'
    store.set('group_session', session)
    cases = [a['opportunity'] for a in analyses]
    if candidate := session.get('joint', {}).get('candidate'):
        cases.append(candidate['opportunity'])
    return pool, cases


def _statement(pid, team):
    """Only a scientific position crosses the group boundary. No score or votes."""
    revised = team['revision']
    case = revised['opportunity']
    return {'opportunity_id': pid, 'question': team['question'], 'claim': revised['claim'],
            'grounding': revised['grounding'], 'response': case['prior_art_delta'],
            'why_it_matters': case['why_it_matters'], 'contrast': revised['contrast'],
            'evidence_ids': case['evidence_ids']}


def _roundtable(controller, session, context):
    """Every lead addresses every other lead. Batch all peers into two calls per lead."""
    store = controller.store
    teams = session['teams']
    statements = [_statement(pid, row) for pid, row in teams.items()]
    statements.sort(key=lambda s: digest(s['claim']))
    material = team_sources(context, statements, focus=context.get('topic', ''))
    common = {**material, 'statements': statements}
    for team in teams.values():
        team['questions'] = []
    session['phase'] = 'exchange' if len(teams) > 1 else 'defense'
    store.set('group_session', session)
    if len(teams) > 1:
        def ask(controller, pid):
            team = teams[pid]
            others = [key for key in teams if key != pid]

            def check_questions(value):
                _check_focus(value, pid, common, ())
                _require_coverage(value['questions'], 'target_id', others, ('contrast', 'question'))

            with _assigned(controller, team['number'], '主研究者圆桌 · 比较所有课题并逐组提问'):
                # Freeze all questions before showing anyone what they were asked.
                team['exchange'] = yield from controller.task_steps('group_exchange',
                    {**common, 'opportunity_id': pid, 'targets': others}, check_questions)
                store.set('group_session', session)

        group_jobs(controller, teams, ask)
        for pid, row in teams.items():
            for question in row['exchange']['questions']:
                target = teams[question['target_id']]
                target['questions'].append({'from_id': pid, **question})

    session['phase'] = 'defense'
    store.set('group_session', session)
    def defend(controller, pid):
        team = teams[pid]
        callers = [q['from_id'] for q in team['questions']]

        def check_reply(value):
            _check_focus(value, pid, common, ('final_claim', 'revision', 'remaining_assumption'))
            _require_coverage(value['replies'], 'from_id', callers, ('reply', 'effect'))

        with _assigned(controller, team['number'], '主研究者答辩 · 回应质疑并说明取舍'):
            # The local scorer's strongest objection can improve this claim.
            # The actual mark is excluded both here and from every panel input.
            team['defense'] = yield from controller.task_steps('group_defense', {
                **common, 'opportunity_id': pid, 'assigned': team['revision']['claim'],
                'objection': team['score']['objection'], 'questions': team['questions']}, check_reply)
            store.set('group_session', session)

    group_jobs(controller, teams, defend)


def panel_brainstorm(controller, session, payload):
    """An independent view of the final cases, before the panel and chair decide."""
    ids = session['teams'].keys()

    def check(value):
        _references(value, payload)
        from .roundtable import check_seed
        check_seed(value, payload['defenses'])
        _require_coverage(value['perspectives'], 'opportunity_id', ids, ('strongest_case', 'blind_spot'))
        if not all(value[k].strip() for k in ('connecting_insight', 'deciding_condition')):
            raise ValueError('Explain the most consequential distinction across these claims')

    controller.progress('[analysis] 总课题组 · 独立构思者寻找被各组遗漏的联系')
    session['panel_insight'] = controller.task('panel_brainstorm', payload, check)
    session['panel_model'] = model_info(for_stage(controller.config, 'panel_brainstorm'))
    controller.store.set('group_session', session)


def selection_revisions(session, records):
    """Give the chair the change of reasoning, without repeating superseded cases.

    Current cases, source comparisons and explanations already travel in the
    selection payload. The full original analysis stays in the project report.
    """
    teams = session.get('teams', {})
    if not teams:
        return records
    changes = {}
    for pid, record in records.items():
        team = teams[pid]
        changes[pid] = {'before': record['before'], 'initial_claim': team['draft']['claim'],
                        'initial_basis': team['draft']['grounding'],
                        'objections': [r['findings'][0]['challenge'] for r in team.get('reviews', {}).values()],
                        'reply': team['revision']['reply'], 'reason': record['reason']}
    return changes


def defenses(session):
    """Pass every question with its own answer, including changes of position."""
    return [{'questions': t.get('questions', []), 'initial_claim': t['revision']['claim'],
             **t['defense']} for t in session.get('teams', {}).values() if t.get('defense')]
