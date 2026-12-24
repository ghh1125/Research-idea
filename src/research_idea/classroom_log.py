"""Project-local activity log. Public actions only, no prompts or hidden reasoning."""
from __future__ import annotations

import json
from .agent_models import stage_role
from .presentation import stage_label


def recipient_label(key):
    if key.startswith('g'):
        return '第 ' + key[1:] + ' 组'
    return {'main': '主研究者', 'auto': '主研分派', 'all': '所有组'}.get(key, key)


def _outcome(stage, result):
    if stage.startswith('method_'):
        for field in ('deliverable', 'bottleneck', 'implication', 'thesis', 'rationale', 'change', 'resolution', 'fit'):
            if result.get(field):
                return result[field]
        if result.get('findings'):
            return result['findings'][0].get('question', '')
    if stage == 'group_exchange' and result.get('questions'):
        return '提出 ' + str(len(result['questions'])) + ' 个问题，' + result['questions'][0]['question']
    if stage == 'merge_directions':
        return '保留 ' + str(len(result.get('directions') or result.get('pool', {}).get('problem_seeds', []))) + ' 个方向'
    if stage == 'map':
        return (result.get('joint_comparison') or {}).get('reason') or result.get('problem')
    if stage == 'panel_synthesis':
        return (result['candidates'][0]['opportunity']['question'] if result.get('candidates') else result.get('reason'))
    if stage == 'score_idea':
        return str(result.get('overall', '')) + ' / 10 · ' + result.get('rationale', '')
    if stage == 'compare_ideas':
        return result.get('reason', '')
    if stage == 'screen_papers':
        return '选中 ' + str(len(result.get('selected', []))) + ' 篇文献'
    if stage.startswith('opening_') and result.get('findings'):
        return result['findings'][0].get('reason', '')
    for key in ('final_claim', 'insight', 'contribution', 'reply', 'claim', 'cross_case_insight',
                'connecting_insight', 'title', 'interpretation', 'background_logic'):
        if isinstance(result.get(key), str) and result[key].strip():
            return result[key]
    return ''


def summary(stage, result):
    """Capture a compact public result once, even for long paper analyses."""
    try:
        return (_outcome(stage, result) or '')[:320]
    except (AttributeError, KeyError, IndexError, TypeError):
        # A historical result with a different shape still has its action label.
        return ''


def activity_log(store, citations, config=None):
    cycle = store.get('question_cycle') or {}
    start = cycle.get('created_at', '')
    records = store.db.execute(
        "SELECT id,timestamp,kind,payload FROM events WHERE timestamp>=? AND kind IN "
        "('task_completed','classroom_note','classroom_routed') ORDER BY id", (start,)).fetchall()
    notes, entries = {}, []
    for row in records:
        data = json.loads(row['payload'])
        base = {'time': row['timestamp'], 'id': str(row['id'])}
        if row['kind'] == 'classroom_note':
            item = dict(base, role='user', label='发给' + recipient_label(data['recipient']),
                        text=data['message'], delivered=[], recipient=data['recipient'], channel=data['channel'])
            notes[base['id']] = item
            entries.append(item)
        elif row['kind'] == 'classroom_routed':
            for route in data['routes']:
                to = ['主研究者'] + [recipient_label(t) for t in route['recipients']]
                entries.append(dict(base, role='main', label='分派给' + '、'.join(to),
                                    text=route['reason'], note_id=route['message_id']))
        else:
            stage, group = data.get('stage', ''), data.get('group', 0)
            if stage in ('route_feedback', 'discuss_direction', 'discuss_question'):
                continue
            role = stage_role(stage, group) or 'main'
            if stage.startswith('method_') and not (config or {}).get('multi_agent', True):
                role = 'main'
            label = stage_label(stage)[1].removeprefix('第一阶段 · ').removeprefix('小课题组 · ')
            if stage == 'score_idea' and group:
                label = '完成本组评分'
            for note in data.get('message_ids', []):
                if note in notes and role not in notes[note]['delivered']:
                    notes[note]['delivered'].append(role)
            entries.append(dict(base, role=role, group=group, label=label,
                                task=data.get('task_id'), stage=stage, text=data.get('summary'),
                                receipts=data.get('message_ids', [])))
    # The whole timeline remains in SQLite. Avoid reloading hundreds of raw outputs on each poll.
    from .classroom_mail import _window
    from .config import load_config
    channel = _window(store, config or load_config(store.project))[0] if notes else ''
    for item in notes.values():
        item['pending'] = item.pop('channel') == channel
    recent = entries[-160:]
    for entry in recent:
        if key := entry.pop('task', None):
            text = entry['text']
            if text is None:  # Before summaries were saved with completed tasks
                row = store.task(key)
                result = json.loads(row['output']) if row and row.get('output') else {}
                text = summary(entry['stage'], result) if result else ''
            text = citations.text(text, compact=True)
            entry['text'] = text[:136] + ('…' if len(text) > 136 else '')
    return recent
