"""Broaden a method search by operation, with a shared screen and traceable handoff."""
from __future__ import annotations

from .landscape import reference_papers
from .method_sources import eligible
from .paper_metadata import enrich_screening_pool
from .selection import terms


def _words(text):
    return ' '.join(text.casefold().split())


def _aliases(paper):
    return {paper['id'], *paper.get('aliases', [])}


def validate_scout(plan, challenges):
    known = {c['challenge_id'] for c in challenges}
    if len(plan['perspectives']) > 4:
        raise ValueError('Keep up to four additional fields')
    for p in plan['perspectives']:
        if p['challenge_id'] not in known or not all(value.strip() for value in p.values()):
            raise ValueError('Tie each field and operation to a supplied challenge')
        if max(len(p['query']), len(p['alternate'])) > 300:
            raise ValueError('Use short public keywords in the two searches')


def validate_pick(picks, candidates):
    allowed = {g['perspective']: {row['hit'] for row in g['hits']} for g in candidates}
    used = set()
    for row in picks:
        field = row['perspective']
        if row['hit'] not in allowed.pop(field, set()) or row['hit'] in used:
            raise ValueError('Choose a different supplied hit for each selected perspective')
        if not row['why'].strip() or not row['question'].strip():
            raise ValueError('Give the question the full text could answer')
        used.add(row['hit'])


def collect(controller, plan, window, initial_questions):
    """Each field has its own shortlist. Retry weak/duplicate recall with other terms."""
    store = controller.store
    touched = {_words(r['query']) for r in initial_questions if r.get('query')}
    known = [paper for paper in reference_papers(store) if paper.get('text')]
    aliases = {a for paper in known for a in _aliases(paper)}
    groups, papers, fields = [], {}, set()
    for perspective in plan['perspectives']:
        field = _words(perspective['field'])
        if field in fields:
            continue
        fields.add(field)
        attempts, hits = [], []
        for query in (perspective['query'], perspective['alternate']):
            if _words(query) in touched:
                continue
            touched.add(_words(query))
            key = controller.search_once(query, perspective['field'] + ' · ' + perspective['question'],
                candidate={'design_search_plan': {'window': window}}, max_new=0, purpose='method')
            entry = store.get('search_ledger', {}).get(key, {})
            found = entry.get('metadata', [])
            candidates = [p for p in found if eligible(p, window)
                          and not aliases.intersection(_aliases(p))]
            # A page of title matches on a single generic word can conceal a
            # vocabulary gap. Keep some for semantic screening and try another
            # vocabulary without letting the first fill the whole shortlist.
            keywords = terms(query)
            specific = sum(len(keywords & terms(p['title'] + ' ' + (p.get('abstract') or ''))) >= 2
                           for p in candidates)
            retry = (not attempts and specific < 2 and _words(perspective['alternate']) not in touched)
            cap = 4 if retry else 8
            before = len(hits)
            for paper in candidates:
                if aliases.intersection(_aliases(paper)):
                    continue
                hit = f"H{len(papers) + 1}"
                papers[hit] = paper
                hits.append(hit)
                aliases.update(_aliases(paper))
                if len(hits) >= cap:
                    break
            attempts.append({'query': query, 'key': key, 'status': entry.get('status', 'missing'),
                             'hits': len(found), 'shortlisted': len(hits) - before})
            if not retry and len(hits) >= 2:
                break
        groups.append({**perspective, 'perspective': f"P{len(groups) + 1}",
                       'searches': attempts, 'shortlist': hits})
    if papers:
        # One enrichment pass over all fields. Preserve official IDs and dates.
        from itertools import zip_longest
        order = [hit for row in zip_longest(*(g['shortlist'] for g in groups)) for hit in row if hit]
        enriched, _ = enrich_screening_pool([papers[hit] for hit in order],
                                             timeout_s=min(12, controller.check_budget()))
        abstracts = {p['id']: p['abstract'] for p in enriched if p.get('abstract')}
        for paper in papers.values():
            if paper['id'] in abstracts:
                paper['abstract'] = abstracts[paper['id']]
    return {'groups': groups, 'papers': papers}


def screen_input(slate):
    """Separate unverified title/abstract leads from full-text evidence."""
    def brief(hit):
        p = slate['papers'][hit]
        return {'hit': hit, 'title': p['title'], 'venue': p.get('venue', ''),
                'abstract': (p.get('abstract') or '')[:950]}

    return [{k: g[k] for k in ('perspective', 'challenge_id', 'field', 'operation', 'question', 'purpose')}
            | {'hits': [brief(h) for h in g['shortlist']]} for g in slate['groups'] if g['shortlist']]


def expand(controller, call, read, pending, requests, window):
    """Search before authors see any proposed design. Persist the slate before reading."""
    store = controller.store
    plan = call('method_scout', initial_questions=requests)
    slate = pending.get('cross_field_slate')
    if not slate or slate['plan'] != plan:
        slate = {'plan': plan, **collect(controller, plan, window, requests)}
        pending['cross_field_slate'] = slate
        store.set('method_pending', pending)
    groups = screen_input(slate)
    screen = call('method_pick', candidates=groups) if groups else {'rationale': '', 'picks': []}
    chosen = {p['perspective']: p for p in screen['picks']}
    coverage = []
    for g in slate['groups']:
        row = {k: v for k, v in g.items() if k != 'shortlist'}
        row.update(shortlisted=len(g['shortlist']), read=False)
        coverage.append(row)
        pick = chosen.get(g['perspective'])
        if not pick:
            continue
        paper = slate['papers'][pick['hit']]
        pid = paper['id']
        if pid not in {p['id'] for p in store.rows('papers')}:
            selection = {**paper.get('selection', {}), 'phase': 'design', 'reason': pick['why'],
                         'reading_question': pick['question'], 'perspective': g['field']}
            store.put('papers', dict(paper, selection=selection))
        # Only a selected paper and the question enter the normal evidence reader.
        # Its abstract is never a substitute for a verified quotation.
        entry = read([{'question': pick['question'], 'query': '', 'paper_ids': [pid],
                       'local_terms': ' '.join(a['query'] for a in g['searches']),
                       'relation': 'shared_obstacle'}])
        row.update(paper_id=pid, why=pick['why'], reading_question=pick['question'],
                   read=any(r['paper_id'] == pid and r['evidence_ids'] for r in entry['readings']))
    count = sum(row['read'] for row in coverage)
    searched = sum(bool(row['searches']) for row in coverage)
    controller.progress(f'[read] 跨领域补查 · 检索 {searched} 个视角，取得 {count} 篇论文的原文依据')
    return {'gap': plan['gap'], 'rationale': screen['rationale'], 'coverage': coverage}
