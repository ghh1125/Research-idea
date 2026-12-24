"""Optional method design on an immutable version of an idea.

Only a complete design becomes current. A stopped job keeps its exact source
packet; the controller's validated task cache handles individual stages.
"""
from __future__ import annotations

from .agent_models import for_stage, method_model_info, model_key
from .discussion_sources import research_requests, validate_requests
from .idea_archive import confirm_idea, method_key
from .landscape import reference_papers
from .method_memory import (active_version, clarify_concept, earlier_decisions, update_definition,
                            updated_commitments)
from .method_sources import eligible, publication_window
from .method_trace import affected_challenges, flow_issues, integrate, reading_plan
from .store import digest, now


def current_method(store):
    row = store.get('method_current')
    return row if active_version(store, row) else None


def pending_method(store):
    row = store.get('method_pending')
    return row if active_version(store, row) else None


def keep_completed_steps(store, previous_config):
    """Remember only public role choices and hashes for this interrupted revision."""
    from .method_protocol import ROLES

    pending = pending_method(store)
    if not pending:
        return
    saved = pending.setdefault('resume_models', {})
    for stage in ROLES:
        cfg = for_stage(previous_config, stage)
        choices = saved.setdefault(stage, [])
        key = model_key(cfg)
        if not any(item['key'] == key for item in choices):
            choices.append({'key': key, 'model': method_model_info(cfg)})
    store.set('method_pending', pending)


def prepare_input(store, message, *, initialize=False):
    """Validate without spending calls. Direct entry is confined to an empty project."""
    text = message.strip()
    if len(text) > 32000 or '\x00' in text:
        raise ValueError('方法输入最多 32000 字，且不能包含空字符。')
    if store.get('demo'):
        raise ValueError('演示项目不调用真实模型，请新建研究。')
    if text.split(maxsplit=1)[:1] == ['new']:
        parts = text.split(maxsplit=1)
        if len(parts) < 2:
            raise ValueError('用 /method new 后接已有 Idea。')
        seed = parts[1].strip()
        if (store.get('topic') or store.get('research_brief') or store.get('question_cycle')
                or store.get('pending_chat_message') or store.get('chat_messages')):
            if store.get('method_seed') == seed and not store.get('research_brief') and method_key(store):
                return ''
            raise ValueError('用 /new 新建空白对话后再输入 /method new 和已有 Idea，当前研究不变。')
        if initialize:
            store.set_many({'topic': seed, 'method_seed': seed})
        return ''
    if not method_key(store):
        raise ValueError('请先完成 Idea 讨论。已有 Idea 可在新对话用 /method new 直接构思。')
    return text


def _sources(store, preferred=(), selected=(), *, window, restricted=False):
    """Keep intact quotations. Rotate between papers before adding a second quote."""
    from itertools import zip_longest

    papers = {p['id']: p for p in reference_papers(store)}
    refs = {e['id']: e for e in store.rows('evidence')}
    priority = dict.fromkeys(preferred)
    groups = {}
    for eid in priority:
        if eid in refs:
            groups.setdefault(refs[eid]['paper_id'], []).append(eid)
    ordered = [eid for turn in zip_longest(*groups.values()) for eid in turn if eid is not None]
    # After freezing the initial packet, only add evidence from the current
    # reading. Later papers on disk must not change a replayed earlier stage.
    if not restricted:
        for source_kind in (True, False):
            ordered.extend(k for k, e in refs.items() if k not in priority
                           and (e.get('source_kind') == 'full_text') == source_kind)
    evidence, seen, size = [], {}, 0
    # Check against the current source before reusing an older interpretation.
    hashes = {}
    for eid in ordered:
        item = refs.get(eid)
        if not item or item['paper_id'] not in papers:
            continue
        pid = item['paper_id']
        if pid not in hashes:
            paper = papers[pid]
            hashes[pid] = digest(paper.get('text') or paper.get('abstract', ''))
        if item.get('source_hash') and item['source_hash'] != hashes[pid]:
            continue
        if eid not in priority and seen.get(pid, 0) >= 2:
            continue
        row = {k: item[k] for k in ('id', 'paper_id', 'source_kind', 'kind', 'statement',
                                    'conditions', 'quote', 'page', 'line') if k in item}
        length = sum(len(str(v)) for v in row.values())
        if size + length > 18000:
            continue
        evidence.append(row)
        size += length
        seen[pid] = seen.get(pid, 0) + 1
    ids = list(dict.fromkeys([*selected, *seen, *([] if restricted else papers)]))
    index = [{k: papers[pid].get(k) for k in ('id', 'title', 'year', 'venue', 'venue_name', 'venue_publication_date',
                                              'publication_date', 'publication_period')}
             for pid in ids if pid in papers][:80]
    allowed = {item['id'] for item in index}
    return {'paper_index': index, 'evidence': [e for e in evidence if e['paper_id'] in allowed],
            'publication_window': window,
            'transfer_paper_ids': [row['id'] for row in index if eligible(papers[row['id']], window)]}


