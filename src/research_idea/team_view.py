"""Project-local classroom views. Speaking indicators come from the task journal."""
from __future__ import annotations

import json

from .agent_models import GROUP_LABELS, ROLE_LABELS, grouped, model_label, stage_role
from .idea_score import score_markdown
from .presentation import activity_summary, stage_label
from .research_teams import group_slots
from .store import digest
from .source_understanding import TYPE_LABELS


def _speakers(store):
    current = dict(store.db.execute(
        "SELECT id,stage FROM tasks WHERE status='running' ORDER BY started DESC, rowid DESC"))
    if not current:
        return []
    # A faster sibling can complete before the oldest call. Match IDs even
    # if the most recent log entry now belongs to a finished task.
    speakers = {}
    for row in store.db.execute("SELECT payload FROM events WHERE kind='model_context' ORDER BY id DESC"):
        info = json.loads(row[0])
        key = info.get('task_id')
        if key in current and key not in speakers:
            stage, group = current[key], info.get('group', 0)
            label = '组内独立评分' if stage == 'score_idea' and group else stage_label(stage)[1]
            speakers[key] = {'role': stage_role(stage, group) or 'main', 'group': group,
                             'stage': stage, 'label': label,
                             'model': model_label(info.get('model_choice'))}
            if len(speakers) == len(current):
                break
    return [speakers[k] for k in current if k in speakers]


def team_notes(row, teams, citations):
    """Render the actual sequence of statements, including an unsuccessful search."""
    steps = []
    def note(title, text, role='lead'):
        if text:
            steps.append({'title': title, 'role': role, 'text': citations.text(text, compact=True)})

    draft = row.get('draft')
    if draft:
        note('最初的想法', draft['claim'])
        ground = draft['grounding']
        title = '论文报告的现象' if ground['kind'] == 'observation' else '由文献推测的困难'
        note(title, ground['starting_point'] + '\n\n' + ground['reason'])
        note('原文依据', '\n\n'.join(dict.fromkeys(citations.reference(e) for e in ground['evidence_ids'])))
    if row.get('independent'):
        note('独立构思', activity_summary('group_brainstorm', row['independent'], citations), 'brainstorm')
    for stage, review in row.get('reviews', {}).items():
        role = stage_role(stage, 1).split('-', 1)[1]
        note('组内复核 · ' + GROUP_LABELS[role], activity_summary(stage, review, citations), role)
    critique = row.get('critique')
    if critique:
        note('组内质询', activity_summary('group_critique', critique, citations))
    if reading := row.get('reading'):
        for query in reading.get('queries', []):
            note('定向检索', query, 'reader')
        lines = []
        for pid in reading['paper_ids']:
            lines.append(citations.paper(pid))
            for finding in reading.get('findings', []):
                if finding['paper_id'] == pid:
                    lines.append(f"**{TYPE_LABELS[finding['information_type']]}** · {finding['text']}")
                    locations = dict.fromkeys(citations.location(citations.evidence[eid])
                                              for eid in finding['evidence_ids'] if eid in citations.evidence)
                    if locations:
                        lines.append('、'.join(locations))
        note('本组查证', '\n\n'.join(lines) or {
            'not_needed': '沿用已有材料，本轮未请求补读。',
            'disabled': '本轮未启用自动补读，使用已提供的材料。',
            'not_requested': ('检索没有找到可用的新材料。' if reading.get('search_status') in
                              {'failed', 'no_results', 'incomplete'} else '查证员复用了已有材料，没有新增阅读。'),
        }.get(reading['status'], '没有新读到相关原文，保留已有材料的适用范围。'), 'reader')
    if revision := row.get('revision'):
        note('回应质询', revision['reply'])
        note('修订后的主张', revision['claim'])
        entry = revision['contrast']['entry']
        note('线索如何取得', entry['access'] + '\n\n' + entry['why_informative'])
        for other in revision['contrast']['closest_responses']:
            note('接近的工作', citations.paper(other['paper_id']) + '\n\n' +
                 (other['scope'] or '只有题录，供查找原文。'))
    if grade := row.get('score'):
        note('本组独立评分 · 仅供讨论', score_markdown(grade, citations), 'score')
    for item in row.get('exchange', {}).get('questions', []):
        other = teams[item['target_id']]['number']
        note(f'向第 {other} 组提问', item['contrast'] + '\n\n' + item['question'], 'roundtable')
    if peer := row.get('peer'):
        note(f"第 {teams[peer['from']]['number']} 组提问", peer['question'])
    if answer := row.get('defense'):
        questions = row.get('questions', {})
        if isinstance(questions, dict):  # Preserve historical hearings.
            note('已有工作评审提问', questions.get('review_prior_work'))
            note('可行性评审提问', questions.get('review_tractability'))
        else:
            for pair in exchanges(row, teams, citations):
                note(f"第 {pair['from']} 组提问", pair['question'], 'roundtable')
                note('主研究者回应', pair['reply'] + '\n\n' + pair['effect'], 'roundtable')
        note('联合答辩', activity_summary('group_defense', {**answer, 'replies': []}, citations))
    return steps


