"""Bounded, resumable source work driven by a concrete research question."""
from .store import digest
from .focused_reading import LOCATOR_VERSION, query_reading_terms


def _reading_scope(controller):
    """Explicit settings invalidate saved work; incidental new papers do not."""
    return ['mixed-reading-v3', LOCATOR_VERSION, controller.store.get('source_revision', 0),
            controller.guidance_keys.get('screen_papers'), controller.guidance_keys.get('inspect_source'),
            controller.guidance_keys.get('read_problem_source'), controller.store.get('research_intent'),
            {name: controller.config.get(name) for name in ('auto_search', 'search_source', 'constraints',
                'search_venues', 'fetch_full_text', 'source_chars', 'deep_reading',
                'max_paper_read_chunks', 'max_followup_reads')},
            controller.config.get('backend') == 'demo', controller.context()['search_windows']]


def _search_status(store, keys, *, enabled, requested):
    if not requested:
        return 'not_requested'
    if not enabled:
        return 'disabled'
    if not keys:
        return 'not_performed'
    searches = store.get('search_ledger', {})
    states = [searches.get(key, {}).get('status') for key in keys]
    completed = [key for key, state in zip(keys, states) if state == 'completed']
    if len(completed) == len(keys):
        return 'completed' if any(searches[key].get('metadata') for key in completed) else 'no_results'
    if completed:
        return 'partial'
    return 'failed' if all(state == 'failed' for state in states) else 'incomplete'


def validate_requests(requests, paper_ids):
    if len(requests) > 2:
        raise ValueError('At most two focused reading questions per turn')
    for item in requests:
        if not item['question'].strip() or not (item['query'].strip() or item['paper_ids']):
            raise ValueError('A reading request needs a question and search terms or existing papers')
        if len(item['query']) > 300 or len(item['paper_ids']) > 2:
            raise ValueError('Keep each request to a focused query and at most two papers')
        if not set(item['paper_ids']) <= paper_ids:
            raise ValueError('Read only supplied paper IDs; use a query to find new papers')


def comparison_arguments(problem):
    """Carry the current argument to source selection, not only query words."""
    cases = problem.get('opportunities', problem.get('problem_seeds', [problem]))
    fields = ('id', 'question', 'entry_reason', 'prior_art_delta', 'bottleneck_hypothesis',
              'derivation', 'why_it_matters', 'research_need', 'closest_work_ids', 'evidence_ids')
    contrasts = problem.get('problem_contrasts', {})
    forms = {f['opportunity']['id']: f for f in problem.get('formulation', [])}
    arguments = []
    for case in cases:
        item = {key: case[key] for key in fields if key in case}
        form = forms.get(case.get('id'), {})
        if form.get('outcome'):
            item['outcome'] = form['outcome']
        if case.get('id') in contrasts:
            item['contrast'] = contrasts[case['id']]
        elif form.get('entry'):
            item['entry'] = form['entry']
        arguments.append(item)
    return arguments


def _named_sources(requests):
    # For local-only reading, let the second question nominate its first
    # source before considering either question's second choice.
    return list(dict.fromkeys(r['paper_ids'][i] for i in range(2)
                              for r in requests if len(r['paper_ids']) > i))


def _assign_sources(store, requests, keys_by_request, selected, available):
    """Route a search hit to the question that found it, even for mixed requests."""
    searches = store.get('search_ledger', {})
    papers = {**available, **{p['id']: p for p in store.rows('papers')}}
    assignments = []
    for request, keys in zip(requests, keys_by_request):
        hits = {a for key in keys for p in searches.get(key, {}).get('metadata', [])
                for a in [p['id'], *p.get('aliases', [])]}
        matching = [pid for pid in selected
                    if hits.intersection([pid, *papers.get(pid, {}).get('aliases', [])])]
        assigned = [pid for pid in selected if pid in request['paper_ids'] or pid in matching]
        assignments.append({'question': request['question'], 'selected_ids': assigned,
                            **({'relation': request['relation']} if 'relation' in request else {}),
                            'search_hit_ids': matching})
    return assignments


def _use_available_original(controller, entry):
    """Use a spare slot for a named full text if a new hit has no readable body."""
    if not entry['deferred_paper_ids']:
        return
    available = {p['id'] for p in controller.store.rows('papers')
                 if p.get('content_kind') == 'full_text' and (p.get('text') or '').strip()}
    backup = next((pid for pid in entry['deferred_paper_ids'] if pid in available), None)
    if not backup:
        return
    selected = entry['selected_ids']
    missing = next((pid for pid in selected if pid not in available), None)
    if missing is None:
        return
    selected[selected.index(missing)] = backup
    entry['deferred_paper_ids'].remove(backup)
    entry['unavailable_ids'] = [missing]
    for req, coverage in zip(entry['requests'], entry['question_coverage']):
        coverage['selected_ids'] = [p for p in selected
            if p in req['paper_ids'] or p in coverage['search_hit_ids']]
    controller.progress('[read] 一篇候选未取得正文，改用本轮点名且已有全文的另一篇论文。')