def _source_groups(sources):
    """Bind each selected original to its own visible quotations."""
    papers = {p['id']: p['title'] for p in sources['paper_index']}
    refs = {}
    for e in sources['evidence']:
        if e.get('source_kind') == 'full_text' and e['paper_id'] in sources['transfer_paper_ids']:
            refs.setdefault(e['paper_id'], []).append(e['id'])
    return {f'S{i}': {'paper_id': pid, 'title': papers[pid], 'evidence_ids': ids}
            for i, (pid, ids) in enumerate(refs.items(), 1)}


def _join_transfers(groups, result):
    """Restore the stable downstream format only from the request's source map."""
    rows = [dict(item, paper_id=groups[key]['paper_id'])
            for key, items in result['by_source'].items() for item in items]
    return {'transfers': rows, 'implication': result['implication']}


def _check(stage, payload, result):
    """Validate references and joins, never reject an idea for a low rating."""
    from .controller import check_references
    papers = {p['id'] for p in payload['paper_index']}
    refs = {e['id']: e for e in payload['evidence']}
    check_references(result, set(refs), papers)
    if 'requests' in result:
        validate_requests(result['requests'], papers)
        if stage == 'method_walk' and len(result['requests']) > 1:
            raise ValueError('Choose only the most consequential missing reading')
    if stage == 'method_scout':
        from .method_breadth import validate_scout
        validate_scout(result, payload['challenges'])
    if stage == 'method_pick':
        from .method_breadth import validate_pick
        validate_pick(result['picks'], payload['candidates'])
    if stage == 'method_scope':
        if not 1 <= len(result['challenges']) <= 2:
            raise ValueError('Name one or two concrete, complementary challenges')
        originals = [payload['anchor'].get(k, '') for k in ('problem', 'motivation', 'research_claim')]
        for item in result['challenges']:
            if not any(item['premise'] in s for s in originals):
                raise ValueError('Copy premise verbatim from the confirmed problem, motivation or research_claim')
            if len(item['search_query']) > 300:
                raise ValueError('Use a focused search query of at most 300 characters')
        previous = payload['previous']
        existing = {c['challenge_id'] for c in previous.get('challenges', [])}
        if not set(result['revision_targets']) <= existing:
            raise ValueError('Use existing challenge IDs for a local edit, or [] for a new design')
        update_definition(payload['concept'], result['concept_updates'], payload['feedback'])
        updated_commitments(previous.get('commitments', []), result['commitments'], result['withdrawals'],
                            payload['feedback'], payload['feedback_id'])
    for row in result.get('transfers', []):
        if row['paper_id'] not in payload.get('transfer_paper_ids', []):
            raise ValueError('Use a verified recent conference or journal source for a technical transfer')
        if not row['evidence_ids'] or any(refs[eid]['paper_id'] != row['paper_id'] or
                refs[eid].get('source_kind') != 'full_text' for eid in row['evidence_ids']):
            raise ValueError('Technical transfers require full-text evidence from the same paper')
    if len(result.get('transfers', [])) > 5:
        raise ValueError('Select up to five relevant transfers')
    if stage == 'method_compare':
        if not set(result['revisit']) <= {item['challenge_id'] for item in payload['challenges']}:
            raise ValueError('Only send existing challenge IDs back for a redesign')
    for field in ('parts', 'findings', 'responses'):
        if field in result:
            expected = [c['challenge_id'] for c in payload['challenges']]
            ids = [row['challenge_id'] for row in result[field]]
            if ids == expected:
                continue
            # A reviewer may cover the most urgent issue first. Join by ID
            # before caching, but never reorder executable design steps.
            if field != 'parts' and len(ids) == len(expected) and set(ids) == set(expected):
                by_id = {row['challenge_id']: row for row in result[field]}
                result[field] = [by_id[key] for key in expected]
            else:
                raise ValueError(f'{field} requires one entry for each ID in {expected}, in order. Got {ids}')
    for field in ('parts', 'findings', 'challenges', 'responses', 'transfers'):
        for item in result.get(field, []):
            if any(isinstance(v, str) and not v.strip() for v in item.values()):
                raise ValueError(f'Explain each step in {field} using the available information')
    for field, value in result.items():
        if isinstance(value, str) and field != 'revision_focus' and not value.strip():
            raise ValueError(f'Provide a concrete {field}, including reasons for keeping a choice')


