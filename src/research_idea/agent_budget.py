"""Per-seat model time and attempts. Project limits still apply to every seat."""
from __future__ import annotations

import time
from .agent_models import ROLE_LABELS, GROUP_ROLES

LABELS = {**ROLE_LABELS, **GROUP_ROLES}


def validated_limits(values):
    if not isinstance(values, dict) or set(values) - LABELS.keys():
        raise ValueError('请选择有效的成员。')
    result = {}
    for role, limits in values.items():
        if (not isinstance(limits, dict) or set(limits) - {'max_calls', 'max_seconds'}
                or any(type(n) is not int or not 0 <= n <= 2**31 - 1 for n in limits.values())):
            raise ValueError('成员的调用次数和时间上限必须为非负整数。0 表示不单独限制。')
        if any(limits.values()):
            result[role] = {k: n for k, n in limits.items() if n}
    return result


def _running(store):
    active = store.get('agent_running') or {}
    # Projects interrupted before parallel scheduling stored one attempt.
    return {'legacy': active} if 'role' in active else active


def _add_elapsed(rows, active, finished_at=None):
    row = rows[active['role']]
    end = time.time() if finished_at is None else finished_at
    row['seconds'] += min(active['timeout'], max(0, end - active['start']))


def usage(store):
    rows = store.get('agent_usage', {})
    for active in _running(store).values():
        _add_elapsed(rows, active)
    return rows


def finish_attempt(store, task_id=None, *, finished_at=None):
    """Settle only this attempt. Project recovery settles every orphan once."""
    running = _running(store)
    if not running or (task_id is not None and task_id not in running):
        return
    rows = store.get('agent_usage', {})
    for key in (list(running) if task_id is None else [task_id]):
        _add_elapsed(rows, running.pop(key), finished_at)
    store.set_many({'agent_usage': rows, 'agent_running': running or None})


def available(store, config, role):
    from .controller import BudgetExhausted
    cap = config.get('agent_limits', {}).get(role, {})
    if not cap:
        return float('inf')
    current = usage(store).get(role, {})
    remaining = cap.get('max_seconds', float('inf')) - current.get('seconds', 0)
    if remaining <= 0 or current.get('calls', 0) >= cap.get('max_calls', float('inf')):
        name = '调用次数' if remaining > 0 else '模型时间'
        raise BudgetExhausted(f"{LABELS[role]}已用完个人{name}。请在设置里的成员预算中调整上限，已完成的任务可复用。")
    return remaining


def begin_attempt(store, config, role, remaining, *, task_id='chat'):
    timeout = min(float(config['timeout_s']), remaining, available(store, config, role))
    running = _running(store)
    if task_id in running:
        raise RuntimeError('This model task is already running')
    running[task_id] = {'role': role, 'start': time.time(), 'timeout': timeout}
    rows = store.get('agent_usage', {})
    row = rows.setdefault(role, {'calls': 0, 'seconds': 0.0})
    row['calls'] += 1
    store.set_many({'calls_used': store.get('calls_used', 0) + 1, 'agent_usage': rows,
                    'agent_running': running})
    return timeout