def research_requests(controller, requests, *, key, reading_context=None):
    """Search metadata, select up to two sources total, then read relevant text.

    Selection is persisted before downloading. A retry reuses its exact papers
    and successful task results, rather than picking another pair each time.
    """
    store = controller.store
    from .landscape import reference_papers
    available = {p['id']: p for p in reference_papers(store)}
    validate_requests(requests, set(available))
    technical = bool((reading_context or {}).get('method_anchor'))
    ledger_key = 'method_reading_ledger' if technical else 'problem_research_ledger'
    ledger = store.get(ledger_key, {})
    fingerprint_parts = [key, requests, _reading_scope(controller)]
    if reading_context:
        fingerprint_parts.append(reading_context)
    fingerprint = digest(fingerprint_parts)
    entry = ledger.get(fingerprint, {})
    if entry.get('completed'):
        return entry
    if not requests:
        return {'completed': True, 'requests': [], 'selected_ids': [], 'readings': [],
                'performed': False, 'search_performed': False, 'reading_performed': False,
                'search_status': 'not_requested', 'reading_status': 'not_requested'}
    previous_phase = controller.phase
    controller.phase = 'design' if technical else 'problem'
    try:
        question = '\n'.join(r['question'] for r in requests)
        candidate = {'id': 'question_' + fingerprint[:12], 'proposal': {
            'title': question, 'problem': question, 'closest_work_ids': [],
            'comparison_search': {'comparison_need': question,
                                  'questions': [{k: r[k] for k in ('question', 'query', 'paper_ids', 'relation')
                                                 if k in r} for r in requests]}},
            'retrieved_work_ids': []}
        if technical:
            candidate['design_search_plan'] = reading_context['method_anchor']
        if reading_context:
            candidate['reading_context'] = reading_context
            candidate['proposal']['comparison_search']['problem_arguments'] = reading_context.get('problem_arguments', [])
        if 'selected_ids' not in entry:
            named = _named_sources(requests)
            keys_by_request = [[] for _ in requests]
            enabled = bool(controller.config['auto_search'] and controller.config['backend'] != 'demo')
            if enabled:
                for index, request in enumerate(requests):
                    if request.get('existing_search_keys'):
                        keys_by_request[index].extend(request['existing_search_keys'])
                        continue
                    if request.get('citation_target') and request['paper_ids']:
                        continue
                    if request['query'].strip():
                        if not technical:
                            controller.progress('[search] 围绕当前问题补查：' + request['question'])
                        adjacent = request.get('relation') in {'shared_obstacle', 'information_access'}
                        scope = 'method' if technical else request.get('time_scope', 'strategy' if adjacent else 'novelty')
                        keys_by_request[index].append(controller.search_once(request['query'], request['question'],
                            candidate=candidate, max_new=0, purpose=scope))
            keys = list(dict.fromkeys(k for group in keys_by_request for k in group))
            # Keep the first requested original. Other named papers and new hits
            # compete in the same semantic screen for the remaining slot.
            selected = named[:1] if keys else named[:2]
            if keys:
                candidate['named_sources'] = named
                controller.select_search_results(keys, 2 - len(selected), candidate=candidate,
                                                  selection_phase='problem')
                # Respect an explicit decision that no second paper would help.
                # If there was no screen (e.g. search failed), use the originals.
                fallback = [] if 'selection_summary' in candidate else named
                selected = list(dict.fromkeys(selected + candidate['retrieved_work_ids'] + fallback))[:2]
            entry = {'requests': requests, 'selected_ids': selected, 'search_keys': keys,
                     'selection_summary': candidate.get('selection_summary', ''),
                     'deferred_paper_ids': [pid for pid in named if pid not in selected],
                     'question_coverage': _assign_sources(store, requests, keys_by_request, selected, available),
                     'search_enabled': enabled, 'completed': False, 'search_performed': bool(keys),
                     'search_status': _search_status(store, keys, enabled=enabled,
                        requested=any(r['query'].strip() for r in requests))}
            ledger[fingerprint] = entry
            store.set(ledger_key, ledger)
        selected = entry['selected_ids']
        # Abstract-only references enter the body-reading corpus only when a
        # concrete question requests them. Skimming never spends this quota.
        stored = {p['id'] for p in store.rows('papers')}
        for paper_id in selected:
            if paper_id not in stored and paper_id in available:
                paper = available[paper_id]
                if technical:
                    paper = dict(paper, selection={**paper.get('selection', {}), 'phase': 'design'})
                store.put('papers', paper)
        controller.retrieve_full_texts(selected)
        if 'unavailable_ids' not in entry:
            _use_available_original(controller, entry)
            if 'unavailable_ids' in entry:
                store.set(ledger_key, ledger)
        candidate['retrieved_work_ids'] = selected
        coverage = entry['question_coverage']
        assignments = [{'information': r['question'], 'question': r['question'],
                        **({'relation': r['relation']} if 'relation' in r else {}),
                        'paper_ids': c['selected_ids'],
                        'search_terms': query_reading_terms(r.get('local_terms') or r['query'])}
                       for r, c in zip(requests, coverage) if c['selected_ids']]
        readings = controller.focus_sources(candidate, selected, reading_question=question,
            acquisition_requests=assignments) if selected else []
        read_ids = {reading['paper_id'] for reading in readings}
        for item in coverage:
            item['read_ids'] = [pid for pid in item['selected_ids'] if pid in read_ids]
            if not item['read_ids']:
                controller.progress('[read] 本次没有读到能核对这一点的正文 · ' + item['question'])
        if not technical:
            refs = set(store.get('question_source_evidence', []))
            refs.update(eid for reading in readings for eid in reading['evidence_ids'])
            store.set('question_source_evidence', sorted(refs))
        entry.update(readings=readings, completed=True, performed=bool(entry['search_keys'] or readings),
            reading_performed=bool(readings),
            reading_status=('completed' if len(readings) == len(selected) else 'partial' if readings else 'unavailable')
                if selected else 'not_requested')
        ledger[fingerprint] = entry
        store.set(ledger_key, ledger)
        return entry
    finally:
        controller.phase = previous_phase