def _evidence_ids(data):
    if isinstance(data, dict):
        yield from data.get('evidence_ids', [])
        for child in data.values():
            yield from _evidence_ids(child)
    elif isinstance(data, list):
        for child in data:
            yield from _evidence_ids(child)


def _begin(controller, feedback, snapshot, concept):
    store = controller.store
    key = method_key(store)
    previous = current_method(store)
    pending = pending_method(store)
    materials = store.get('method_material_revision', 0)
    if pending and (not feedback or pending['feedback'] == feedback):
        if pending.get('material_revision', 0) == materials:
            return pending
        feedback = pending['feedback']
    rows = [r for r in store.get('method_history', []) if r['key'] == key]
    prior = {'commitments': rows[-1].get('commitments', [])} if rows else {}
    if previous:
        prior = {'challenges': previous['challenges'], 'design': previous['design'],
                 'assessment': previous.get('assessment'), 'commitments': previous.get('commitments', [])}
    brief = store.get('research_brief') or {}
    active = [r for r in rows if r.get('concept_version') == concept['version']]
    inputs = {'anchor': snapshot['anchor'], 'feedback': feedback, 'previous': prior,
              'concept': concept['definition'], 'concept_version': concept['version'],
              'concept_correction': concept['correction'],
              'decision_memory': earlier_decisions(active, feedback)}
    sources = _sources(store, [*_evidence_ids(prior), *brief.get('evidence_ids', [])],
                       [*store.get('method_materials', []), *brief.get('closest_work_ids', [])],
                       window=publication_window())
    pending = {'key': key, **inputs, 'initial_sources': sources, 'started': now(),
               'material_revision': materials,
               'revision': rows[-1]['revision'] + 1 if rows else 1}
    store.set('method_pending', pending)
    return pending