def exchanges(team, teams, citations):
    """Join each question to its own reply, regardless of the model's list order."""
    questions = team.get('questions')
    if not isinstance(questions, list):
        return []
    replies = {r['from_id']: r for r in team.get('defense', {}).get('replies', [])}
    pairs = []
    for question in questions:
        pid = question['from_id']
        reply = replies.get(pid, {})
        sources = dict.fromkeys(question['evidence_ids'] + reply.get('evidence_ids', []))
        pairs.append({'from': teams[pid]['number'], 'to': team['number'],
                      **{k: citations.text(question[k], compact=True) for k in ('contrast', 'question')},
                      **{k: citations.text(reply.get(k, ''), compact=True) for k in ('reply', 'effect')},
                      'sources': [citations.reference(eid) for eid in sources]})
    return pairs


def team_status(team):
    for key, title in [('defense', '已答辩'), ('exchange', '已提问'), ('score', '已评分'),
                       ('revision', '已修订'), ('reading', '已核对'), ('reviews', '组内复核'),
                       ('independent', '已构思'), ('draft', '已有初稿')]:
        if team.get(key):
            return title
    return '待讨论'


def opening_reviews(record, citations):
    proposals = {p['id']: p['question'] for p in record.get('proposals', [])}
    by_role = {}
    for role, items in record.get('opening_reviews', {}).items():
        lines = []
        for item in items:
            score = f" · {item['score']}/10" if 'score' in item else ''
            lines += ['**' + proposals[item['proposal_id']] + score + '**', item['reason'],
                      item['consequence'], *(citations.reference(e) for e in item['evidence_ids'])]
        by_role[role] = citations.text('\n\n'.join(lines), compact=True)
    return by_role


def _original_proposals(record, citations):
    """Keep both initial accounts visible, including ideas the chair dropped."""
    drafts = {}
    for role, stage in (('main', 'explore_problems'), ('brainstorm', 'brainstorm_ideas')):
        seeds = [s for s in record.get('proposals', []) if s.get('author') == role]
        if seeds:
            drafts[role] = activity_summary(stage, {'problem_seeds': seeds}, citations)
    return drafts


def _chair_record(checkpoint, teams, citations):
    """The chair's original conclusion is distinct from later user edits."""
    original = checkpoint.get('original') or {}
    answers = original.get('defenses', {})
    if not teams or not answers or any(not t.get('defense') or
            answers.get(pid, {}).get('final_claim') != t['defense']['final_claim']
            for pid, t in teams.items()):
        return []
    priorities = {p['opportunity_id']: p['selection_reason']
                  for p in original.get('selected_problems', [])}
    cases = {c['id']: c['question'] for c in original.get('opportunities', [])}
    choices = []
    for pid, reason in priorities.items():
        if pid not in cases:
            continue
        choices.append({'group': teams.get(pid, {}).get('number'),
                        'question': citations.text(cases[pid], compact=True),
                        'reason': citations.text(reason, compact=True)})
    return choices


def joint_notes(session, citations):
    joint = session.get('joint') or {}
    if not joint:
        return ''
    labels = {'separate': '分开研究', 'developing': '双方独立修改', 'withdrawn': '两组保留原题',
              'reviewing': '与各组原题一起评议', 'adopted': '优先共同构思', 'retained': '优先单组原题'}
    teams = session['teams']
    lines = ['**圆桌共同构思 · ' + labels[joint['state']] + '**']
    if seed := joint.get('seed'):
        first, second = [teams[pid]['number'] for pid in joint['member_ids']]
        pair = joint['exchange']
        lines += [f"第 {first} 组问第 {second} 组 · " + pair['question']['question'],
                  '回应 · ' + pair['response']['reply'], '由此想到 · ' + seed['interaction']]
    for pid in joint.get('member_ids', []):
        if response := joint['contributions'].get(pid):
            lines += [f"**第 {teams[pid]['number']} 组的修改**  " + response['revision'],
                      response['counterexample'], *[citations.reference(e) for e in response['evidence_ids']]]
    if joint.get('reason'):
        lines.append(joint['reason'])
    if candidate := joint.get('candidate'):
        lines += ['**新问题**  ' + candidate['opportunity']['question'], candidate['gain'],
                  '**与原题不同的预期**  ' + candidate['prediction'],
                  '**线索从哪里来**  ' + candidate['contrast']['entry']['access']]
    if decision := joint.get('comparison'):
        rival = teams[decision['strongest_original_id']]
        lines += [f"**最强原题 · 第 {rival['number']} 组**  " + rival['question'],
                  decision['added_value'], decision['limitation'], '**为什么这样选**  ' + decision['reason']]
    return citations.text('\n\n'.join(lines), compact=True)


