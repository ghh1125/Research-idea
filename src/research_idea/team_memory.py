"""Project evidence and decision handoffs for research groups.

SQLite owns the complete sources and every turn. A model gets the material
for one decision. A shorter view never edits evidence or replaces a source
with a different agent's opinion.
"""
from __future__ import annotations

import json
import re

from .store import digest


def _refs(value, evidence, papers):
    if isinstance(value, dict):
        for key, child in value.items():
            if key == 'evidence_ids' or key.endswith('_evidence_ids'):
                evidence.update(child)
            elif key in ('paper_ids', 'closest_work_ids'):
                papers.update(child)
            elif key == 'paper_id':
                papers.add(child)
            else:
                _refs(child, evidence, papers)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _refs(child, evidence, papers)


def _terms(text):
    return {
        m[1] or m[0] for m in re.finditer(r'[a-z0-9]{3,}|(?=([\u3400-\u9fff]{2}))', text.lower())}


def team_sources(context, *anchors, focus='', budget=36000):
    """A shared index, active user requirements and a bounded set of intact quotes.

    Budget in characters applies to additional quotes only. Always include every
    reference used in this handoff. Round-robin across papers before taking a
    second passage. Focus is only a retrieval hint, never a novelty judgment.
    """
    data = {k: context[k] for k in (
        'topic', 'user_notes', 'constraints', 'research_intent', 'research_mode', 'search_windows')
        if k in context}
    data['reasoning_notes'] = [n for n in context.get('reasoning_notes', [])
                              if n.get('kind') == 'user_objection']
    fields = ('id', 'title', 'year', 'venue', 'content_kind', 'reading_basis', 'abstract')
    data['papers'] = [{k: p[k] for k in fields if p.get(k)} for p in context['papers']]
    landscape = context.get('literature_landscape') or {}
    # Keep the breadth of the discovery survey even when a paper has no quote.
    notes = [{k: v for k, v in n.items()
              if k not in ('url', 'title', 'year', 'connection', 'relevance', 'reading_question')}
             for n in landscape.get('paper_notes', [])]
    data['literature_landscape'] = {'paper_notes': notes, **{
        k: landscape[k] for k in ('scope', 'reading_counts') if k in landscape}}
    required, preferred = set(), set()
    _refs(anchors, required, preferred)
    wanted = _terms(focus)
    sources = {p['id']: p.get('title', '') for p in data['papers']}
    fields = ('id', 'paper_id', 'kind', 'source_kind', 'statement', 'quote', 'conditions',
              'page', 'section', 'source_section', 'line', 'location', 'start', 'end')
    quotes = [{k: e[k] for k in fields if k in e} for e in context['evidence']]
    selected = [e for e in quotes if e['id'] in required]

    def rank(e):
        text = ' '.join(str(e.get(k, '')) for k in ('statement', 'quote', 'conditions'))
        overlap = len(wanted & _terms(sources.get(e['paper_id'], '') + ' ' + text))
        return (e['paper_id'] not in preferred, -overlap, e.get('kind') != 'reported_result')

    buckets = {}
    for e in sorted(quotes, key=rank):
        if e['id'] not in required:
            buckets.setdefault(e['paper_id'], []).append(e)
    for i in range(max(map(len, buckets.values()), default=0)):
        for rows in buckets.values():
            if i < len(rows):
                cost = len(json.dumps(rows[i], ensure_ascii=False))
                if cost <= budget:
                    selected.append(rows[i])
                    budget -= cost
    data['evidence'] = selected
    if len(selected) < len(quotes):
        included = {e['id'] for e in selected}
        data['other_passages_by_paper'] = {
            pid: [e['id'] for e in rows if e['id'] not in included] for pid, rows in buckets.items()
            if any(e['id'] not in included for e in rows)}
    return data


