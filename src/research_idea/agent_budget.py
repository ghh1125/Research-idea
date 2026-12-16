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


def usage(store):
    rows = store.get('agent_usage', {})
    if active := store.get('agent_running'):
        row = rows[active['role']]
        row['seconds'] += min(active['timeout'], max(0, time.time() - active['start']))
    return rows


def finish_attempt(store):
    if store.get('agent_running'):
        store.set_many({'agent_usage': usage(store), 'agent_running': None})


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


def begin_attempt(store, config, role, remaining):
    timeout = min(float(config['timeout_s']), remaining, available(store, config, role))
    rows = store.get('agent_usage', {})
    row = rows.setdefault(role, {'calls': 0, 'seconds': 0.0})
    row['calls'] += 1
    store.set_many({'calls_used': store.get('calls_used', 0) + 1, 'agent_usage': rows,
                    'agent_running': {'role': role, 'start': time.time(), 'timeout': timeout}})
    return timeout
