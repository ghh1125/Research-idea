"""Stage-scoped user interventions. Only the worker writes research state.

The web thread appends an event. A model request gets the exact messages
visible when its turn opened. Replaying an earlier turn keeps its old input.
"""
from __future__ import annotations

import json
from .agent_models import grouped, stage_role
from .problem_reviews import REVIEW_STAGES
from .store import digest, encode, now

# No interventions in evidence extraction, paper attribution or independent scores.
STAGES = {
    'explore_problems', 'brainstorm_ideas', 'merge_directions', 'deepen_problem',
    'group_argument', 'group_brainstorm', 'group_revision', 'group_exchange', 'group_defense',
    'group_contribution', 'panel_brainstorm', 'panel_synthesis', *REVIEW_STAGES,
    'reconsider_problems', 'map', 'frame_question',
}
CLOSING = {'open': 'merge_directions', 'deepen': 'map', 'frame': 'frame_question'}


def _window(store, config):
    cycle = store.get('question_cycle') or {}
    phase = cycle.get('stage')
    if phase in ('reading', 'explore'):
        phase = 'open'
    elif phase == 'direction':
        phase = 'deepen'
    if phase not in CLOSING or not cycle.get('created_at'):
        return '', '', {}
    teams = {}
    if phase == 'deepen' and grouped(config):
        from .research_teams import group_slots
        seeds = ((store.get('problem_checkpoint') or {}).get('current') or {}).get('problem_seeds', [])
        numbers = group_slots(store, seeds)
        for seed in seeds:
            key = 'g' + str(numbers[seed['id']])
            teams[key] = {'id': key, 'question': seed['question'], 'key': digest(seed)}
    # An edited topic cannot silently inherit messages addressed to its old slot.
    channel = digest([cycle['created_at'], phase, teams, bool(config.get('multi_agent')), grouped(config)])
    return channel, phase, teams


def _slots(store, channel):
    current = store.get('classroom_turns', {})
    return current['slots'] if current.get('channel') == channel else {}


def _open_teams(teams, slots):
    return [team for key, team in teams.items() if key + ':group_defense' not in slots]


def mailbox(store, config):
    channel, phase, teams = _window(store, config)
    if not channel:
        return {}
    slots = _slots(store, channel)
    last = 'explore_problems' if phase == 'open' and not config.get('multi_agent') else CLOSING[phase]
    if 'main:' + last in slots:
        return {}
    available = _open_teams(teams, slots)
    targets = ['auto'] if available else []
    targets.append('main')
    if available:
        targets.extend(['all', *(t['id'] for t in available)])
    return {'channel': channel, 'targets': targets, 'phase': phase}


def post_note(store, config, message, recipient, channel):
    if not isinstance(message, str) or not message.strip() or len(message) > 2000 or '\x00' in message:
        raise ValueError('现场意见请写 1 至 2000 字。')
    # Serialize with closing a turn, never with the network call itself.
    with store.db:
        store.db.execute('BEGIN IMMEDIATE')
        box = mailbox(store, config)
        if not box or channel != box['channel'] or recipient not in box['targets']:
            raise RuntimeError('这位成员的本轮发言已结束或分题有变。草稿已保留，请重新选择收件人。')
        row = {'channel': channel, 'recipient': recipient, 'message': message.strip()}
        record = store.db.execute("INSERT INTO events(timestamp,kind,payload) VALUES (?,'classroom_note',?)",
                                  (now(), encode(row)))
    return {'accepted': True, 'note_id': str(record.lastrowid)}


def _dispatch(controller, notes, teams):
    if not notes:
        return {}
    if not teams:
        return {n['id']: [] for n in notes}
    wanted = {n['id'] for n in notes}
    allowed = {t['id'] for t in teams}

    def check(result):
        rows = result['routes']
        if len(rows) != len(wanted) or {r['message_id'] for r in rows} != wanted:
            raise ValueError('Route each pending message exactly once')
        for r in rows:
            targets = r['recipients']
            if not set(targets) <= allowed or len(set(targets)) != len(targets) or not r['reason'].strip():
                raise ValueError('Use only the listed teams and explain the assignment')

    group = controller.active_group
    try:
        controller.active_group = 0
        result = controller.task('route_feedback', {
            'topic': controller.store.get('topic'), 'messages': notes,
            'teams': [{'id': t['id'], 'question': t['question']} for t in teams]}, check, publish=False)
    finally:
        controller.active_group = group
    controller.store.event('classroom_routed', result)
    return {r['message_id']: r['recipients'] for r in result['routes']}


def with_messages(controller, stage, payload):
    if stage not in STAGES:
        return payload
    store = controller.store
    channel, phase, teams = _window(store, controller.config)
    if not channel:
        return payload
    seat = 'g' + str(controller.active_group) if controller.active_group else 'main'
    key = seat + ':' + stage
    if stage == 'deepen_problem':
        key += ':' + payload['problem_seed']['id']
    with store.db:
        store.db.execute('BEGIN IMMEDIATE')
        slots = _slots(store, channel)
        if key not in slots:
            # Store the sequence cut, not an evolving copy of the inbox. A
            # canceled router call can be resumed on exactly the same batch.
            cutoff = store.db.execute("SELECT coalesce(max(id),0) FROM events").fetchone()[0]
            slots[key] = {'cutoff': cutoff, 'available': _open_teams(teams, slots)}
            store.db.execute("INSERT OR REPLACE INTO meta VALUES ('classroom_turns',?)",
                             (encode({'channel': channel, 'slots': slots}),))
    slot = slots[key]
    messages, routes = [], {}
    for row in store.db.execute("SELECT id,kind,payload FROM events WHERE kind IN "
                                "('classroom_note','classroom_routed') ORDER BY id"):
        data = json.loads(row['payload'])
        if row['kind'] == 'classroom_routed':
            routes.update((r['message_id'], r['recipients']) for r in data['routes'])
        elif row['id'] <= slot['cutoff'] and data['channel'] == channel:
            messages.append({'id': str(row['id']), 'content': data['message'], 'recipient': data['recipient']})
    if not messages:
        return payload
    routes.update(_dispatch(controller, [m for m in messages if m['recipient'] == 'auto'
                                         and m['id'] not in routes], slot['available']))
    lead = not stage_role(stage, 0)
    applicable = []
    for item in messages:
        target = item['recipient']
        if (target == 'all' or (seat != 'main' and (target == seat or seat in routes.get(item['id'], [])))
                or (seat == 'main' and lead and target in ('main', 'auto'))):
            applicable.append(item)
    return {**payload, 'classroom_messages': applicable} if applicable else payload