def decision_sources(context, *anchors, chair=False, focus=''):
    """Use original answers and their sources at the joint review.

    The joint panel sees every exchange. Its evidence allowance applies only
    to unreferenced passages. Supply compact, already sourced reading points
    rather than replaying inventories and full per-paper cards for each judge.
    """
    readings = context.get('source_understandings', [])
    data = team_sources(context, readings, *anchors, focus=focus or context.get('topic', ''))
    for key in ('source_understandings', 'source_understanding_coverage'):
        if key in context:
            data[key] = context[key]
    if chair:
        # These include the user's confirmations and decisions. They must not
        # bias the other independent reviewers toward a previous recommendation.
        for key in ('problem_discussion', 'reasoning_notes', 'discovery_plan'):
            if key in context:
                data[key] = context[key]
    else:
        data['user_objections'] = data.pop('reasoning_notes')
    return data


def direction_origin(record, seed):
    return next((item for item in record.get('directions', [])
                 if item['direction_id'] == seed['id'] and item.get('seed_key') == digest(seed)), None)


def opening_findings(record, wanted):
    """Keep the concern and implication without transferring a mark or a vote."""
    return {role: [{k: v for k, v in finding.items() if k != 'score'}
                   for finding in findings if finding['proposal_id'] in wanted]
            for role, findings in record.get('opening_reviews', {}).items()}


def _direction_history(record, checkpoint, mentioned, message):
    from .research_teams import slots
    if not record:
        return {}
    retained = []
    seeds = checkpoint['current'].get('problem_seeds', [])
    numbers = slots(seeds, (checkpoint.get('original') or {}).get('problem_seeds', seeds))
    for seed in seeds:
        if origin := direction_origin(record, seed):
            retained.append({'number': numbers[seed['id']], **{k: origin[k] for k in (
                'direction_id', 'proposal_ids', 'question', 'reason')}})
    data = {'retained': retained, 'deferred': record.get('deferred', [])}
    if mentioned or re.search(r'开题|评审|评分|分组|放弃|舍弃|搁置|淘汰|没选|暂缓|暂时放下|defer|review', message, re.I):
        keys = {key for s in retained if not mentioned or s['number'] in mentioned
                for key in s['proposal_ids']}
        if not mentioned:
            keys.update(s['proposal_id'] for s in data['deferred'])
        data['proposals'] = [{'id': s['id'], 'question': s['question']}
                             for s in record.get('proposals', []) if s['id'] in keys]
        data['opening_reviews'] = opening_findings(record, keys)
    return {'direction_history': data} if retained or data['deferred'] else {}


def _mentioned_groups(message):
    tags = re.findall(r'(?<![a-z0-9])(?:group|g)\s*#?\s*([1-5])(?!\d)', message, re.I)
    tags.extend(re.findall(r'(?<!\d)([1-5一二三四五])\s*组', message))
    return {int(n) if n.isdigit() else '一二三四五'.index(n) + 1 for n in tags}


def archive_discussion(store, previous):
    """Keep past debate available without feeding it into a new analysis."""
    if store.get('brainstorm') or store.get('group_session'):
        current = store.get('problem_model') or {}
        titles = {item['id']: item['question'] for item in current.get('opportunities', [])}
        store.event('team_discussion_archived', {'created_at': previous.get('created_at'),
            'brainstorm': store.get('brainstorm'), 'group_session': store.get('group_session'),
            'selection': [{'question': titles.get(c['opportunity_id'], ''),
                           'reason': c['selection_reason']} for c in current.get('selected_problems', [])],
            'reviews': store.get('problem_reviews')})