def investigate_problem(controller, seed, *, analysis=None):
    store = controller.store
    group = getattr(controller, 'active_group', 0)
    local_only = not controller.config['auto_search']
    if controller.config['backend'] == 'demo' or (local_only and not group):
        return
    available = [p['id'] for p in store.rows('papers') if p.get('text') and
                 p.get('content_kind') == 'full_text'] if local_only else []
    if local_only and not available:
        return
    plans = store.get('problem_reading_plans', {})
    from .prompts import stage_version
    parts = [seed, analysis, _reading_scope(controller), controller.config.get('constraints'),
             stage_version('plan_problem_reading'), getattr(controller, 'skill_key', '')]
    if group:
        from .agent_models import for_stage, model_key
        parts.append(model_key(for_stage(controller.config, 'plan_problem_reading', group)))
    if local_only:
        parts.append(['supplied-bodies-only', available])
    fingerprint = digest(parts)
    if fingerprint not in plans:
        from .citation_discovery import reference_passages, validate_targets
        context = controller.ideation_context(focus=seed.get('question', ''))
        relevant_ids = {p['id'] for p in context['papers']}
        passages = [] if local_only else reference_passages([p for p in store.rows('papers') if p['id'] in relevant_ids])
        if local_only:
            context['local_body_ids'] = [pid for pid in available if pid in relevant_ids]
            if not context['local_body_ids']:
                return
        def check_plan(value):
            validate_requests(value['requests'], set(context.get('local_body_ids', relevant_ids)))
            validate_targets(value.get('citation_targets', []), passages)
        plan = controller.task('plan_problem_reading', {**context, 'problem_seed': seed, 'problem_analysis': analysis,
            'reference_passages': passages}, check_plan, publish=False)
        if local_only:
            # A question in the user's language may not match an English PDF.
            # Retain the paper's own terminology for passage selection without
            # ever turning these terms into an external search or a search log.
            plan = {**plan, 'requests': [{**r, 'local_terms': r['query'], 'query': ''}
                                          for r in plan['requests'] if r['paper_ids']]}
        plans[fingerprint] = plan
        store.set('problem_reading_plans', plans)
    from .citation_discovery import target_requests
    # Citation targets and conceptual searches share the existing two-source budget.
    if 'resolved_requests' not in plans[fingerprint]:
        targets = plans[fingerprint].get('citation_targets', [])
        references = target_requests(controller, targets)
        searches = plans[fingerprint]['requests']
        requests = references[:1] + searches[:1] + references[1:] + searches[1:]
        plans[fingerprint]['resolved_requests'] = requests[:2]
        plans[fingerprint]['deferred_requests'] = requests[2:]
        store.set('problem_reading_plans', plans)
    arguments = comparison_arguments(analysis['opportunity'] if analysis else seed)
    if analysis and analysis.get('contrast'):
        arguments[0]['contrast'] = analysis['contrast']
    if analysis and analysis.get('independent_reviews'):
        arguments[0]['independent_reviews'] = analysis['independent_reviews']
        if analysis.get('focus_roles'):
            arguments[0]['focus_roles'] = analysis['focus_roles']
    return research_requests(controller, plans[fingerprint]['resolved_requests'], key=['problem', fingerprint],
                             reading_context={'problem_arguments': arguments})