def classroom(store, checkpoint, citations, busy, config=None):
    from .classroom_log import activity_log
    draft = store.get('brainstorm') or {}
    session = store.get('group_session') or {}
    teams = session.get('teams', {})
    seeds = (checkpoint.get('current') or {}).get('problem_seeds', [])
    if not teams and seeds and config and grouped(config):
        numbers = group_slots(store, seeds)
        teams = {s['id']: {'question': s['question'], 'number': numbers[s['id']],
                           'seed_key': digest(s)} for s in seeds}
    choices = {(r['direction_id'], r['question']): r for r in draft.get('directions', [])}
    rows = []
    for pid, team in sorted(teams.items(), key=lambda item: item[1]['number']):
        origin = choices.get((pid, team['question']), {})
        if team.get('seed_key') and origin.get('seed_key') != team['seed_key']:
            origin = {}
        archived = bool(pid in (checkpoint.get('original') or {}).get('defenses', {})
                        and pid not in (checkpoint.get('current') or {}).get('defenses', {}))
        steps = team_notes(team, teams, citations)
        if note := session.get('joint', {}).get('contributions', {}).get(pid):
            steps.append({'title': '共同构思 · 我的修改', 'role': 'lead',
                          'text': activity_summary('group_contribution', note, citations)})
        rows.append({'number': team['number'], 'question': citations.text(team['question'], compact=True),
            'authors': [ROLE_LABELS[k] for k in origin.get('authors', [])],
            'reason': citations.text(origin.get('reason', ''), compact=True),
            'models': {role: model_label(info) for role, info in team.get('models', {}).items()},
            'claim': citations.text((team.get('defense') or {}).get('final_claim')
                or (team.get('revision') or team.get('draft') or {}).get('claim', ''), compact=True),
            'steps': steps, 'exchanges': exchanges(team, teams, citations),
            'archived': archived, 'status': '已改题' if archived else team_status(team)})
    speakers = _speakers(store) if busy else []
    return {'active': speakers[0] if speakers else None, 'speakers': speakers, 'phase': session.get('phase', ''),
            'log': activity_log(store, citations, config), 'joint': joint_notes(session, citations),
            'joint_state': session.get('joint', {}).get('state', ''),
            'chair_record': _chair_record(checkpoint, teams, citations),
            'opening': opening_reviews(draft, citations),
            'panel': (activity_summary('panel_brainstorm', session['panel_insight'], citations)
                      if session.get('panel_insight') else ''),
            'panel_model': model_label(session.get('panel_model')),
            'teams': rows, 'drafts': _original_proposals(draft, citations),
            'brainstorm': activity_summary('merge_directions', draft, citations) if draft else '',
            'brainstorm_models': {k: model_label(v) for k, v in draft.get('models', {}).items()}}


def team_report(data, citations):
    lines = []
    if data.get('brainstorm'):
        lines.extend(['## 独立构思与方向选择', ''])
        drafts = _original_proposals(data['brainstorm'], citations)
        opening = opening_reviews(data['brainstorm'], citations)
        for role, model in data['brainstorm']['models'].items():
            lines.extend(['### ' + ROLE_LABELS[role] + ' · ' + model_label(model), ''])
            if role in drafts:
                lines.extend([drafts[role], ''])
            if role in opening:
                lines.extend([opening[role], ''])
        lines.extend(['### 综合取舍', ''])
        lines.extend([activity_summary('merge_directions', data['brainstorm'], citations), ''])
    teams = (data.get('group_session') or {}).get('teams', {})
    if teams:
        lines.extend(['## 小课题组与联合答辩', ''])
        for row in sorted(teams.values(), key=lambda row: row['number']):
            lines.extend([f"### 第 {row['number']} 组 · {row['question']}", ''])
            for key, model in row.get('models', {}).items():
                lines.extend([GROUP_LABELS.get(key, key) + ' · ' + model_label(model), ''])
            for item in team_notes(row, teams, citations):
                lines.extend(['**' + item['title'] + '**', '', item['text'], ''])
    if joint := joint_notes(data.get('group_session') or {}, citations):
        lines.extend(['### 圆桌共同构思与取舍', '', joint, ''])
    if (data.get('group_session') or {}).get('panel_insight'):
        lines.extend(['### 总课题组 · 跨组复盘', '',
                      activity_summary('panel_brainstorm', data['group_session']['panel_insight'], citations), ''])
    return lines