def develop_method(controller, message=''):
    """Run once, resume on interruption, or revise using explicit method feedback."""
    store = controller.store
    feedback = prepare_input(store, message, initialize=True)
    current = current_method(store)
    additions = store.get('method_new_materials', [])
    if current and not feedback and not pending_method(store) and not additions:
        return current
    snapshot, path = confirm_idea(store, controller.config)
    controller.progress(f"[saved] 已保存 Idea 第 {snapshot['version']} 版 · {path}")
    concept = clarify_concept(controller)
    controller.progress('[design] ' + concept['definition']['deliverable']
                        + ' · ' + concept['definition']['role'])
    pending = _begin(controller, feedback, snapshot, concept)
    key = pending['key']
    team = bool(controller.config.get('multi_agent', True))
    core = {k: pending[k] for k in ('anchor', 'feedback', 'previous', 'concept',
                                     'concept_correction', 'decision_memory')}
    core['feedback_id'] = f"R{pending['revision']}"
    sources = pending['initial_sources']
    window = sources['publication_window']
    record = {k: pending[k] for k in ('key', 'anchor', 'feedback', 'revision', 'started')}
    record.update(material_revision=pending.get('material_revision', 0), new_materials=additions)
    record.update(models={'method_concept': concept['model']}, readings=[], feedback_id=core['feedback_id'],
                  concept_version=concept['version'], concept=concept['definition'],
                  concept_correction=concept['correction'], publication_window=window)

    def call(stage, **data):
        payload = {**core, **sources, **data}
        model = for_stage(controller.config, stage)

        def check(row):
            if stage == 'method_transfer':
                row = _join_transfers(payload['source_groups'], row)
            _check(stage, payload, row)

        for earlier in pending.get('resume_models', {}).get(stage, []):
            result = controller.completed_method_step(stage, payload, check, earlier['key'])
            if result is not None:
                record['models'][stage] = earlier['model']
                break
        else:
            record['models'][stage] = method_model_info(model)
            result = controller.task(stage, payload, check, publish=False)
        # Publish a short, validated explanation rather than reasoning traces.
        line = (result.get('bottleneck') or result.get('implication') or result.get('thesis')
                or result.get('rationale') or result.get('strongest_rival') or result.get('fit')
                or result.get('change') or result.get('resolution') or result.get('gap'))
        if line:
            from .citations import Citations
            controller.progress('[design] ' + Citations.from_store(store).text(line, compact=True))
        return result

    def read(requests):
        nonlocal sources
        if not requests:
            return
        context = {'user_goal': core['anchor']['research_claim'],
                   'method_anchor': {'goal': core['anchor']['research_claim'],
                                     'challenges': core['challenges'], 'concept': core['concept'], 'window': window,
                                     'commitments': core['commitments'], 'feedback': core['feedback']}}
        # Do not reuse a cached 'unavailable' reading after the full text arrives.
        read_key = ['method', key]
        if any(r['paper_ids'] for r in requests) and pending.get('material_revision'):
            read_key.append(pending['material_revision'])
        entry = research_requests(controller, requests, key=read_key,
                                  reading_context=context)
        record['readings'].append({k: entry.get(k) for k in
            ('requests', 'selected_ids', 'search_status', 'reading_status', 'question_coverage')})
        fresh = [eid for r in entry['readings'] for eid in r['evidence_ids']]
        selected = list(dict.fromkeys([*entry['selected_ids'], *(p['id'] for p in sources['paper_index'])]))
        sources = _sources(store, [*fresh, *(e['id'] for e in sources['evidence'])],
                           selected, window=window, restricted=True)
        return entry

    search = bool(controller.config.get('auto_search') and controller.config.get('backend') != 'demo')
    supplied = [pid for pid in store.get('method_materials', [])
                if any(p['id'] == pid for p in sources['paper_index'])]
    scope = call('method_scope', search_available=search, supplied_paper_ids=supplied)
    commitments = updated_commitments(core['previous'].get('commitments', []), scope['commitments'],
                                      scope['withdrawals'], feedback, core['feedback_id'])
    record['withdrawals'] = scope['withdrawals']
    corrected = None
    if scope['concept_updates']:
        revised = update_definition(core['concept'], scope['concept_updates'], feedback)
        corrected = {**concept, 'definition': revised, 'correction': feedback,
                     'updates': scope['concept_updates'], 'source': core['feedback_id'],
                     'version': concept['version'] + 1, 'time': now(),
                     'model': record['models']['method_scope']}
        core.update(concept=revised, concept_correction=feedback)
        record.update(concept=revised, concept_version=corrected['version'], concept_correction=feedback)
    targets = scope['revision_targets']
    active = affected_challenges(scope, pending['previous'])
    challenges = current['challenges'] if targets else active
    preserved = [part for part in current['design']['parts']
                 if part['challenge_id'] not in targets] if targets else []
    core.update(challenges=active, bottleneck=scope['bottleneck'], revision_focus=scope['revision_focus'],
                commitments=commitments, preserved_parts=preserved)
    record.update(challenges=challenges, bottleneck=scope['bottleneck'], revision_focus=scope['revision_focus'],
                  revision_targets=targets, commitments=commitments)
    requests = reading_plan(scope, active, enabled=search, revising=bool(targets))
    requested = {pid for request in requests for pid in request['paper_ids']}
    to_read = [pid for pid in supplied if pid in additions and pid not in requested]
    if not additions and not targets and not requested and not current:
        to_read = supplied
    if to_read:
        named = {'question': '已导入论文的关键操作及其可用信息与本课题有什么实质差异？',
                 'query': '', 'paper_ids': to_read[:2], 'relation': 'closest_work'}
        requests = [named, *requests]
    # One independent screen per design question. Shared papers are reused from
    # the store, so one popular route cannot consume every full-text slot.
    for request in requests:
        read([request])

    if (search and controller.config.get('fetch_full_text', True)
            and (not targets or any(request['query'].strip() for request in requests))):
        from .method_breadth import expand
        exploration = expand(controller, call, read, pending, requests, window)
        record['cross_field'] = exploration
        core['coverage_gap'] = exploration['gap']
        core['cross_field_questions'] = [
            {'challenge_id': row['challenge_id'], 'field': row['field'],
             'question': row['reading_question'], 'paper_id': row['paper_id']}
            for row in exploration['coverage'] if row['read']]

    def transfer():
        groups = _source_groups(sources)
        if groups:
            response = call('method_transfer', source_groups=groups)
            core['transfer'] = record['transfer'] = _join_transfers(groups, response)

    if targets and not requests and current.get('transfer'):
        core['transfer'] = record['transfer'] = current['transfer']
    else:
        transfer()

    # Neither author receives the other author's draft. Do not reinvoke a second
    # author and a route selector for a correction to a single established part.
    primary = call('method_minimal')
    routes = {'A': primary}
    if team and not targets:
        secondary = call('method_alternative')
        if int(digest([key, pending['revision']])[0], 16) % 2:
            primary, secondary = secondary, primary
        routes = {'A': primary, 'B': secondary}
        record['comparison'] = call('method_compare', routes=routes)
    record['routes'] = routes
    issues = {name: flow_issues(route['parts'], challenges) for name, route in routes.items()}
    record['route_issues'] = issues
    review = {'routes': routes, 'comparison': record.get('comparison'), 'flow_issues': issues}
    # The reviewer receives the selected route but not the selector's arguments.
    # Let the two reviewers flag different weaknesses independently.
    verdict = record.get('comparison') or {}
    choice = verdict.get('choice', 'A')
    walk = record['walk'] = call('method_walk', routes=routes, choice=choice, flow_issues=issues)
    followup = [r for r in walk['requests'] if r not in requests]
    if followup:
        before = {e['id'] for e in sources['evidence']}
        read(followup)
        if any(e['id'] not in before for e in sources['evidence']):
            transfer()
    # One focused redesign and a new independent replay. The critic can prefer
    # a simpler mechanism or explain why a concern does not apply.
    challenged = {f['challenge_id'] for f in walk['findings'] if f['action'] != 'keep'}
    challenged.update(verdict.get('revisit', []))
    chosen = [choice] if choice in routes else list(routes)
    challenged.update(i['challenge_id'] for name in chosen for i in issues[name])
    if followup:
        challenged.update(c['challenge_id'] for c in active)
    if challenged:
        subset = [c for c in active if c['challenge_id'] in challenged]
        rebuilt = record['rebuild'] = call('method_rebuild', **review, walk=walk, challenges=subset)
        replay = record['verification'] = call(
            'method_verify', challenges=subset, proposed=rebuilt, disagreement=verdict.get('resolution', ''),
            questions=[f for f in walk['findings'] if f['challenge_id'] in challenged],
            flow_issues=flow_issues(rebuilt['parts'], challenges))
        review.update(rebuild=rebuilt, verification=replay)
    review.update(walk=walk)

    def compose(**extra):
        result = call('method_write', **review, **extra)
        if targets:
            for field in ('parts', 'responses'):
                result[field] = integrate(current['design'][field], result[field])
        return result

    def assess(result):
        # The assessor sees no author names, votes, drafts or earlier scores.
        blind = {k: result[k] for k in ('transition', 'thesis', 'parts', 'connection',
                                        'contribution', 'prediction', 'evidence_ids')}
        return call('method_assess', design=blind, flow_issues=flow_issues(result['parts'], challenges))

    design = compose()
    if team:
        context = core
        core = {'anchor': pending['anchor'], 'challenges': challenges,
                'feedback': pending['feedback'], 'commitments': commitments,
                'concept': context['concept'], 'concept_correction': context['concept_correction']}
        verdict = assess(design)
        if verdict['alignment'] == 'different_goal':
            record['realignment'] = {'fit': verdict['fit'], 'thesis': design['thesis']}
            blind_context = core
            core = context
            design = compose(realign=record['realignment'], draft=design)
            core = blind_context
            verdict = assess(design)
        record['assessment'] = verdict
    record['publication_sources'] = [p for p in sources['paper_index'] if p['id'] in sources['transfer_paper_ids']
                                     and any(e['paper_id'] == p['id'] and e.get('source_kind') == 'full_text'
                                             for e in sources['evidence'])]
    record['design'] = design
    record['flow_issues'] = flow_issues(design['parts'], challenges)
    findings = walk['findings']
    if record.get('verification'):
        findings = integrate(findings, record['verification']['findings'])
    record['findings'] = integrate(current['findings'], findings) if targets else findings
    if not active_version(store, pending):
        raise ValueError('研究主张已更改，请对新版主张重新构思。')
    record['completed'] = now()
    history = store.get('method_history', [])
    updates = {'method_current': record, 'method_pending': None, 'method_history': [*history, record],
               'method_new_materials': []}
    if corrected:
        definitions = store.get('method_concepts', {})
        updates['method_concepts'] = {**definitions, key: [*definitions[key], corrected]}
    store.set_many(updates)
    store.event('method_completed', {'revision': record['revision'], 'key': key})
    return record
