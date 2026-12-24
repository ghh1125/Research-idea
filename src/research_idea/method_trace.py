"""Trace named inputs through proposed operations, without executing any generated code."""
from __future__ import annotations


def flow_issues(parts, challenges):
    """Find concrete questions for the challenger. A diagnosis is not a veto."""
    order = [c['challenge_id'] for c in challenges]
    issues = []
    for part in parts:
        cid = part['challenge_id']

        def flag(step, reason):
            issues.append({'challenge_id': cid, 'step': step, 'reason': reason})

        available = {}
        for signal in part['signals']:
            name, access = signal['name'], signal['access']
            if not name.strip() or not signal['origin'].strip():
                flag(0, '有输入没有说明取得方式')
            if name in available:
                flag(0, f'信号 {name} 的来源不唯一')
            if access == 'upstream' and name not in order[:order.index(cid)]:
                flag(0, f'还没有产生上游结果 {name}')
            available[name] = access
        for i, step in enumerate(part['steps'], 1):
            if not step['uses'] or not step['compute'].strip():
                flag(i, '请给出输入及具体计算')
            for name in step['uses']:
                source = available.get(name)
                if source is None:
                    flag(i, f'{name} 在这一步之前没有来源')
                elif source == 'unavailable':
                    flag(i, f'{name} 无法取得，应说明可估计的量与估计依据')
                elif step['phase'] == 'apply' and source == 'training_only':
                    flag(i, f'实际使用时看不到离线监督 {name}')
                elif step['phase'] == 'prepare' and source in ('apply', 'observed', 'upstream'):
                    flag(i, f'准备阶段依赖了当前任务的运行信息 {name}')
            name = step['result']
            if not name.strip() or name in available:
                flag(i, f'结果 {name} 需要独立可追踪的名称')
            available[name] = step['phase']
        if not part['steps'] or part['steps'][-1]['phase'] != 'apply':
            flag(0, '还缺实际使用时从可见输入得到输出的操作')
    return issues


def affected_challenges(scope, previous):
    """Only reuse names when the user is editing a specific old challenge."""
    targets = scope['revision_targets']
    if targets:
        return [c for c in previous['challenges'] if c['challenge_id'] in targets]
    return [dict(c, challenge_id=f'C{i}') for i, c in enumerate(scope['challenges'], 1)]


def integrate(existing, updates):
    """A local edit may not silently regenerate a sibling module."""
    replacements = {row['challenge_id']: row for row in updates}
    return [replacements.get(row['challenge_id'], row) for row in existing]


def reading_plan(scope, challenges, *, enabled, revising):
    """Plan at most two distinct reading questions, one per challenge when possible."""
    chosen = list(scope['requests'])
    if enabled and not revising:
        # Keep the technique search tied to a shared difficulty, independently
        # of whether the original field happens to use the same vocabulary.
        needs_cross_field = not any(r['relation'] == 'shared_obstacle' and r['query'].strip()
                                    for r in chosen)
        for item in challenges:
            if len(chosen) >= 2 and not needs_cross_field:
                break
            query = item['search_query'].strip()
            if query.casefold() in {r['query'].strip().casefold() for r in chosen}:
                continue
            problem = item['general_problem'].strip().rstrip('。？?!！. ')
            question = f"{item['adjacent_field']}如何处理{problem}？原算法依赖哪些输入？"
            request = {'question': question, 'query': query, 'paper_ids': [], 'relation': 'shared_obstacle'}
            if len(chosen) >= 2:
                # Never discard a named source in favour of a generic query.
                index = next((i for i, r in enumerate(chosen) if not r['paper_ids']), None)
                if index is None:
                    break
                chosen[index] = request
            else:
                chosen.append(request)
            needs_cross_field = False
    return chosen