def _previous_hearing(store, message, mentioned):
    """Only an explicit request can reopen a discussion from a prior cycle.

    No evidence IDs cross a source revision. These are the speakers' original
    statements, never findings about the new corpus or active user preferences.
    """
    if not (re.search(r'上一?轮|上次|上一?次调研|previous (?:round|cycle)|last (?:round|time)', message, re.I)
            and (mentioned or re.search(r'课题组|分组|各组|圆桌|答辩|roundtable|group', message, re.I))):
        return {}
    row = store.db.execute("SELECT timestamp,payload FROM events WHERE kind='team_discussion_archived' "
                           "ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        return {}
    archive = json.loads(row['payload'])
    teams = (archive.get('group_session') or {}).get('teams', {})
    if not teams:
        return {}
    history = []
    for item in teams.values():
        if mentioned and item['number'] not in mentioned:
            continue
        reply = item.get('defense', {})
        history.append({'number': item['number'], 'question': item['question'],
                        **{k: reply[k] for k in ('final_claim', 'revision', 'remaining_assumption') if k in reply}})
    return {'archived_roundtable': {'archived_at': row['timestamp'], 'groups': history,
                                     'selection': archive.get('selection', [])}}


def discussion_lookup(store, checkpoint, message):
    """Recover the relevant debate without injecting every draft in every chat."""
    mentioned = _mentioned_groups(message)
    archive = _previous_hearing(store, message, mentioned)
    if checkpoint.get('kind') == 'direction':
        return {**archive, **_direction_history(store.get('brainstorm'), checkpoint, mentioned, message)}
    if checkpoint.get('kind') != 'problem':
        return archive
    session = store.get('group_session') or {}
    teams = session.get('teams') or {}
    if not teams:
        return archive
    # The active problem owns the binding. An edited or superseded direction
    # cannot silently acquire old answers even when an identifier is reused.
    current = checkpoint['current']
    active = current.get('defenses', {})
    chosen = {s['opportunity_id'] for s in current.get('selected_problems', [])}
    for form in current.get('formulation', []):
        if form['opportunity']['id'] in chosen:
            chosen.update(form.get('member_ids', []))
    joint = current.get('joint_idea') or {}
    if joint.get('id') in chosen:
        chosen.update(joint['member_ids'])
    all_groups = not mentioned and re.search(r'各组|全部|所有组|每个组|每一组|每组|完整圆桌|all groups', message, re.I)
    selected, index = [], []
    for pid, team in teams.items():
        if pid not in active or not team.get('defense'):
            continue
        if active[pid]['final_claim'] != team['defense']['final_claim']:
            continue
        number = team['number']
        index.append({'number': number, 'opportunity_id': pid, 'question': team['question']})
        if all_groups or number in mentioned or (not mentioned and pid in chosen):
            selected.append({'opportunity_id': pid, 'number': number,
                             'original': team['draft']['claim'], 'reply': team['revision']['reply'],
                             'independent': team.get('independent', {}),
                             'findings': (team.get('reading') or {}).get('findings', []),
                             'local_reviews': {stage: {k: r['findings'][0][k] for k in
                                                ('challenge', 'implication', 'sources')}
                                               for stage, r in team.get('reviews', {}).items()},
                             'score_objection': team.get('score', {}).get('objection', '')})
    return {**archive, 'group_index': index, 'group_history': selected} if index else archive


def discussion_view(problem, memory):
    """Show the final position of each group and both sides of relevant exchanges.

    Keep the full transcript in the checkpoint. A scoped query about group 5
    needs answers to questions it asked *and* questions it received. A changed
    argument must not leak back through its former peers' incoming mail.
    """
    if not problem.get('defenses') or 'group_index' not in memory:
        return problem
    ids = {item['opportunity_id'] for item in memory['group_index']}
    focus = {item['opportunity_id'] for item in memory['group_history']}
    view = {}
    for pid, row in problem['defenses'].items():
        if pid not in ids or not isinstance(row.get('questions'), list):
            view[pid] = row  # An older project can have a different transcript format.
            continue
        include = ids if pid in focus else focus
        view[pid] = {**row, **{key: [item for item in row.get(key, []) if item['from_id'] in include]
                               for key in ('questions', 'replies')}}
    return {**problem, 'defenses': view}
